from __future__ import annotations

from pathlib import Path

import cadquery as cq
from cadquery import exporters

from ai_print_workbench.cad.primitives import hex_prism, rounded_plate, through_hole

LENGTH = 120.0
WIDTH = 90.0
BASE_H = 4.0
CORNER_R = 4.0

HOLE_ROWS = {
    "A": (30.0, [2.0, 2.2, 2.4, 2.6]),
    "B": (19.0, [3.0, 3.2, 3.4, 3.6]),
    "C": (8.0, [4.0, 4.2, 4.4, 4.6]),
}
HOLE_X = [-45.0, -33.0, -21.0, -9.0]
PRECISION_HOLES = [6.0, 6.1, 6.2, 6.3, 6.4]
NUT_TRAPS_AF = [5.5, 5.7, 5.9]
SLOT_WIDTHS = [2.0, 2.2, 2.4, 3.0, 3.2, 3.4]
WALLS = [0.8, 1.2, 1.6, 2.0]
POST_DIAMETERS = [5.0, 8.0, 10.0]


def _engrave(part: cq.Workplane, label: str, x: float, y: float, size: float = 3.0) -> cq.Workplane:
    return part.faces(">Z").workplane().center(x, y).text(label, size, -0.35, combine="cut")


def build_model() -> cq.Workplane:
    part = rounded_plate(LENGTH, WIDTH, BASE_H, CORNER_R)

    for label, (y, diameters) in HOLE_ROWS.items():
        for x, diameter in zip(HOLE_X, diameters, strict=True):
            part = through_hole(part, x, y, diameter)
        part = _engrave(part, label, -55.0, y - 1.5)

    precision_x = [6.0, 18.0, 30.0, 42.0, 53.0]
    for x, diameter in zip(precision_x, PRECISION_HOLES, strict=True):
        part = through_hole(part, x, 30.0, diameter)
    part = _engrave(part, "D", 0.0, 28.5)

    for x, af in zip([12.0, 30.0, 48.0], NUT_TRAPS_AF, strict=True):
        cutter = hex_prism(af, 2.6).translate((x, 17.0, BASE_H - 2.6))
        part = part.cut(cutter)
    part = _engrave(part, "E", 1.0, 15.5)

    slot_x = [5.0, 15.0, 25.0, 35.0, 45.0, 54.0]
    for x, width in zip(slot_x, SLOT_WIDTHS, strict=True):
        cutter = (
            cq.Workplane("XY")
            .center(x, 4.0)
            .slot2D(8.0, width)
            .extrude(BASE_H + 2.0)
            .translate((0.0, 0.0, -1.0))
        )
        part = part.cut(cutter)
    part = _engrave(part, "F", 0.0, 2.5)

    for x, diameter in zip([-44.0, -26.0, -7.0], POST_DIAMETERS, strict=True):
        post = cq.Workplane("XY").center(x, -20.0).circle(diameter / 2.0).extrude(8.0)
        part = part.union(post)
    part = _engrave(part, "G", -55.0, -21.5)

    for y, wall in zip([-12.0, -20.0, -28.0, -36.0], WALLS, strict=True):
        fin = cq.Workplane("XY").box(16.0, wall, 10.0, centered=(True, True, False))
        part = part.union(fin.translate((30.0, y, BASE_H)))
    part = _engrave(part, "H", 16.0, -38.5)

    return part


def export_model(root: Path) -> tuple[Path, Path]:
    model = build_model()
    step_path = root / "build" / "step" / "functional_calibration_plate_v1.step"
    stl_path = root / "build" / "stl" / "functional_calibration_plate_v1.stl"
    step_path.parent.mkdir(parents=True, exist_ok=True)
    stl_path.parent.mkdir(parents=True, exist_ok=True)
    exporters.export(model, str(step_path))
    exporters.export(model, str(stl_path), tolerance=0.01, angularTolerance=0.1)
    return step_path, stl_path


if __name__ == "__main__":
    repo_root = Path(__file__).resolve().parents[3]
    step, stl = export_model(repo_root)
    print(step)
    print(stl)
