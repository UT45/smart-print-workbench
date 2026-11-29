# Smart Print Workbench

**AI-assisted parametric CAD, deterministic fabrication validation, and controlled printer integration.**

Smart Print Workbench connects an AI engineering assistant to a reproducible 3D-print workflow. It separates design and preparation from physical execution, so an agent can generate and inspect parts while deterministic checks and explicit authorization govern device operations.

## What it demonstrates

- **AI integration:** a project-local MCP server and CLI expose the same job workflow to AI clients and human operators.
- **Parametric engineering:** CadQuery models are editable sources for functional fixtures, brackets, adapters, and shop tooling.
- **Deterministic quality gates:** solid and mesh validation, printability screening, first-layer analysis, and conservative layer-transition checks.
- **Traceable execution:** job records bind source files, profiles, G-code, findings, and review evidence to artifact hashes.
- **Controlled hardware integration:** verified printer identity, read-only defaults, bounded operations, explicit authorization for physical printing, and protection against duplicate start attempts.

## Architecture

```mermaid
flowchart LR
    A[AI client or operator] --> B[CLI / MCP]
    B --> C[Parametric CAD or imported STL]
    C --> D[Geometry and printability checks]
    D --> E[OrcaSlicer or imported G-code]
    E --> F[Toolpath checks]
    F --> G[Hash-bound review]
    G --> H[Authorized printer operations]
```

Imported G-code enters the same review and printer gates, but cannot supply the original CAD/mesh evidence. See [architecture](../docs/ARCHITECTURE.md) and [workflow](../docs/WORKFLOW.md) for the exact boundaries.

## Technology

Python 3.12 · CadQuery / OCCT · trimesh · Shapely · OrcaSlicer · OpenSCAD printability analyzer · MCP · pycentauri / Elegoo SDCP · pytest

## Getting started

The development workflow below is documented for macOS. Install Python dependencies without configuring or connecting a printer:

```bash
brew install uv
uv python install 3.12
uv sync --locked --extra dev --no-editable --inexact
```

For local slicing and the additional mesh analyzer:

```bash
brew install --cask orcaslicer
sh tools/bootstrap_printability.sh
```

For preparation, use `ai-print prepare` with a trusted CadQuery model or an oriented STL. Use `ai-print import-gcode` for an existing supported Orca G-code file. See `ai-print --help` and the [workflow guide](../docs/WORKFLOW.md) for arguments and review steps. A geometry-only audit is not authorization to print.

## Testing without hardware

```bash
PYTHONPATH=src uv run --locked --no-sync pytest -q tests/printer_safety tests/slicing/test_first_layer.py tests/slicing/test_layer_audit.py tests/geometry/test_model_contract.py
```

These selected tests exercise policy, mocked controller behavior, configuration parsing, model contracts, and toolpath analysis. They do not require a live printer. The complete suite includes integration checks that can require a configured local slicer and analyzer; follow the workflow guide before running it.

## Optional printer setup

The supported device integration targets the Elegoo Centauri Carbon over LAN. Only configure a device you own or are authorized to operate.

```bash
cp profiles/printer/local.example.toml profiles/printer/local.toml
```

Replace the documentation-only address and placeholder board ID with the actual device identity in the ignored local file. Keep `control_enabled = false` as the default. Do not commit real device details.

## Safety and limitations

Preparation, review, and testing do not authorize physical printing. Starting or resuming physical motion requires the applicable explicit authorization and readiness checks. Raw G-code passthrough, firmware flashing, and unrestricted low-level motion are not permitted through the natural-language interface.

The geometry and toolpath checks are conservative screens, not a guarantee of print quality, adhesion, mechanical strength, or operator safety. The CLI/MCP authorization flags are not cryptographic credentials. See [Safety Policy](../docs/SAFETY.md).

## Repository map

| Path | Purpose |
| --- | --- |
| `src/ai_print_workbench/` | CLI, MCP, validation, slicing, job and printer logic |
| `models/` | Parametric models and design examples |
| `profiles/` | Printer, material and process presets |
| `tests/` | Geometry, job, slicing, workflow and printer-safety regression checks |
| `docs/` | Architecture, safety, workflow and tolerances |
| `tools/` | Optional isolated printability analyzer |

For engineering agents, read [SKILL.md](../SKILL.md), [MODELING_SKILL.md](../MODELING_SKILL.md), and [PRINTER_SKILL.md](../PRINTER_SKILL.md) before changing the corresponding workflow.

## Demonstration scope

This curated edition includes general-purpose parametric fixtures, the CLI/MCP workflow, validation logic, and regression tests. Project-specific payment-rig designs and experimental figurines are not included.

## Project status

Independent engineering project, version 0.1.0. The CLI/MCP implementation, validation pipeline and regression tests are present in the repository. Hardware compatibility and physical print outcomes depend on the configured device, slicer, material and operator review.

License and public distribution are pending owner review. No redistribution permission is implied.
