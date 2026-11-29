"""Small JSON boundary around the pinned OpenSCAD MCP printability library.

The workbench calls this in a separate Python environment because its FastMCP
dependency is incompatible with the MCP 1.x version required by pycentauri.
"""

from __future__ import annotations

import json
import sys
from importlib.metadata import version
from pathlib import Path

from openscad_mcp.mesh import load_stl
from openscad_mcp.printability import analyze


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: printability_probe.py <oriented.stl>")
    source = Path(sys.argv[1]).resolve(strict=True)
    measured = analyze(load_stl(source), thickness=False)
    facts = measured.to_dict(detailed=False)
    candidate = next(
        (
            patch
            for patch in measured.overhang["patches"]
            if patch["area_mm2"] >= 100
            and (patch.get("max_distance_to_support_mm") or 0) >= 10
        ),
        None,
    )
    facts["screen_patch"] = (
        {
            key: candidate[key]
            for key in ("area_mm2", "z_min", "max_unsupported_reach_mm", "max_distance_to_support_mm")
        }
        if candidate is not None else None
    )
    print(json.dumps({"engine": "openscad-mcp", "version": version("openscad-mcp"), "facts": facts}))


if __name__ == "__main__":
    main()
