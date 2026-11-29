"""Stdio MCP tools call the same core as ai-print. No background printer connection."""

from __future__ import annotations

import argparse
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from . import jobs
from .printer.connection import CONFIG_PATH
from .printer.control import PrinterController
from .qa import findings
from .validation.printability import compact_printability


def build_server(*, enable_control=False, config_path=CONFIG_PATH):
    server = FastMCP("AI Print Workbench")
    controller = PrinterController(config_path)

    @server.tool()
    def prepare_model(
        model_path: str,
        out_dir: str,
        params: dict | None = None,
        geometry_only: bool = False,
        filament_profile: str | None = None,
        machine_profile: str | None = None,
        process_profile: str | None = None,
        process_overrides: dict | None = None,
    ) -> dict:
        """Prepare trusted CadQuery Python or an oriented STL through the same checks and Orca.

        params are mm model parameters. Does not upload or start printing. Inspect returned
        previews and actual G-code before recording review. Never run downloaded unreviewed code.
        """
        job = jobs.prepare_job(
            model_path,
            out_dir,
            params=params,
            slice=not geometry_only,
            filament_profile=filament_profile or jobs.DEFAULT_FILAMENT,
            machine_profile=machine_profile,
            process_profile=process_profile,
            process_overrides=process_overrides,
        )
        return {
            "job_path": job["job_path"],
            "state": job["state"],
            "geometry": job["geometry"],
            "orientation": job["mesh"]["orientation"],
            "findings": findings(job),
            "printability": compact_printability(job["printability"]),
            "artifacts": job["artifacts"],
            "inspection": job.get("slice", {}).get("inspection"),
            "elapsed_seconds": job["elapsed_seconds"],
        }

    @server.tool()
    def check_job(job_path: str) -> dict:
        """Verify source/profile/artifact hashes for reuse, without rebuilding or printer access."""
        return jobs.check_job(job_path)

    @server.tool()
    def import_gcode(gcode_path: str, out_dir: str) -> dict:
        """Import existing CC1 Orca G-code into the same review and printer gates."""
        job = jobs.import_gcode_job(gcode_path, out_dir)
        return {
            "job_path": job["job_path"],
            "state": job["state"],
            "findings": findings(job),
            "inspection": job["slice"]["inspection"],
            "artifacts": job["artifacts"],
        }

    @server.tool()
    def repeat_job(job_path: str, out_dir: str) -> dict:
        """Create a separately requested reprint using checked artifacts; never recover an uncertain start."""
        return jobs.repeat_job(job_path, out_dir)

    @server.tool()
    def record_review(job_path: str, note: str, resolutions: dict | None = None) -> dict:
        """Record actual CAD and toolpath inspection. This is not a user confirmation request."""
        job = jobs.review_job(job_path, note, resolutions)
        return {"job_path": job["job_path"], "review": job["review"]}

    @server.tool()
    async def printer_status() -> dict:
        """Read live status after checking observed identity against local configuration."""
        return await controller.status()

    @server.tool()
    async def printer_snapshot() -> dict:
        """Capture a fresh camera frame; returns its local path. Inspect the image yourself."""
        return await controller.snapshot()

    @server.tool()
    async def printer_files() -> dict:
        """Read full local file listing, including filenames, byte sizes and layer counts."""
        return await controller.list_files()

    @server.tool()
    async def printer_history() -> dict:
        """Read printer history. Match filename and this run's begin time before claiming completion."""
        return await controller.history()

    if enable_control:

        @server.tool()
        async def upload_job(job_path: str) -> dict:
            """Upload a reviewed job when upload is within the user request. Does not start print."""
            return await jobs.upload_job(job_path, controller)

        @server.tool()
        async def start_job(job_path: str, approved: bool, bed_clear: bool) -> dict:
            """Start an uploaded job once. approved reflects existing explicit print authorization;
            bed_clear reflects current camera inspection or current user confirmation. Do not ask
            again when already authorized. Never repeat start after an uncertain result.
            """
            return await jobs.start_job(
                job_path, controller, approved=approved, bed_clear=bed_clear
            )

        @server.tool()
        async def job_action(action: str, approved: bool) -> dict:
            """Perform requested pause/resume/stop. Reuse existing authorization, not another gate."""
            if action not in ("pause", "resume", "stop"):
                raise ValueError("action must be pause, resume or stop")
            return await getattr(controller, action)(approved=approved)

        @server.tool()
        async def printer_light(on: bool) -> dict:
            """Set camera light for the requested inspection. No heater or axis control."""
            return await controller.light(on)

        @server.tool()
        async def printer_speed(percent: int) -> dict:
            """Set a requested stock CC1 speed: exactly 50, 100, 130 or 160 percent."""
            return await controller.speed(percent)

    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--enable-control", action="store_true")
    parser.add_argument("--config", type=Path, default=CONFIG_PATH)
    args = parser.parse_args()
    build_server(enable_control=args.enable_control, config_path=args.config).run(transport="stdio")


if __name__ == "__main__":
    main()
