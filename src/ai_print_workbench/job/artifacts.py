from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from ai_print_workbench.validation import validate_mesh


@dataclass(frozen=True)
class MeshEvidence:
    path: str
    watertight: bool
    components: int
    volume_mm3: float
    bounds_mm: list[list[float]]
    orientation: dict[str, object]

    @property
    def passed(self) -> bool:
        return self.watertight and self.components == 1 and self.volume_mm3 > 0


@dataclass(frozen=True)
class GcodeEvidence:
    path: str
    size_bytes: int
    sha256: str
    layers: int | None
    estimated_time: str | None
    filament_g: float | None
    nozzle_c: float | None
    bed_c: float | None
    support_enabled: bool | None
    brim_width_mm: float | None
    brim_gap_mm: float | None
    heaters_off_at_end: bool

    @property
    def passed(self) -> bool:
        return self.size_bytes > 0 and self.heaters_off_at_end


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def inspect_mesh(path: Path) -> MeshEvidence:
    checked = validate_mesh(path)
    return MeshEvidence(
        path=str(path.resolve()),
        watertight=checked["watertight"],
        components=checked["components"],
        volume_mm3=checked["volume_mm3"],
        bounds_mm=checked["bounds_mm"],
        orientation=checked["orientation"],
    )


def _comment_value(text: str, key: str) -> str | None:
    match = re.search(rf"^;\s*{re.escape(key)}\s*=\s*(.+?)\s*$", text, re.MULTILINE)
    return match.group(1).strip() if match else None


def _float_comment(text: str, key: str) -> float | None:
    value = _comment_value(text, key)
    if value is None:
        return None
    match = re.search(r"[-+]?\d+(?:\.\d+)?", value)
    return float(match.group()) if match else None


def inspect_gcode(path: Path) -> GcodeEvidence:
    text = path.read_text(encoding="utf-8", errors="replace")
    layer_match = re.search(r"^;\s*total layer number:\s*(\d+)\s*$", text, re.MULTILINE)
    time_match = re.search(r"^;\s*estimated printing time \(normal mode\)\s*=\s*(.+)$", text, re.MULTILINE)
    grams = _float_comment(text, "total filament used [g]")
    if grams is None:
        grams = _float_comment(text, "filament used [g]")
    support_raw = _comment_value(text, "enable_support")
    support = None if support_raw is None else support_raw.strip().lower() not in {"0", "false", "no"}
    tail = "\n".join(text.splitlines()[-1200:])
    heaters_off = "TURN_OFF_HEATERS" in tail or (
        bool(re.search(r"\bM10[49]\s+S0(?:\D|$)", tail))
        and bool(re.search(r"\bM1(?:40|90)\s+S0(?:\D|$)", tail))
    )
    return GcodeEvidence(
        path=str(path.resolve()),
        size_bytes=path.stat().st_size,
        sha256=sha256_file(path),
        layers=int(layer_match.group(1)) if layer_match else None,
        estimated_time=time_match.group(1).strip() if time_match else None,
        filament_g=grams,
        nozzle_c=_float_comment(text, "nozzle_temperature"),
        bed_c=_float_comment(text, "hot_plate_temp"),
        support_enabled=support,
        brim_width_mm=_float_comment(text, "brim_width"),
        brim_gap_mm=_float_comment(text, "brim_object_gap"),
        heaters_off_at_end=heaters_off,
    )


def evidence_dict(value: MeshEvidence | GcodeEvidence) -> dict[str, object]:
    data = asdict(value)
    data["passed"] = value.passed
    return data
