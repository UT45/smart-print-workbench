"""Local Orca slicing; no printer access."""

from .orca import inspect_gcode, resolve_preset, slice_model

__all__ = ["inspect_gcode", "resolve_preset", "slice_model"]
