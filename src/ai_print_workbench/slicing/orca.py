"""Orca adapter for one oriented STL and one filament.

Inspection reports estimates and emitted targets; it does not certify toolpath
support, collisions, adhesion, or physical print quality.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import tempfile
import zipfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from .first_layer import inspect_first_layer
from .layer_audit import inspect_layer_transitions
from .toolpath import MODEL_ROLES

DEFAULT_ORCA = Path("/Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer")
DEFAULT_PROFILES = Path("/Applications/OrcaSlicer.app/Contents/Resources/profiles")
DEFAULT_MACHINE = DEFAULT_PROFILES / "Elegoo/machine/ECC/Elegoo Centauri Carbon 0.4 nozzle.json"
DEFAULT_PROCESS = DEFAULT_PROFILES / "Elegoo/process/ECC/0.20mm Standard @Elegoo CC 0.4 nozzle.json"
_TYPES = {"machine", "process", "filament"}
_NUMBER = r"[-+]?(?:\d*\.\d+|\d+\.?\d*)"
class SliceError(RuntimeError):
    """Orca failed or did not produce the requested artifact."""


def _sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _read_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise TypeError(f"Preset must contain a JSON object: {path}")
    return data


def resolve_preset(
    path: str | Path,
    *,
    profile_roots: Sequence[str | Path] = (DEFAULT_PROFILES,),
    expected_type: str | None = None,
) -> dict[str, Any]:
    """Flatten Orca inheritance, preferring the closest vendor subtree.

    Arrays replace parent arrays. Missing, ambiguous, cyclic and cross-type
    inheritance are errors. Returns a standalone typed preset; never edits sources.
    """
    path = Path(path).expanduser().resolve(strict=True)
    roots = tuple(Path(root).expanduser().resolve() for root in profile_roots)
    inventory: dict[str, list[Path]] | None = None

    def parent_path(name: str, child: Path) -> Path:
        nonlocal inventory
        if inventory is None:
            inventory = {}
            candidates = {p for root in roots for p in root.rglob("*.json")}
            candidates.update(path.parent.glob("*.json"))
            for candidate in sorted(candidates):
                try:
                    candidate_data = _read_json(candidate)
                except (ValueError, TypeError, OSError):
                    continue
                candidate_name = candidate_data.get("name")
                if isinstance(candidate_name, str):
                    inventory.setdefault(candidate_name, []).append(candidate.resolve())
        matched = inventory.get(name, [])
        if not matched:
            raise ValueError(f"Missing inherited preset {name!r} required by {child}")
        # Shared names such as fdm_machine_common occur in many vendors.
        for ancestor in child.parents:
            nearby = [p for p in matched if p.is_relative_to(ancestor)]
            if len(nearby) == 1:
                return nearby[0]
            if nearby:
                raise ValueError(f"Ambiguous inherited preset {name!r}: {nearby}")
        raise ValueError(f"Ambiguous inherited preset {name!r}: {matched}")

    def visit(current: Path, chain: tuple[Path, ...], kind: str | None) -> dict[str, Any]:
        if current in chain:
            raise ValueError(
                "Preset inheritance cycle: " + " -> ".join(map(str, (*chain, current)))
            )
        data = _read_json(current)
        actual = data.get("type")
        if actual not in _TYPES or (kind is not None and actual != kind):
            raise ValueError(f"Expected {kind or 'typed'} preset, got {actual!r}: {current}")
        name = data.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"Preset has no name: {current}")
        inherited = data.get("inherits", "")
        if not isinstance(inherited, str):
            raise TypeError(f"Expected a single inherited preset name: {current}")
        base = (
            visit(parent_path(inherited, current), (*chain, current), actual) if inherited else {}
        )
        base.update(data)
        return base

    result = visit(path, (), expected_type)
    result.pop("inherits", None)
    result.update({"from": "User", "instantiation": "true"})
    return result


def inspect_gcode(path: str | Path) -> dict[str, Any]:
    """Read Orca metadata and targets active during labelled model extrusion.

    Cleaning/purge temperatures and final heater-off commands are excluded from
    model targets. Targets are commanded values, not telemetry. Missing data is None.
    """
    def first_number(value: str) -> float | None:
        match = re.match(_NUMBER, value.strip())
        return float(match.group()) if match else None

    generator = time_label = bed_type = None
    layers = max_z = mass = fallback_mass = filament_mm = None
    nozzle = bed = None
    first_targets = None
    nozzle_targets: set[float] = set()
    bed_targets: set[float] = set()
    role = "Custom"
    relative_e = False
    extruder = 0.0
    with Path(path).open(encoding="utf-8", errors="replace") as stream:
        for raw in stream:
            line = raw.rstrip("\r\n")
            if line.startswith(";TYPE:"):
                role = line.partition(":")[2].strip()
            elif line.startswith("; generated by ") and generator is None and " on " in line:
                generator = line.removeprefix("; generated by ").split(" on ", 1)[0]
            elif layers is None and line.startswith(("; total layer number:", "; total layers count =")):
                layers = first_number(line.partition(":" if ":" in line else "=")[2])
            elif max_z is None and line.startswith("; max_z_height:"):
                max_z = first_number(line.partition(":")[2])
            elif time_label is None and line.startswith("; estimated printing time (normal mode) = "):
                time_label = line.partition(" = ")[2].strip()
            elif mass is None and line.startswith("; total filament used [g] ="):
                mass = first_number(line.partition("=")[2])
            elif fallback_mass is None and line.startswith("; filament used [g] ="):
                fallback_mass = first_number(line.partition("=")[2])
            elif filament_mm is None and line.startswith("; filament used [mm] ="):
                filament_mm = first_number(line.partition("=")[2])
            elif bed_type is None and line.startswith("; curr_bed_type = "):
                bed_type = line.partition(" = ")[2].strip()

            code = line.split(";", 1)[0].strip().upper()
            if not code:
                continue
            command = code.split()[0]
            args = {k: float(v) for k, v in re.findall(r"([XYZESTR])(" + _NUMBER + r")", code)}
            if command in {"M104", "M109"}:
                nozzle = args.get("S", args.get("R", nozzle))
            elif command in {"M140", "M190"}:
                bed = args.get("S", args.get("R", bed))
            elif command == "M82":
                relative_e = False
            elif command == "M83":
                relative_e = True
            elif command == "G92" and "E" in args:
                extruder = args["E"]
            elif command in {"G0", "G1", "G2", "G3"} and "E" in args:
                delta = args["E"] if relative_e else args["E"] - extruder
                extruder += delta
                if delta > 0 and ("X" in args or "Y" in args) and role in MODEL_ROLES:
                    if first_targets is None:
                        first_targets = {"nozzle_c": nozzle, "bed_c": bed}
                    if nozzle is not None:
                        nozzle_targets.add(nozzle)
                    if bed is not None:
                        bed_targets.add(bed)
    time_seconds = None
    if time_label:
        pieces = re.findall(r"(\d+(?:\.\d+)?)\s*([dhms])", time_label)
        if pieces:
            units = {"d": 86400, "h": 3600, "m": 60, "s": 1}
            time_seconds = sum(float(n) * units[u] for n, u in pieces)
    return {
        "scope": "metadata and commanded targets only; not a toolpath safety certificate",
        "generator": generator,
        "layer_count": int(layers) if layers is not None else None,
        "max_z_mm": max_z,
        "estimated_time": time_label,
        "estimated_time_seconds": time_seconds,
        "filament_grams": mass if mass is not None else fallback_mass,
        "filament_mm": filament_mm,
        "bed_type": bed_type,
        "first_model_targets": first_targets,
        "model_nozzle_targets_c": sorted(nozzle_targets),
        "model_bed_targets_c": sorted(bed_targets),
        "warnings": []
        if first_targets
        else ["No labelled model extrusion found; targets unknown."],
    }


def slice_model(
    stl_path: str | Path,
    out_dir: str | Path,
    *,
    filament_profile: str | Path,
    machine_profile: str | Path = DEFAULT_MACHINE,
    process_profile: str | Path = DEFAULT_PROCESS,
    profile_roots: Sequence[str | Path] = (DEFAULT_PROFILES,),
    machine_overrides: Mapping[str, Any] | None = None,
    process_overrides: Mapping[str, Any] | None = None,
    filament_overrides: Mapping[str, Any] | None = None,
    bed_type: str = "Textured PEI Plate",
    critical_heights_mm: Sequence[float] = (),
    orca_path: str | Path = DEFAULT_ORCA,
    timeout: float = 300.0,
    export_project: bool = False,
) -> dict[str, Any]:
    """Slice one STL, preserving its orientation and leaving GUI profiles alone.

    Creates a unique run directory with flattened presets, G-code, optional 3MF, log,
    isolated Orca settings directory, and slice.json. Preset G-code is preserved;
    inputs should be trusted local profiles.
    """
    source = Path(stl_path).expanduser().resolve(strict=True)
    if source.suffix.lower() != ".stl" or source.stat().st_size == 0:
        raise ValueError("Expected a nonempty STL input")
    orca = Path(orca_path).expanduser().resolve(strict=True)
    settings: dict[str, dict[str, Any]] = {}
    profile_inputs = {}
    overrides = {
        "machine": machine_overrides,
        "process": process_overrides,
        "filament": filament_overrides,
    }
    for kind, profile in (
        ("machine", machine_profile),
        ("process", process_profile),
        ("filament", filament_profile),
    ):
        profile_path = Path(profile).expanduser().resolve(strict=True)
        value = resolve_preset(profile_path, profile_roots=profile_roots, expected_type=kind)
        custom = dict(overrides[kind] or {})
        if {"type", "inherits", "from", "name"} & custom.keys():
            raise ValueError("Overrides must change settings, not preset identity or inheritance")
        value.update(custom)
        settings[kind] = value
        profile_inputs[kind] = {"path": str(profile_path), "sha256": _sha256(profile_path)}
    machine = settings["machine"]
    # Orca CLI compares compatibility with a user machine's *inherits* name,
    # not its name/ID. Retain that identity on the fully resolved run copy.
    for kind in ("process", "filament"):
        compatible = settings[kind].get("compatible_printers", [])
        if compatible and machine["name"] not in compatible:
            raise ValueError(f"{kind} preset is not compatible with {machine['name']}")
    machine["inherits"] = machine["name"]
    machine["name"] += " (AI run)"
    machine["printer_settings_id"] = machine["name"]
    settings["process"]["print_settings_id"] = settings["process"]["name"]
    fixes = []
    relative = str(machine.get("use_relative_e_distances", "1")).lower() in {"1", "true"}
    layer_gcode = machine.get("layer_change_gcode", "")
    if relative and not re.search(r"(?m)^\s*G92\s+E0(?:\.0*)?(?:\s|;|$)", layer_gcode):
        machine["layer_change_gcode"] = layer_gcode.rstrip() + "\nG92 E0\n"
        fixes.append("Added G92 E0 to run-local layer_change_gcode for Orca relative-E validation.")
    settings["process"]["curr_bed_type"] = bed_type
    target = Path(out_dir).expanduser().resolve()
    target.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="slice-", dir=target))
    preset_paths = {}
    for kind, value in settings.items():
        preset_path = run / f"{kind}.json"
        preset_path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
        preset_paths[kind] = preset_path
    project = run / "plate.3mf"
    datadir = run / "orca-data"
    datadir.mkdir()
    command = [
        str(orca),
        "--datadir",
        str(datadir),
        "--load-settings",
        f"{preset_paths['machine']};{preset_paths['process']}",
        "--load-filaments",
        str(preset_paths["filament"]),
        "--slice",
        "0",
        "--outputdir",
        str(run),
        "--arrange",
        "1",
        "--orient",
        "0",
        str(source),
    ]
    if export_project:
        command[1:1] = ["--export-3mf", str(project)]
    log = run / "orca.log"
    try:
        with log.open("w", encoding="utf-8") as stream:
            result = subprocess.run(
                command,
                stdout=stream,
                stderr=subprocess.STDOUT,
                timeout=timeout,
                check=False,
                cwd=run,
            )
    except subprocess.TimeoutExpired as error:
        raise SliceError(f"Orca timed out after {timeout:g}s. Log: {log}") from error
    if result.returncode:
        raise SliceError(f"Orca exited {result.returncode}. Log: {log}")
    gcodes = list(run.glob("*.gcode"))
    if not gcodes and project.is_file():
        with zipfile.ZipFile(project) as archive:
            members = [
                n for n in archive.namelist() if re.fullmatch(r"Metadata/plate_\d+\.gcode", n)
            ]
            if len(members) == 1:
                extracted = run / "plate_1.gcode"
                extracted.write_bytes(archive.read(members[0]))
                gcodes = [extracted]
    if (
        len(gcodes) != 1
        or gcodes[0].stat().st_size == 0
        or (export_project and not project.is_file())
    ):
        raise SliceError(f"Expected one nonempty plate G-code (and requested 3MF). Log: {log}")
    gcode = gcodes[0]
    inspection = inspect_gcode(gcode)
    if not inspection["layer_count"] or not inspection["first_model_targets"]:
        raise SliceError(f"Orca output has no layer/model-extrusion evidence. Log: {log}")
    nozzle = machine.get("nozzle_diameter", "0.4")
    nozzle = nozzle[0] if isinstance(nozzle, list) else nozzle

    def preset_width(value: Any, fallback_mm: float) -> float:
        width_text = str(value).strip()
        width = (
            float(width_text[:-1]) * float(nozzle) / 100
            if width_text.endswith("%")
            else float(width_text)
        )
        if width < 0:
            raise ValueError("Orca line width cannot be negative")
        return width or fallback_mm

    first_layer_width = preset_width(
        settings["process"].get("initial_layer_line_width", "0.5"), float(nozzle) * 1.25
    )
    support_width = preset_width(
        settings["process"].get("support_line_width", first_layer_width), first_layer_width
    )
    inspection["first_layer"] = inspect_first_layer(
        gcode, line_width_mm=first_layer_width, support_width_mm=support_width
    )
    inspection["layer_audit"] = inspect_layer_transitions(
        gcode,
        line_width_mm=preset_width(
            settings["process"].get("line_width", first_layer_width), first_layer_width
        ),
        support_width_mm=support_width,
        layer_height_mm=float(settings["process"].get("layer_height", "0.2")),
        support_gap_mm=float(settings["process"].get("support_top_z_distance", "0.15")),
        critical_heights_mm=list(critical_heights_mm),
    )
    report: dict[str, Any] = {
        "schema_version": 1,
        "source": {"path": str(source), "sha256": _sha256(source)},
        "gcode_path": str(gcode),
        "gcode_sha256": _sha256(gcode),
        "project_path": str(project) if project.is_file() else None,
        "project_sha256": _sha256(project) if project.is_file() else None,
        "run_dir": str(run),
        "log_path": str(log),
        "manifest_path": str(run / "slice.json"),
        "slicer_path": str(orca),
        "slicer_version": inspection["generator"],
        "profile_inputs": profile_inputs,
        "resolved_profiles": {
            kind: {"path": str(path), "sha256": _sha256(path)}
            for kind, path in preset_paths.items()
        },
        "settings": settings,
        "adjustments": fixes,
        "command": command,
        "inspection": inspection,
    }
    (run / "slice.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report
