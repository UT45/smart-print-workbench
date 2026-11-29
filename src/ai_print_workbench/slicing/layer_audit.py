"""Screen Orca layer transitions for detached islands and targeted support.

This compares deposited XY footprints, not solid cross-sections. A bridge can be
anchored while much of its line is unsupported, and a support Z gap is intentional.
The report is evidence for review, not a printability certificate.
"""

from __future__ import annotations

import math
import time
from pathlib import Path

from shapely import GeometryCollection, LineString, STRtree, unary_union

from .toolpath import category, deposited_paths

_BUFFER_CORE = math.cos(math.pi / 8)  # Minimum radius of a quad_segs=4 buffer.
_CONTACT_CORE = math.cos(math.pi / 32)  # Default quad_segs=16 contact buffer.


def _polygons(geometry):
    if geometry.is_empty:
        return []
    if geometry.geom_type == "Polygon":
        return [geometry]
    if geometry.geom_type == "MultiPolygon":
        return list(geometry.geoms)
    return [part for part in geometry.geoms if part.geom_type == "Polygon"]


def _union(geometries):
    return unary_union(geometries) if geometries else GeometryCollection()


def _footprint(paths, width):
    return _union([line.buffer(width / 2, quad_segs=4) for line in paths])


def _candidate_islands(model, prior, support, model_width, support_width, tolerance):
    """Conservatively screen connected paths; exact polygons verify every candidate.

    Each buffered centerline contains a disk of radius width/2 * _BUFFER_CORE.
    Only distances inside those guaranteed disks establish a connection, so a
    missed edge can add a candidate but cannot hide a detached component.
    """
    count = len(model)
    if not count:
        return False
    parents = list(range(count))

    def root(index):
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    if count > 1:
        distance = model_width * _BUFFER_CORE * (1 - 1e-9)
        pairs = STRtree(model).query(model, predicate="dwithin", distance=distance)
        for left, right in zip(pairs[0], pairs[1]):
            if left < right:
                parents[root(left)] = root(right)
    components = {root(index) for index in range(count)}
    anchored = set()
    for earlier, width in ((prior, model_width), (support, support_width)):
        if components <= anchored:
            break
        if not earlier:
            continue
        distance = (
            (model_width + width) / 2 * _BUFFER_CORE + tolerance * _CONTACT_CORE
        ) * (1 - 1e-9)
        matches = STRtree(earlier).query(model, predicate="dwithin", distance=distance)
        anchored.update(root(index) for index in matches[0])
    return not components <= anchored


def inspect_layer_transitions(
    path: str | Path,
    *,
    line_width_mm: float,
    support_width_mm: float,
    layer_height_mm: float,
    support_gap_mm: float,
    critical_heights_mm: list[float] | None = None,
    time_budget_s: float = 30.0,
) -> dict:
    """Compare each model layer with earlier model/support deposition footprints."""
    if (
        any(
            not math.isfinite(value) or value <= 0
            for value in (line_width_mm, support_width_mm, layer_height_mm, time_budget_s)
        )
        or not math.isfinite(support_gap_mm)
        or support_gap_mm < 0
    ):
        raise ValueError("Layer audit needs finite positive widths, height and time budget")
    targets = sorted(set(critical_heights_mm or []))
    if any(not math.isfinite(z) or z < 0 for z in targets):
        raise ValueError("Critical heights must be finite and nonnegative")

    start = time.monotonic()
    problems: set[str] = set()
    meta: dict = {}
    current_layer = 0
    current_z = 0.0
    paths: dict[str, list] = {"model": [], "support": []}
    pending_kind = None
    pending_points: list[tuple[float, float]] = []
    previous_model_paths = []
    previous_layer = 0
    previous_model_z = 0.0
    recent_support = []
    islands = []
    island_count = 0
    analyzed_layers = 0
    critical = []
    remaining_targets = targets[:]
    tolerance = min(0.3, max(0.1, line_width_mm / 2))
    moves_seen = 0

    def flush_path():
        nonlocal pending_points, pending_kind
        if pending_kind in paths and len(pending_points) > 1:
            paths[pending_kind].append(LineString(pending_points))
        pending_kind = None
        pending_points = []

    def finish_layer():
        nonlocal previous_model_paths, previous_layer, previous_model_z
        nonlocal island_count, analyzed_layers
        if current_layer == 0:
            return
        flush_path()
        model_paths = paths["model"]
        support_paths = paths["support"]
        analyzed_layers += 1
        recent_support[:] = [
            (z, area)
            for z, area in recent_support
            if current_z - z <= support_gap_mm + layer_height_mm + 0.03
        ]
        if support_paths:
            recent_support.append((current_z, support_paths))
        earlier_support_paths = [
            point for z, area in recent_support if z < current_z - 1e-4 for point in area
        ]
        earlier_model_paths = (
            previous_model_paths
            if previous_layer and current_z - previous_model_z <= layer_height_mm * 2 + 0.03
            else []
        )
        needs_target = bool(
            remaining_targets
            and model_paths
            and current_z >= remaining_targets[0] + layer_height_mm / 2
        )
        candidate = bool(
            previous_layer
            and model_paths
            and _candidate_islands(
                model_paths,
                earlier_model_paths,
                earlier_support_paths,
                line_width_mm,
                support_width_mm,
                tolerance,
            )
        )
        if candidate or needs_target:
            model = _footprint(model_paths, line_width_mm)
            earlier_model = _footprint(earlier_model_paths, line_width_mm)
            earlier_support = _footprint(earlier_support_paths, support_width_mm)
            model_contact = (
                earlier_model.buffer(tolerance) if not earlier_model.is_empty else earlier_model
            )
            support_contact = (
                earlier_support.buffer(tolerance)
                if not earlier_support.is_empty
                else earlier_support
            )
            contact = _union(
                [area for area in (model_contact, support_contact) if not area.is_empty]
            )
            if previous_layer:
                for component in _polygons(model):
                    if component.area < 1.0 or component.intersects(contact):
                        continue
                    island_count += 1
                    if len(islands) < 20:
                        islands.append(
                            {
                                "layer": current_layer,
                                "z_mm": round(current_z, 3),
                                "area_mm2": round(float(component.area), 3),
                                "bounds_mm": [round(value, 3) for value in component.bounds],
                            }
                        )
            while remaining_targets and current_z >= remaining_targets[0] + layer_height_mm / 2:
                target = remaining_targets.pop(0)
                new_model = model.difference(model_contact)
                supported = new_model.intersection(support_contact)
                unsupported = new_model.difference(support_contact)
                critical.append(
                    {
                        "mesh_height_mm": target,
                        "layer": current_layer,
                        "z_mm": round(current_z, 3),
                        "new_model_lines_mm2": round(float(new_model.area), 3),
                        "support_overlap_mm2": round(float(supported.area), 3),
                        "uncovered_lines_mm2": round(float(unsupported.area), 3),
                        "uncovered_bounds_mm": (
                            [round(value, 3) for value in unsupported.bounds]
                            if not unsupported.is_empty
                            else None
                        ),
                    }
                )
        if model_paths:
            previous_model_paths = model_paths
            previous_layer = current_layer
            previous_model_z = current_z
        paths["model"] = []
        paths["support"] = []

    for layer, z, role, points in deposited_paths(path, problems, meta):
        moves_seen += 1
        if layer != current_layer:
            finish_layer()
            current_layer = layer
        current_z = z
        kind = category(role)
        if kind not in paths:
            flush_path()
            continue
        if (
            pending_kind == kind
            and pending_points
            and pending_points[-1] == points[0]
            and len(pending_points) < 256
        ):
            pending_points.extend(points[1:])
        else:
            flush_path()
            pending_kind = kind
            pending_points = list(points)
        if moves_seen % 512 == 0 and time.monotonic() - start > time_budget_s:
            problems.add(f"layer audit exceeded {time_budget_s:g}s time budget")
            break
    finish_layer()
    if remaining_targets and not problems:
        problems.add("critical mesh height has no matching deposited model layer")
    if not analyzed_layers:
        problems.add("no deposited layers were analyzed")
    return {
        "complete": not problems,
        "problems": sorted(problems),
        "method": "conservative vector connectivity screen with exact polygon verification",
        "layers_analyzed": analyzed_layers,
        "layer_markers": meta.get("layer_markers", 0),
        "detached_island_count": island_count,
        "detached_islands": islands,
        "critical_surfaces": critical,
        "support_gap_mm": support_gap_mm,
        "contact_tolerance_mm": tolerance,
        "elapsed_seconds": round(time.monotonic() - start, 3),
    }
