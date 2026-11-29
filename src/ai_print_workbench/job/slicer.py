from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

ORCA = Path("/Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer")


def slice_project(project: Path, output_dir: Path, *, orca: Path = ORCA) -> Path:
    if project.suffix.lower() != ".3mf":
        raise ValueError("project slicing currently expects a validated .3mf project")
    output_dir.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="orca-3mf-", dir=output_dir))
    cmd = [str(orca), "--slice", "0", "--outputdir", str(run), str(project)]
    proc = subprocess.run(cmd, text=True, capture_output=True, timeout=600, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"OrcaSlicer failed ({proc.returncode}):\n{proc.stdout}\n{proc.stderr}")
    candidates = list(run.glob("*.gcode"))
    if len(candidates) != 1 or candidates[0].stat().st_size == 0:
        raise RuntimeError(
            f"Expected one new nonempty G-code from OrcaSlicer, got {len(candidates)}"
        )
    return candidates[0]
