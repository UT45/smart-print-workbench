"""Streaming Orca deposition parser shared by first-layer and transition audits."""

from __future__ import annotations

import math
import re
from collections.abc import Iterator
from pathlib import Path

_NUMBER = r"[-+]?(?:\d*\.\d+|\d+\.?\d*)"
_PARAM = re.compile(r"([A-Z])(" + _NUMBER + r")")
MODEL_ROLES = {
    "Inner wall", "Outer wall", "Overhang wall", "Bridge", "Internal Bridge",
    "Internal bridge", "Sparse infill", "Internal solid infill", "Top surface",
    "Bottom surface", "Gap infill", "Ironing",
}


def category(role: str) -> str:
    if role in MODEL_ROLES:
        return "model"
    if role.startswith(("Support", "Raft")):
        return "support"
    if role == "Brim":
        return "brim"
    if role == "Skirt":
        return "skirt"
    return "other"


def arc_points(
    start: tuple[float, float],
    end: tuple[float, float],
    i: float,
    j: float,
    *,
    clockwise: bool,
    max_chord_mm: float = 0.25,
) -> list[tuple[float, float]]:
    center = (start[0] + i, start[1] + j)
    radius = math.hypot(i, j)
    if radius <= 1e-9:
        raise ValueError("zero-radius arc")
    start_angle = math.atan2(start[1] - center[1], start[0] - center[0])
    end_angle = math.atan2(end[1] - center[1], end[0] - center[0])
    sweep = (end_angle - start_angle) % (2 * math.pi)
    if clockwise:
        sweep = sweep - 2 * math.pi if sweep else -2 * math.pi
    elif not sweep:
        sweep = 2 * math.pi
    steps = max(2, math.ceil(abs(sweep) * radius / max_chord_mm))
    if steps > 10_000:
        raise ValueError("arc requires too many samples")
    points = [start]
    for step in range(1, steps):
        angle = start_angle + sweep * step / steps
        points.append((center[0] + radius * math.cos(angle), center[1] + radius * math.sin(angle)))
    points.append(end)
    return points


def deposited_paths(
    path: str | Path,
    problems: set[str],
    meta: dict,
    *,
    max_layer: int | None = None,
) -> Iterator[tuple[int, float, str, list[tuple[float, float]]]]:
    """Yield positive-E XY paths after Orca layer markers, retaining modal state."""
    x = y = z = e = 0.0
    known_x = known_y = False
    xyz_relative = e_relative = False
    arc_center_relative = True
    scale = 1.0
    role = "Custom"
    layer = 0
    marker_z = None

    with Path(path).open(encoding="utf-8", errors="replace") as stream:
        for raw in stream:
            line = raw.strip()
            if line == ";LAYER_CHANGE":
                layer += 1
                meta["layer_markers"] = layer
                marker_z = None
                if max_layer is not None and layer > max_layer:
                    break
                continue
            if line.startswith(";Z:") and layer:
                try:
                    marker_z = float(line[3:])
                except ValueError:
                    problems.add(f"invalid Z marker on layer {layer}")
                continue
            if line.startswith(";TYPE:"):
                role = line.partition(":")[2].strip()
                continue
            code = line.split(";", 1)[0].strip().upper()
            if not code:
                continue
            command = code.split()[0]
            args = {key: float(value) for key, value in _PARAM.findall(code)}
            if command == "G90":
                xyz_relative = False
                continue
            if command == "G91":
                xyz_relative = True
                continue
            if command == "M82":
                e_relative = False
                continue
            if command == "M83":
                e_relative = True
                continue
            if command == "G90.1":
                arc_center_relative = False
                continue
            if command == "G91.1":
                arc_center_relative = True
                continue
            if command == "G20":
                scale = 25.4
                continue
            if command == "G21":
                scale = 1.0
                continue
            if command == "G92":
                for axis in ("X", "Y", "Z", "E"):
                    if axis in args:
                        value = args[axis] * scale
                        if axis == "X":
                            x = value
                            known_x = True
                        elif axis == "Y":
                            y = value
                            known_y = True
                        elif axis == "Z":
                            z = value
                        else:
                            e = value
                continue
            if command not in {"G0", "G1", "G2", "G3"}:
                if layer and "E" in args and command.startswith("G"):
                    problems.add(f"unsupported deposited command: {command}")
                continue
            old_x, old_y = x, y
            if "X" in args:
                x = x + args["X"] * scale if xyz_relative else args["X"] * scale
            if "Y" in args:
                y = y + args["Y"] * scale if xyz_relative else args["Y"] * scale
            if "Z" in args:
                z = z + args["Z"] * scale if xyz_relative else args["Z"] * scale
            extrusion = 0.0
            if "E" in args:
                new_e = e + args["E"] * scale if e_relative else args["E"] * scale
                extrusion = new_e - e
                e = new_e
            has_xy_path = (x != old_x or y != old_y) or command in {"G2", "G3"}
            if layer and extrusion > 1e-6 and has_xy_path:
                if not (known_x and known_y):
                    problems.add(f"extrusion before known XY position on layer {layer}")
                else:
                    try:
                        if command in {"G2", "G3"}:
                            if "I" not in args or "J" not in args:
                                raise ValueError("arc without I/J center")
                            i = args["I"] * scale
                            j = args["J"] * scale
                            if not arc_center_relative:
                                i -= old_x
                                j -= old_y
                            points = arc_points(
                                (old_x, old_y), (x, y), i, j,
                                clockwise=command == "G2",
                            )
                        else:
                            points = [(old_x, old_y), (x, y)]
                        if category(role) == "other":
                            problems.add(f"unclassified deposition role on layer {layer}: {role}")
                        yield layer, marker_z if marker_z is not None else z, role, points
                    except ValueError as error:
                        problems.add(f"layer {layer}: {error}")
            if "X" in args:
                known_x = True
            if "Y" in args:
                known_y = True
    if layer == 0:
        problems.add("Orca layer markers are missing")
