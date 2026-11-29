#!/bin/sh
set -eu

project_dir=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
tool_project="$project_dir/tools/printability"
tool_python="$tool_project/.venv/bin/python"

uv sync --project "$tool_project" --locked --no-install-project
"$tool_python" -c 'from openscad_mcp.mesh import load_stl; from openscad_mcp.printability import analyze; print("OpenSCAD printability analyzer ready")'
