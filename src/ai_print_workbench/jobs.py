"""Local, inspectable preparation and printer jobs shared by CLI and MCP."""

from __future__ import annotations

import contextlib
import hashlib
import importlib.metadata
import importlib.util
import io
import json
import math
import re
import shutil
import tempfile
import time
from pathlib import Path

from .paths import project_root
from .qa import (
    add_printability_findings,
    add_toolpath_findings,
    findings,
    review_ready,
    validate_resolutions,
)

ROOT = project_root()
DEFAULT_FILAMENT = ROOT / "profiles/materials/sunlu-pla-plus-ecc.json"


def explicitly_rejected_source(path: str | Path) -> bool:
    """Preserve a source author's explicit do-not-print marker at every gate."""
    return "DO_NOT_PRINT" in Path(path).stem.upper()


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def recipe_digest(job: dict) -> str:
    value = {key: job[key] for key in ("model_path", "params", "inputs", "versions")}
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def save_job(path: Path, data: dict) -> None:
    """Atomic replacement avoids a half-written manifest after interruption."""
    path = Path(path)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
        json.dump(data, stream, indent=2, allow_nan=False)
        stream.write("\n")
        temporary = Path(stream.name)
    temporary.replace(path)


def load_job(path: str | Path) -> dict:
    data = json.loads(Path(path).read_text())
    if data.get("schema_version") != 1:
        raise ValueError("Unsupported job schema")
    return data


def import_gcode_job(
    gcode_path: str | Path, out_dir: str | Path, *, project_path: str | Path | None = None
) -> dict:
    """Bring an existing CC1 Orca G-code into the ordinary review and printer gates."""
    from .slicing.first_layer import inspect_first_layer
    from .slicing.layer_audit import inspect_layer_transitions
    from .slicing.orca import inspect_gcode

    source = Path(gcode_path).expanduser().resolve(strict=True)
    if source.suffix.lower() != ".gcode" or source.stat().st_size == 0:
        raise ValueError("Import needs a nonempty .gcode file")
    if explicitly_rejected_source(source):
        raise ValueError("Source is explicitly marked DO_NOT_PRINT")
    project = Path(project_path).expanduser().resolve(strict=True) if project_path else None
    if project and (project.suffix.lower() != ".3mf" or explicitly_rejected_source(project)):
        raise ValueError("Project must be a printable .3mf source")
    project_hash = digest(project) if project else None
    wanted = {
        "printer_model", "line_width", "initial_layer_line_width", "support_line_width",
        "layer_height", "support_top_z_distance", "enable_support",
    }
    settings = {}
    last_nozzle_target = last_bed_target = None
    with source.open(encoding="utf-8", errors="replace") as stream:
        for raw in stream:
            line = raw.strip()
            command = line.split(";", 1)[0].strip().upper()
            if command:
                opcode = command.split()[0]
                if opcode == "TURN_OFF_HEATERS":
                    last_nozzle_target = last_bed_target = 0.0
                elif opcode in {"M104", "M109", "M140", "M190"}:
                    target_match = re.search(r"\b[SR]\s*([-+]?\d+(?:\.\d+)?)", command)
                    if target_match:
                        target_value = float(target_match[1])
                        if opcode in {"M104", "M109"}:
                            last_nozzle_target = target_value
                        else:
                            last_bed_target = target_value
            match = re.fullmatch(r";\s*([a-z_]+)\s*=\s*(.*?)\s*", line)
            if match and match[1] in wanted:
                settings[match[1]] = match[2]
            elif line.startswith(";printer_model:") and "printer_model" not in settings:
                settings["printer_model"] = line.partition(":")[2].strip()
    if settings.get("printer_model") != "Elegoo Centauri Carbon":
        raise ValueError("G-code does not identify the configured Elegoo Centauri Carbon")
    if last_nozzle_target != 0 or last_bed_target != 0:
        raise ValueError("G-code has no heater-off command at the end")

    def setting(name: str, *, allow_zero=False, maximum=2.0) -> float:
        try:
            value = float(settings[name])
        except (KeyError, ValueError) as error:
            raise ValueError(f"Orca G-code is missing numeric {name}") from error
        if (
            not math.isfinite(value)
            or value < 0
            or value > maximum
            or (value == 0 and not allow_zero)
        ):
            raise ValueError(f"Orca G-code has invalid {name}")
        return value

    line_width = setting("line_width")
    first_width = setting("initial_layer_line_width")
    support_width = setting("support_line_width", allow_zero=True) or line_width
    layer_height = setting("layer_height")
    support_gap = setting("support_top_z_distance", allow_zero=True)
    target = Path(out_dir).expanduser().resolve()
    target.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="imported-gcode-", dir=target))
    gcode = run / "plate.gcode"
    shutil.copyfile(source, gcode)
    source_hash = digest(source)
    gcode_hash = digest(gcode)
    if source_hash != gcode_hash:
        raise ValueError("G-code source changed during import")
    inspection = inspect_gcode(gcode)
    if not inspection["generator"] or "OrcaSlicer" not in inspection["generator"]:
        raise ValueError("Import currently supports OrcaSlicer G-code only")
    if not inspection["layer_count"] or not inspection["first_model_targets"]:
        raise ValueError("G-code has no labelled model extrusion or layer count")
    if (
        any(value <= 0 for value in inspection["model_nozzle_targets_c"])
        or not inspection["model_nozzle_targets_c"]
        or not inspection["model_bed_targets_c"]
    ):
        raise ValueError("G-code has no valid model-print nozzle/bed targets")
    inspection["first_layer"] = inspect_first_layer(
        gcode, line_width_mm=first_width, support_width_mm=support_width
    )
    inspection["layer_audit"] = inspect_layer_transitions(
        gcode, line_width_mm=line_width, support_width_mm=support_width,
        layer_height_mm=layer_height, support_gap_mm=support_gap,
    )
    audit = inspection["layer_audit"]
    if audit["complete"] and audit["layers_analyzed"] != inspection["layer_count"]:
        audit["complete"] = False
        audit["problems"].append(
            f"Orca declared {inspection['layer_count']} layers, "
            f"but {audit['layers_analyzed']} were analyzed"
        )
    if project and digest(project) != project_hash:
        raise ValueError("3MF project changed during import")
    report = {
        "schema_version": 1,
        "source": {"path": str(source), "sha256": source_hash},
        "gcode_path": str(gcode), "gcode_sha256": gcode_hash,
        "project_path": str(project) if project else None, "project_sha256": project_hash,
        "run_dir": str(run), "log_path": None,
        "manifest_path": str(run / "slice.json"),
        "slicer_path": None, "slicer_version": inspection["generator"],
        "profile_inputs": {}, "resolved_profiles": {},
        "settings": {"machine": {"name": settings["printer_model"]},
                     "process": settings, "filament": {}},
        "adjustments": [
            "Imported Orca G-code; mesh geometry not independently validated "
            "and resolved slicer profiles unavailable"
        ],
        "command": [], "inspection": inspection,
    }
    (run / "slice.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    job_path = run / "job.json"
    job = {
        "schema_version": 1, "qa_schema_version": 2,
        "job_path": str(job_path), "state": "sliced",
        "model_path": str(source), "source_kind": "imported_gcode", "params": {},
        "inputs": [
            {"path": str(source), "sha256": source_hash},
            *([{"path": str(project), "sha256": project_hash}] if project else []),
        ],
        "versions": {name: importlib.metadata.version(name) for name in ("shapely", "trimesh")},
        "artifacts": {
            "gcode": {"path": str(gcode), "sha256": gcode_hash},
            "slice_manifest": {"path": str(run / "slice.json"),
                               "sha256": digest(run / "slice.json")},
        },
        "slice": report, "review": None, "printer": {},
        "qa_findings": [{
            "id": "imported_gcode_source",
            "message": (
                "Imported G-code has no checked CAD/STL source or resolved preset record. "
                "Inspect the full plate, orientation, material and toolpath in Orca before upload."
            ),
        }],
    }
    add_toolpath_findings(job)
    job["recipe_sha256"] = recipe_digest(job)
    save_job(job_path, job)
    return job


def prepare_job(
    model_path: str | Path,
    out_dir: str | Path,
    *,
    params: dict | None = None,
    slice: bool = True,
    filament_profile: str | Path = DEFAULT_FILAMENT,
    machine_profile: str | Path | None = None,
    process_profile: str | Path | None = None,
    process_overrides: dict | None = None,
) -> dict:
    start = time.monotonic()
    from .validation import validate_mesh, validate_shape
    from .validation.printability import analyze_printability

    source = Path(model_path).expanduser().resolve(strict=True)
    if source.suffix.lower() not in {".py", ".stl"}:
        raise ValueError("Source must be a trusted CadQuery .py model or an oriented .stl")
    if slice and explicitly_rejected_source(source):
        raise ValueError("Source is explicitly marked DO_NOT_PRINT; only geometry-only audit is allowed")
    params = {} if params is None else params
    if not isinstance(params, dict):
        raise TypeError("params must be a JSON object")
    # Validate before model execution, and keep a detached JSON copy.
    params = json.loads(json.dumps(params, allow_nan=False))
    if source.suffix.lower() == ".py":
        dependencies = sorted(
            set(source.parent.rglob("*.py")) | set((Path(__file__).parent / "cad").rglob("*.py"))
        )
    else:
        dependencies = [source]
    inputs = [{"path": str(path), "sha256": digest(path)} for path in dependencies]
    target = Path(out_dir).expanduser().resolve()
    target.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix=source.parent.name + "-", dir=target))
    job_path = run / "job.json"
    job = {
        "schema_version": 1,
        "qa_schema_version": 2,
        "job_path": str(job_path),
        "state": "building",
        "model_path": str(source),
        "source_kind": "cadquery" if source.suffix.lower() == ".py" else "oriented_stl",
        "params": params,
        "inputs": inputs,
        "versions": {
            name: importlib.metadata.version(name) for name in ("cadquery", "trimesh", "numpy")
        },
        "artifacts": {},
        "review": None,
        "printer": {},
    }
    job["recipe_sha256"] = recipe_digest(job)
    save_job(job_path, job)
    try:
        if source.suffix.lower() == ".py":
            import cadquery as cq

            spec = importlib.util.spec_from_file_location("ai_print_job_model", source)
            module = importlib.util.module_from_spec(spec)
            # Diagnostic prints must never corrupt MCP's stdio transport.
            with contextlib.redirect_stdout(io.StringIO()) as captured:
                spec.loader.exec_module(module)
                if callable(getattr(module, "build", None)):
                    part = module.build(params)
                elif callable(getattr(module, "build_model", None)) and not params:
                    part = module.build_model()
                else:
                    raise ValueError(
                        "Expose build(params), or build_model() for an unparameterized model"
                    )
            (run / "model.log").write_text(captured.getvalue())
            if isinstance(part, cq.Workplane):
                values = part.vals()
                shape = values[0] if len(values) == 1 else cq.Compound.makeCompound(values)
            else:
                shape = part
            job["geometry"] = validate_shape(shape)
            for extension in ("step", "stl"):
                path = run / f"model.{extension}"
                cq.exporters.export(shape, str(path), tolerance=0.01, angularTolerance=0.1)
                job["artifacts"][extension] = {"path": str(path), "sha256": digest(path)}
            cad = job["geometry"]
        else:
            if params:
                raise ValueError("STL input has no model parameters")
            path = run / "model.stl"
            shutil.copyfile(source, path)
            job["artifacts"]["stl"] = {"path": str(path), "sha256": digest(path)}
            cad = None
        job["mesh"] = validate_mesh(run / "model.stl", cad)
        if cad is None:
            job["geometry"] = {
                "source": "oriented_stl",
                "size_mm": job["mesh"]["size_mm"],
                "volume_mm3": job["mesh"]["volume_mm3"],
                "scope": "mesh geometry only; no editable CAD or CAD-to-STL comparison",
            }
            job.setdefault("qa_findings", []).append({
                "id": "imported_stl_scale",
                "message": (
                    "STL has no reliable unit declaration; compare the measured millimetre "
                    "dimensions with the intended part before review."
                ),
            })
        job["printability"] = analyze_printability(run / "model.stl")
        add_printability_findings(job)
        if cad is not None:
            views = [("isometric", (1, -1, 1)), ("top", (0, 0, 1))]
            if job["mesh"]["orientation"]["review_required"]:
                views.append(("bottom", (0, 0, -1)))
            for name, direction in views:
                path = run / f"{name}.svg"
                cq.exporters.export(
                    shape,
                    str(path),
                    opt={
                        "projectionDir": direction,
                        "showAxes": False,
                        "showHidden": False,
                        "width": 800,
                        "height": 600,
                    },
                )
                job["artifacts"][name] = {"path": str(path), "sha256": digest(path)}
        job["state"] = "geometry_validated"
        if slice:
            from .slicing import slice_model

            critical_heights = []
            for surface in job["mesh"]["orientation"]["elevated_downward_surfaces"]:
                if surface["area_mm2"] >= 50 and max(surface["span_xy_mm"]) >= 20:
                    z = surface["height_above_bed_mm"]
                    if all(abs(z - previous) > 0.5 for previous in critical_heights):
                        critical_heights.append(z)
            patch = job["printability"]["facts"].get("screen_patch")
            if patch:
                relative_z = patch["z_min"] - job["mesh"]["orientation"]["bed_plane_source_z_mm"]
                if all(abs(relative_z - z) > 0.5 for z in critical_heights):
                    critical_heights.append(relative_z)
            options = {
                key: value
                for key, value in {
                    "machine_profile": machine_profile,
                    "process_profile": process_profile,
                }.items()
                if value is not None
            }
            result = slice_model(
                run / "model.stl",
                run,
                filament_profile=filament_profile,
                process_overrides=process_overrides,
                critical_heights_mm=critical_heights,
                **options,
            )
            job["slice"] = result
            add_toolpath_findings(job)
            manifest = Path(result["manifest_path"])
            job["artifacts"]["slice_manifest"] = {
                "path": str(manifest),
                "sha256": digest(manifest),
            }
            for key, pathkey, hashkey in [
                ("gcode", "gcode_path", "gcode_sha256"),
                ("3mf", "project_path", "project_sha256"),
            ]:
                if result[pathkey]:
                    job["artifacts"][key] = {"path": result[pathkey], "sha256": result[hashkey]}
            job["state"] = "sliced"
        # Source changes while building cannot be silently recorded as a checked job.
        for item in inputs:
            if digest(Path(item["path"])) != item["sha256"]:
                raise ValueError("Model source changed during preparation; rebuild")
        job["elapsed_seconds"] = round(time.monotonic() - start, 3)
        save_job(job_path, job)
    except Exception as error:
        job.update(
            state="failed", error=str(error), elapsed_seconds=round(time.monotonic() - start, 3)
        )
        save_job(job_path, job)
        raise
    return job


def check_job(path: str | Path) -> dict:
    """Cheap explicit reuse check; does not rebuild, reslice or access a printer."""
    start = time.monotonic()
    job = load_job(path)
    problems = []
    if job.get("recipe_sha256") != recipe_digest(job):
        problems.append("Recipe parameters or input record changed; rebuild")
    if job["state"] not in {"geometry_validated", "sliced"}:
        problems.append(f"Job is {job['state']}")
    if job["state"] == "sliced" and explicitly_rejected_source(job["model_path"]):
        problems.append("Source is explicitly marked DO_NOT_PRINT")
    items = job["inputs"] + list(job["artifacts"].values())
    if "slice" in job:
        sliced = job["slice"]
        items += list(sliced["profile_inputs"].values())
        items += list(sliced["resolved_profiles"].values())
        stl = job["artifacts"].get("stl", {})
        gcode = job["artifacts"].get("gcode", {})
        expected_slice_source = (
            job["inputs"][0]["sha256"] if job.get("source_kind") == "imported_gcode"
            else stl.get("sha256")
        )
        if sliced["source"].get("sha256") != expected_slice_source:
            problems.append("Slice source does not match the checked input")
        if (
            job.get("source_kind") == "imported_gcode"
            and len(job["inputs"]) > 1
            and sliced.get("project_sha256") != job["inputs"][1]["sha256"]
        ):
            problems.append("Slice project does not match the checked 3MF")
        if sliced.get("gcode_sha256") != gcode.get("sha256"):
            problems.append("Slice result does not match the checked G-code")
        manifest = job["artifacts"].get("slice_manifest")
        if manifest:
            try:
                if json.loads(Path(manifest["path"]).read_text()) != sliced:
                    problems.append("Slice manifest differs from the job record")
            except (OSError, ValueError, TypeError):
                problems.append("Slice manifest is unreadable")
    for item in items:
        file = Path(item["path"])
        if not file.is_file() or digest(file) != item["sha256"]:
            problems.append(f"Changed or missing: {file}")
    current_findings = findings(job)
    reviewed = review_ready(job)
    return {
        "valid": not problems,
        "problems": problems,
        "job_path": str(Path(path).resolve()),
        "state": job["state"],
        "reviewed": reviewed,
        "ready_for_upload": not problems and job["state"] == "sliced" and reviewed,
        "findings": current_findings,
        "warnings": [finding["message"] for finding in current_findings],
        "orientation_warnings": job.get("mesh", {}).get("orientation", {}).get("warnings", []),
        "elapsed_seconds": round(time.monotonic() - start, 4),
    }


def review_job(path: str | Path, note: str, resolutions: dict | None = None) -> dict:
    """Record the caller's actual CAD/toolpath review, not a new user approval gate."""
    check = check_job(path)
    if not check["valid"]:
        raise ValueError("; ".join(check["problems"]))
    if not note.strip():
        raise ValueError("Record what was actually inspected")
    job = load_job(path)
    resolutions = validate_resolutions(job, resolutions)
    job["review"] = {
        "note": note.strip(),
        "finding_resolutions": resolutions,
        "orientation_warnings": job.get("mesh", {}).get("orientation", {}).get("warnings", []),
        "stl_sha256": job["artifacts"].get("stl", {}).get("sha256"),
        "gcode_sha256": job["artifacts"].get("gcode", {}).get("sha256"),
        "at_unix": time.time(),
    }
    save_job(Path(path), job)
    return job


async def upload_job(path: str | Path, controller) -> dict:
    check = check_job(path)
    if not check["valid"]:
        raise ValueError("; ".join(check["problems"]))
    job = load_job(path)
    if not check["ready_for_upload"]:
        raise ValueError("Slice the job and record its actual model/toolpath review before upload")
    artifact = job["artifacts"]["gcode"]
    source = Path(job["model_path"])
    label = (
        source.stem
        if job.get("source_kind") in {"oriented_stl", "imported_gcode"}
        else source.parent.name
    )
    name = f"{label[:40]}_{artifact['sha256'][:12]}.gcode"
    result = await controller.upload(
        artifact["path"], expected_sha256=artifact["sha256"], remote_name=name
    )
    job["printer"]["upload"] = result
    save_job(Path(path), job)
    return result


async def start_job(path: str | Path, controller, *, approved: bool, bed_clear: bool) -> dict:
    """One start attempt per job record; uncertainty persists across invocations."""
    from .printer.connection import CommandRejected, IdentityMismatch, PreflightError

    if approved is not True or bed_clear is not True:
        raise ValueError("Start needs existing user authorization and current bed-clear evidence")
    check = check_job(path)
    if not check["valid"]:
        raise ValueError("; ".join(check["problems"]))
    job = load_job(path)
    if not check["ready_for_upload"] or not job["printer"].get("upload"):
        raise ValueError("Job must be reviewed and uploaded first")
    if job["printer"].get("start_attempt"):
        raise ValueError(
            "Start already attempted; reconcile printer state. Never retry START blindly"
        )
    artifact = job["artifacts"]["gcode"]
    receipt = job["printer"]["upload"]
    if hasattr(controller, "config_path"):
        from .printer.connection import load_config

        host, board = load_config(controller.config_path)
        if receipt.get("target") != {"host": host, "mainboard_id": board}:
            raise ValueError("Upload receipt belongs to another printer target")
    if receipt["artifact"]["sha256"] != artifact["sha256"]:
        raise ValueError("Upload receipt does not match this G-code")
    # Exclusive creation also prevents two simultaneous CLI/MCP start calls.
    marker = Path(path).with_suffix(".start-attempt")
    with marker.open("x") as stream:
        stream.write(str(time.time()))
    job["printer"]["start_attempt"] = {"at_unix": time.time(), "outcome": "pending"}
    save_job(Path(path), job)
    try:
        result = await controller.start(
            artifact["path"],
            expected_sha256=artifact["sha256"],
            remote_name=receipt["filename"],
            approved=approved,
            bed_clear=bed_clear,
        )
    except (PreflightError, IdentityMismatch, CommandRejected) as error:
        attempt = job["printer"].pop("start_attempt")
        attempt.update(outcome="rejected", error=str(error))
        job["printer"].setdefault("rejected_attempts", []).append(attempt)
        save_job(Path(path), job)
        marker.unlink()
        raise
    except Exception as error:
        job["printer"]["start_attempt"].update(outcome="failed_or_unknown", error=str(error))
        save_job(Path(path), job)
        raise
    job["printer"]["start_attempt"].update(outcome="accepted", result=result)
    save_job(Path(path), job)
    return result


def repeat_job(path: str | Path, out_dir: str | Path) -> dict:
    """Create a record for a separately requested reprint, reusing checked artifacts."""
    check = check_job(path)
    if not check["valid"]:
        raise ValueError("; ".join(check["problems"]))
    job = load_job(path)
    attempt = job["printer"].get("start_attempt", {})
    if attempt.get("outcome") in ("pending", "failed_or_unknown"):
        raise ValueError("Reconcile the uncertain start before creating a reprint")
    target = Path(out_dir).expanduser().resolve()
    target.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="reprint-", dir=target))
    job["reprint_of"] = str(Path(path).resolve())
    job["job_path"] = str(run / "job.json")
    job["printer"].pop("start_attempt", None)
    save_job(run / "job.json", job)
    return {
        "job_path": job["job_path"],
        "reused_artifacts": True,
        "upload_receipt_available": bool(job["printer"].get("upload")),
    }
