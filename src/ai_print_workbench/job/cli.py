"""Compatibility CLI for existing 3MF and G-code artifacts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ai_print_workbench import jobs
from ai_print_workbench.job.orchestrator import validate_artifacts
from ai_print_workbench.job.slicer import slice_project
from ai_print_workbench.qa import findings


def _path(value: str) -> Path:
    return Path(value).expanduser().resolve()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    validate = sub.add_parser("validate", help="inspect mesh/G-code artifacts without printer control")
    validate.add_argument("--stl", type=_path)
    validate.add_argument("--gcode", type=_path)

    prepare = sub.add_parser("prepare", help="slice a 3MF and import its G-code for common review")
    prepare.add_argument("--project", type=_path, required=True)
    prepare.add_argument("--output-dir", type=_path, required=True)

    imported = sub.add_parser("print", help="import existing G-code; does not print")
    imported.add_argument("--gcode", type=_path, required=True)
    imported.add_argument("--output-dir", type=_path, default=jobs.ROOT / "build/jobs")

    resume = sub.add_parser("resume", help="retired; use ai-print review/upload/start")
    resume.add_argument("state", type=_path)
    resume.add_argument("--approved", action="store_true")
    resume.add_argument("--bed-clear", action="store_true")

    args = parser.parse_args()
    if args.command == "validate":
        result = validate_artifacts(stl=args.stl, gcode=args.gcode)
    elif args.command == "resume":
        parser.error("legacy resume is retired; import G-code and use ai-print review/upload/start")
    else:
        gcode = (
            slice_project(args.project, args.output_dir)
            if args.command == "prepare" else args.gcode
        )
        job = jobs.import_gcode_job(
            gcode, args.output_dir,
            project_path=args.project if args.command == "prepare" else None,
        )
        result = {
            "job_path": job["job_path"],
            "gcode_path": job["slice"]["gcode_path"],
            "findings": findings(job),
            "next": "ai-print check/review, then ai-print printer upload/start when authorized",
        }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
