"""Resolve project assets for editable and normal wheel installations."""

import os
from pathlib import Path


def project_root() -> Path:
    configured = os.environ.get("AI_PRINT_ROOT")
    if configured:
        return Path(configured).expanduser().resolve()
    for candidate in (Path.cwd(), *Path.cwd().parents, Path(__file__).resolve().parents[2]):
        if (candidate / "pyproject.toml").is_file() and (candidate / "profiles").is_dir():
            return candidate
    return Path.cwd()
