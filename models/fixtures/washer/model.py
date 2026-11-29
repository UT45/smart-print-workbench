"""A washer in millimeters: outer diameter, inner diameter and thickness."""

from __future__ import annotations

import argparse
import math
from numbers import Real
from pathlib import Path

import cadquery as cq
from cadquery import exporters

DEFAULT_PARAMS = {"outer_diameter": 20.0, "inner_diameter": 6.0, "thickness": 2.0}


def build(params: dict | None = None) -> cq.Workplane:
    """Return a solid washer on Z=0; dimensions are diameters, never radii."""
    if params is None:
        params = {}
    if not isinstance(params, dict):
        raise TypeError("params must be a dictionary")
    unknown = set(params) - DEFAULT_PARAMS.keys()
    if unknown:
        raise ValueError(f"Unknown washer parameters: {sorted(unknown, key=str)}")
    dimensions = DEFAULT_PARAMS | params
    for name, value in dimensions.items():
        if (
            isinstance(value, bool)
            or not isinstance(value, Real)
            or not math.isfinite(value)
            or value <= 0
        ):
            raise ValueError(f"{name} must be a finite positive number in millimeters")
    outer = float(dimensions["outer_diameter"])
    inner = float(dimensions["inner_diameter"])
    if inner >= outer:
        raise ValueError("inner_diameter must be smaller than outer_diameter")
    return (
        cq.Workplane("XY")
        .circle(outer / 2)
        .circle(inner / 2)
        .extrude(float(dimensions["thickness"]))
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    for name, default in DEFAULT_PARAMS.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=float, default=default)
    args = parser.parse_args(argv)
    try:
        part = build({name: getattr(args, name) for name in DEFAULT_PARAMS})
    except (TypeError, ValueError) as error:
        parser.error(str(error))
    shape = part.val()
    if not shape.isValid() or len(shape.Solids()) != 1 or shape.Volume() <= 0:
        raise ValueError("Washer build did not produce one valid solid")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for extension in ("step", "stl"):
        path = args.out_dir / f"washer.{extension}"
        exporters.export(part, str(path), tolerance=0.01, angularTolerance=0.1)
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
