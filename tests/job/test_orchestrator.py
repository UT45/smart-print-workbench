import asyncio
from pathlib import Path

import pytest

from ai_print_workbench.job.orchestrator import resume_print, stage_print


def test_old_printer_entrypoints_cannot_start_or_stage(tmp_path: Path):
    with pytest.raises(RuntimeError, match="ai-print import-gcode"):
        asyncio.run(stage_print(tmp_path / "old.gcode"))
    with pytest.raises(RuntimeError, match="ai-print check/review/printer upload/start"):
        asyncio.run(resume_print(tmp_path / "state.json", approved=True, bed_clear=True))
