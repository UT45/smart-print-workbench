from __future__ import annotations

import math

import cadquery as cq


def hex_prism(flat_to_flat: float, height: float) -> cq.Workplane:
    """Regular hex prism sized by distance across flats."""
    if flat_to_flat <= 0 or height <= 0:
        raise ValueError("flat_to_flat and height must be positive")
    circumradius = flat_to_flat / math.sqrt(3.0)
    return cq.Workplane("XY").polygon(6, 2.0 * circumradius).extrude(height)


def rounded_plate(length: float, width: float, height: float, radius: float = 4.0) -> cq.Workplane:
    """Rectangular plate with vertical edge fillets."""
    if min(length, width, height) <= 0:
        raise ValueError("plate dimensions must be positive")
    if radius <= 0 or radius >= min(length, width) / 2:
        raise ValueError("invalid corner radius")
    plate = cq.Workplane("XY").box(length, width, height, centered=(True, True, False))
    return plate.edges("|Z").fillet(radius)


def through_hole(part: cq.Workplane, x: float, y: float, diameter: float) -> cq.Workplane:
    """Cut one vertical through-hole at an XY coordinate."""
    if diameter <= 0:
        raise ValueError("diameter must be positive")
    return part.faces(">Z").workplane().center(x, y).hole(diameter)
