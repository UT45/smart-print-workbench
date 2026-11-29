"""Measure the actual first labelled Orca layer, excluding startup and purge."""

from __future__ import annotations

import math
from collections import defaultdict
from pathlib import Path

from shapely import LineString, unary_union

from .toolpath import category, deposited_paths


def _components(geometry) -> int:
    if geometry.is_empty:
        return 0
    if geometry.geom_type == "Polygon":
        return 1
    if geometry.geom_type == "MultiPolygon":
        return len(geometry.geoms)
    return sum(1 for part in geometry.geoms if part.geom_type == "Polygon")


def inspect_first_layer(
    path: str | Path, *, line_width_mm: float, support_width_mm: float | None = None
) -> dict:
    """Union buffered deposited centerlines by Orca role on its first labelled layer."""
    if not math.isfinite(line_width_mm) or line_width_mm <= 0:
        raise ValueError("First-layer line width must be positive")
    support_width_mm = line_width_mm if support_width_mm is None else support_width_mm
    if not math.isfinite(support_width_mm) or support_width_mm <= 0:
        raise ValueError("Support line width must be positive")
    widths = {
        "model": line_width_mm,
        "support": support_width_mm,
        "brim": line_width_mm,
        "skirt": line_width_mm,
        "other": line_width_mm,
    }
    footprints: dict[str, list] = defaultdict(list)
    segments = defaultdict(int)
    problems: set[str] = set()
    meta: dict = {}
    first_z = None

    for layer, z, role, points in deposited_paths(path, problems, meta, max_layer=1):
        if layer != 1:
            continue
        kind = category(role)
        footprints[kind].append(LineString(points).buffer(widths[kind] / 2, quad_segs=4))
        segments[kind] += 1
        if first_z is None:
            first_z = z

    if not any(segments.values()):
        problems.add("no classified first-layer deposition")
    union = {kind: unary_union(paths) for kind, paths in footprints.items()}
    model = union.get("model")
    return {
        "complete": not problems,
        "problems": sorted(problems),
        "method": "buffered deposited centerlines at preset widths; union by Orca role",
        "widths_mm": widths,
        "first_deposition_z_mm": first_z,
        "areas_mm2": {kind: round(float(geometry.area), 3) for kind, geometry in union.items()},
        "segments": dict(segments),
        "model_components": _components(model) if model is not None else 0,
        "model_bounds_mm": list(model.bounds) if model is not None and not model.is_empty else None,
    }
