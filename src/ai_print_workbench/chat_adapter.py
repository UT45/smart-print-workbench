"""Compact read-only context for ChatGPT -> Remote Desktop Commander workflows."""

from __future__ import annotations

import importlib.metadata
import json
import plistlib
from pathlib import Path

from .jobs import DEFAULT_FILAMENT
from .paths import project_root
from .printer.connection import CONFIG_PATH, load_config
from .printer.control import PrinterController
from .slicing.orca import DEFAULT_MACHINE, DEFAULT_ORCA, DEFAULT_PROCESS
from .validation.printability import analyzer_python

ROOT = project_root()
_EXPECTED_ERRORS = (ValueError, TypeError, RuntimeError, OSError)


def _package_version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def _orca_version() -> str | None:
    info = DEFAULT_ORCA.parents[1] / "Info.plist"
    try:
        with info.open("rb") as stream:
            return plistlib.load(stream).get("CFBundleShortVersionString")
    except (OSError, ValueError, plistlib.InvalidFileException):
        return None
def _profile_names(folder: str) -> list[str]:
    root = ROOT / "profiles" / folder
    return sorted(path.stem for path in root.glob("*.json")) if root.is_dir() else []


def _recent_jobs(limit: int = 8) -> list[dict]:
    root = ROOT / "build" / "jobs"
    if not root.is_dir():
        return []
    paths = sorted(root.rglob("job.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    result = []
    for path in paths[:limit]:
        try:
            job = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            continue
        result.append(
            {
                "job_path": str(path),
                "state": job.get("state"),
                "model": job.get("model_path"),
            }
        )
    return result


def capabilities() -> dict:
    return {
        "model": True,
        "oriented_stl": True,
        "slice": True,
        "printability_analysis": True,
        "check": True,
        "review": True,
        "repeat": True,
        "printer": {
            "status": True,
            "camera": True,
            "files": True,
            "history": True,
            "upload": True,
            "start": True,
            "pause_resume_stop": True,
            "light": True,
            "speed_presets_pct": [50, 100, 130, 160],
            "persistent_control_enabled": False,
            "physical_actions_require_current_user_authorization": True,
        },
        "chat_entrypoints": ["context", "capabilities", "doctor"],
    }


def _printer_summary(payload: dict) -> dict:
    attrs = payload.get("attributes") or {}
    status = payload.get("status") or {}
    info = status.get("PrintInfo") or {}
    return {
        "reachable": True,
        "identity_verified": payload.get("identity_verified") is True,
        "name": attrs.get("MachineName") or attrs.get("Name"),
        "firmware": attrs.get("FirmwareVersion"),
        "network": attrs.get("NetworkStatus"),
        "temperatures_c": {
            "nozzle": status.get("TempOfNozzle"),
            "bed": status.get("TempOfHotbed"),
            "chamber": status.get("TempOfBox"),
            "target_nozzle": status.get("TempTargetNozzle"),
            "target_bed": status.get("TempTargetHotbed"),
        },
        "print": {
            "status": info.get("Status"),
            "filename": info.get("Filename"),
            "progress_pct": info.get("Progress"),
            "layer": info.get("CurrentLayer"),
            "total_layers": info.get("TotalLayer"),
            "speed_pct": info.get("PrintSpeedPct"),
        },
    }


async def context(config_path: Path = CONFIG_PATH) -> dict:
    result = {
        "workbench": {
            "root": str(ROOT),
            "chat_workflow": str(ROOT / "CHAT_WORKFLOW.md"),
            "skills": [
                str(ROOT / "SKILL.md"),
                str(ROOT / "MODELING_SKILL.md"),
                str(ROOT / "PRINTER_SKILL.md"),
            ],
        },
        "software": {
            "orca_slicer": _orca_version(),
            "cadquery": _package_version("cadquery"),
            "trimesh": _package_version("trimesh"),
            "pycentauri": _package_version("pycentauri"),
            "printability_analyzer_ready": analyzer_python().is_file(),
        },
        "defaults": {
            "machine": str(DEFAULT_MACHINE),
            "process": str(DEFAULT_PROCESS),
            "filament": str(DEFAULT_FILAMENT),
        },
        "profiles": {
            "materials": _profile_names("materials"),
            "processes": _profile_names("process"),
        },
        "recent_jobs": _recent_jobs(),
        "capabilities": capabilities(),
    }
    try:
        host, _ = load_config(Path(config_path))
        result["printer_target"] = {"host": host, "persistent_control_enabled": False}
        live = await PrinterController(config_path).status()
        result["printer"] = _printer_summary(live)
    except _EXPECTED_ERRORS as error:
        result["printer"] = {
            "reachable": False,
            "error": type(error).__name__,
            "message": str(error),
        }
    return result


def _check(name: str, ok: bool, detail: str) -> dict:
    return {"name": name, "ok": bool(ok), "detail": detail}


async def doctor(config_path: Path = CONFIG_PATH) -> dict:
    checks = []
    checks.append(_check("project_root", (ROOT / "pyproject.toml").is_file(), str(ROOT)))
    checks.append(_check("chat_workflow", (ROOT / "CHAT_WORKFLOW.md").is_file(), "CHAT_WORKFLOW.md"))
    packages = ("cadquery", "trimesh", "pycentauri", "mcp")
    versions = {name: _package_version(name) for name in packages}
    checks.append(
        _check(
            "python_stack",
            all(versions.values()),
            ", ".join(f"{name}={version or 'missing'}" for name, version in versions.items()),
        )
    )
    checks.append(
        _check(
            "orca",
            DEFAULT_ORCA.is_file() and DEFAULT_MACHINE.is_file() and DEFAULT_PROCESS.is_file(),
            f"version={_orca_version() or 'unknown'}",
        )
    )
    checks.append(
        _check(
            "printability_analyzer",
            analyzer_python().is_file(),
            "pinned isolated OpenSCAD MCP library; run tools/bootstrap_printability.sh if missing",
        )
    )
    try:
        host, _ = load_config(Path(config_path))
        checks.append(_check("printer_config", True, f"host={host}; control_enabled=false"))
    except _EXPECTED_ERRORS as error:
        checks.append(_check("printer_config", False, f"{type(error).__name__}: {error}"))
    try:
        live = await PrinterController(config_path).status()
        summary = _printer_summary(live)
        detail = f"{summary.get('name')}; identity_verified={summary['identity_verified']}"
        checks.append(_check("printer_lan", True, detail))
    except _EXPECTED_ERRORS as error:
        checks.append(_check("printer_lan", False, f"{type(error).__name__}: {error}"))
    return {
        "ok": all(item["ok"] for item in checks),
        "read_only": True,
        "checks": checks,
    }
