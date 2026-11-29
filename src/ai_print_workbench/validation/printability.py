"""Run the pinned mesh measurement engine behind the single ai-print workflow."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from ai_print_workbench.paths import project_root


def analyzer_python() -> Path:
    return project_root() / "tools/printability/.venv/bin/python"


def analyze_printability(stl: Path, *, timeout: float = 30.0) -> dict:
    """Return measured facts, never a printability verdict.

    A missing or broken analyzer is explicit: silently dropping this stage would
    make two machines run different preflight checks for the same command.
    """
    python = analyzer_python()
    if not python.is_file():
        raise RuntimeError(
            "OpenSCAD printability analyzer is missing; run tools/bootstrap_printability.sh"
        )
    probe = project_root() / "tools/printability_probe.py"
    start = time.monotonic()
    try:
        result = subprocess.run(
            [str(python), str(probe), str(stl)],
            text=True,
            capture_output=True,
            check=False,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(f"OpenSCAD printability analysis timed out after {timeout:g}s") from error
    if result.returncode:
        raise RuntimeError(f"OpenSCAD printability analysis failed: {result.stderr.strip()}")
    try:
        report = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise RuntimeError("OpenSCAD printability analyzer returned invalid JSON") from error
    if report.get("engine") != "openscad-mcp" or not isinstance(report.get("facts"), dict):
        raise RuntimeError("OpenSCAD printability analyzer returned an unexpected report")
    report["elapsed_seconds"] = round(time.monotonic() - start, 3)
    return report


def compact_printability(report: dict) -> dict:
    overhang = report["facts"]["overhang"]
    return {
        "engine": report["engine"],
        "version": report["version"],
        "overhang_area_mm2": overhang["area_mm2"],
        "overhang_patch_count": overhang["patch_count"],
        "largest_overhang_patch": overhang["patches"][0] if overhang["patches"] else None,
        "elapsed_seconds": report["elapsed_seconds"],
    }
