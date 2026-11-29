"""Compatibility artifact checks for older 3MF and G-code jobs.

Printer operations use the shared jobs core. Old staged state files cannot
resume a separate upload/start sequence.
"""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from ai_print_workbench.job.artifacts import inspect_gcode, inspect_mesh


def validate_artifacts(*, stl: Path | None = None, gcode: Path | None = None) -> dict[str, object]:
    result: dict[str, object] = {}
    if stl is not None:
        mesh = inspect_mesh(stl)
        result["mesh"] = {**asdict(mesh), "passed": mesh.passed}
        if not mesh.passed:
            raise RuntimeError(f"mesh validation failed: {result['mesh']}")
    if gcode is not None:
        code = inspect_gcode(gcode)
        result["gcode"] = {**asdict(code), "passed": code.passed}
        if not code.passed:
            raise RuntimeError(f"G-code static validation failed: {result['gcode']}")
    if not result:
        raise ValueError("at least one artifact is required")
    return result


async def stage_print(*args, **kwargs):
    raise RuntimeError("Legacy print staging is retired; use ai-print import-gcode")


async def resume_print(*args, **kwargs):
    raise RuntimeError("Legacy START is retired; use ai-print check/review/printer upload/start")
