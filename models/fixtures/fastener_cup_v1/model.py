"""Shallow round desktop cup for screws, nuts, washers and other small hardware."""

from __future__ import annotations

import argparse
import math
from numbers import Real
from pathlib import Path

import cadquery as cq
from cadquery import exporters

DEFAULT_PARAMS = {
    "outer_diameter": 50.0,
    "height": 12.0,
    "wall": 2.0,
    "base": 2.4,
    "top_chamfer": 0.6,
    "bottom_chamfer": 0.8,
}


def _dimensions(params: dict | None) -> dict[str, float]:
    if params is None:
        params = {}
    if not isinstance(params, dict):
        raise TypeError("params must be a dictionary")
    unknown = set(params) - DEFAULT_PARAMS.keys()
    if unknown:
        raise ValueError(f"Unknown fastener cup parameters: {sorted(unknown, key=str)}")
    values = DEFAULT_PARAMS | params
    dims: dict[str, float] = {}
    for name, value in values.items():
        if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value):
            raise ValueError(f"{name} must be a finite number in millimeters")
        dims[name] = float(value)
    if dims["outer_diameter"] <= 0 or dims["height"] <= 0:
        raise ValueError("outer_diameter and height must be positive")
    if dims["wall"] < 1.2 or dims["base"] < 1.2:
        raise ValueError("wall and base must be at least 1.2 mm")
    if 2 * dims["wall"] >= dims["outer_diameter"]:
        raise ValueError("wall is too thick for outer_diameter")
    if dims["base"] >= dims["height"]:
        raise ValueError("base must be lower than total height")
    if min(dims["top_chamfer"], dims["bottom_chamfer"]) < 0:
        raise ValueError("chamfers cannot be negative")
    return dims


def build(params: dict | None = None) -> cq.Workplane:
    """Build one support-free cup standing open-side-up on Z=0."""
    d = _dimensions(params)
    radius = d["outer_diameter"] / 2
    inner_radius = radius - d["wall"]

    cup = cq.Workplane("XY").circle(radius).extrude(d["height"])
    cavity = (
        cq.Workplane("XY")
        .workplane(offset=d["base"])
        .circle(inner_radius)
        .extrude(d["height"] - d["base"] + 0.5)
    )
    cup = cup.cut(cavity)

    if d["bottom_chamfer"] > 0:
        cup = cup.faces("<Z").edges().chamfer(d["bottom_chamfer"])
    if d["top_chamfer"] > 0:
        cup = cup.faces(">Z").edges().chamfer(d["top_chamfer"])
    return cup


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    for name, default in DEFAULT_PARAMS.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=float, default=default)
    args = parser.parse_args(argv)
    part = build({name: getattr(args, name) for name in DEFAULT_PARAMS})
    shape = part.val()
    if not shape.isValid() or len(shape.Solids()) != 1 or shape.Volume() <= 0:
        raise ValueError("Fastener cup build did not produce one valid solid")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for extension in ("step", "stl"):
        path = args.out_dir / f"fastener_cup_v1.{extension}"
        exporters.export(part, str(path), tolerance=0.01, angularTolerance=0.1)
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
