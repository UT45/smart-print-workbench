"""JSON CLI for trusted local models and one configured CC1 printer."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from . import chat_adapter, jobs
from .printer.connection import CONFIG_PATH
from .printer.control import PrinterController
from .qa import findings
from .validation.printability import compact_printability


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("prepare")
    prepare.add_argument("model", type=Path, help="Trusted CadQuery .py or oriented .stl")
    prepare.add_argument("--out-dir", type=Path, default=jobs.ROOT / "build/jobs")
    prepare.add_argument("--params", type=json.loads, default={})
    prepare.add_argument("--geometry-only", action="store_true")
    prepare.add_argument("--filament", type=Path, default=jobs.DEFAULT_FILAMENT)
    prepare.add_argument("--machine", type=Path)
    prepare.add_argument("--process", type=Path)
    prepare.add_argument("--process-overrides", type=json.loads)
    imported = sub.add_parser("import-gcode", help="Import existing CC1 Orca G-code for review")
    imported.add_argument("gcode", type=Path)
    imported.add_argument("--out-dir", type=Path, default=jobs.ROOT / "build/jobs")
    check = sub.add_parser("check")
    check.add_argument("job", type=Path)
    repeat = sub.add_parser("repeat")
    repeat.add_argument("job", type=Path)
    repeat.add_argument("--out-dir", type=Path, default=jobs.ROOT / "build/jobs")
    review = sub.add_parser("review")
    review.add_argument("job", type=Path)
    review.add_argument("--note", required=True)
    review.add_argument("--resolutions", type=json.loads, help="JSON object keyed by finding ID")
    context = sub.add_parser("context", help="Compact chat/RDC workbench context")
    context.add_argument("--config", type=Path, default=CONFIG_PATH)
    sub.add_parser("capabilities", help="List stable high-level workbench capabilities")
    doctor = sub.add_parser("doctor", help="Read-only end-to-end readiness checks")
    doctor.add_argument("--config", type=Path, default=CONFIG_PATH)
    printer = sub.add_parser("printer")
    printer.add_argument(
        "action",
        choices=(
            "status",
            "snapshot",
            "files",
            "history",
            "upload",
            "start",
            "pause",
            "resume",
            "stop",
            "light",
            "speed",
        ),
    )
    printer.add_argument("--config", type=Path, default=CONFIG_PATH)
    printer.add_argument("--job", type=Path)
    printer.add_argument("--approved", action="store_true", help="Existing user authorization")
    printer.add_argument("--bed-clear", action="store_true", help="Current bed clearance evidence")
    printer.add_argument("--percent", type=int)
    printer.add_argument("--on", choices=("true", "false"))
    args = parser.parse_args(argv)
    try:
        if args.command == "prepare":
            result = jobs.prepare_job(
                args.model,
                args.out_dir,
                params=args.params,
                slice=not args.geometry_only,
                filament_profile=args.filament,
                machine_profile=args.machine,
                process_profile=args.process,
                process_overrides=args.process_overrides,
            )
            # Full profiles live in the manifest; don't flood the AI context.
            result = {
                "job_path": result["job_path"],
                "state": result["state"],
                "geometry": result["geometry"],
                "orientation": result["mesh"]["orientation"],
                "findings": findings(result),
                "printability": compact_printability(result["printability"]),
                "artifacts": result["artifacts"],
                "inspection": result.get("slice", {}).get("inspection"),
                "elapsed_seconds": result["elapsed_seconds"],
            }
        elif args.command == "import-gcode":
            job = jobs.import_gcode_job(args.gcode, args.out_dir)
            result = {
                "job_path": job["job_path"], "state": job["state"],
                "findings": findings(job),
                "inspection": job["slice"]["inspection"],
                "artifacts": job["artifacts"],
            }
        elif args.command == "check":
            result = jobs.check_job(args.job)
        elif args.command == "repeat":
            result = jobs.repeat_job(args.job, args.out_dir)
        elif args.command == "review":
            job = jobs.review_job(args.job, args.note, args.resolutions)
            result = {"job_path": job["job_path"], "review": job["review"]}
        elif args.command == "context":
            result = asyncio.run(chat_adapter.context(args.config))
        elif args.command == "capabilities":
            result = chat_adapter.capabilities()
        elif args.command == "doctor":
            result = asyncio.run(chat_adapter.doctor(args.config))
        else:
            controller = PrinterController(args.config)
            if args.action in ("upload", "start"):
                if not args.job:
                    parser.error("--job is required for upload/start")
                call = (
                    jobs.upload_job(args.job, controller)
                    if args.action == "upload"
                    else jobs.start_job(
                        args.job, controller, approved=args.approved, bed_clear=args.bed_clear
                    )
                )
            elif args.action in ("pause", "resume", "stop"):
                call = getattr(controller, args.action)(approved=args.approved)
            elif args.action == "speed":
                call = controller.speed(args.percent)
            elif args.action == "light":
                if args.on is None:
                    parser.error("--on true|false is required")
                call = controller.light(args.on == "true")
            else:
                call = getattr(
                    controller, "list_files" if args.action == "files" else args.action
                )()
            result = asyncio.run(call)
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0 if result.get("valid", True) else 1
    except (ValueError, TypeError, RuntimeError, OSError) as error:
        print(json.dumps({"error": type(error).__name__, "message": str(error)}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
