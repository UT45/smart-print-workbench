---
name: smart-print-workbench
description: Design and revise parametric FDM parts, prepare and inspect OrcaSlicer projects and G-code, and operate the configured Elegoo Centauri Carbon through the Smart Print Workbench repository.
---

# Smart Print Workbench

Deliver dimensionally useful, mechanically sensible prints with the simplest effective design and process. Optimize for fit, strength, finish, total print time and cleanup. Use proven settings; investigate a concrete uncertainty instead of adding blanket precautions.

## Route only the work needed

- **Local-tool routing:** when Remote Desktop Commander is available in the current chat, use it directly for this workbench's Mac filesystem, terminal, OrcaSlicer and printer workflow. Do **not** redirect the user to Work mode merely because the task touches local files, shell commands, Orca or printer control. Fall back to another mode only when Remote Desktop Commander is unavailable, actually fails, or a higher-priority platform rule requires it.
- For CAD, imported geometry, orientation, slicing or printability, read [MODELING_SKILL.md](MODELING_SKILL.md).
- For status, camera, upload, start or active printer control, read [PRINTER_SKILL.md](PRINTER_SKILL.md).
- A new model-to-print job uses modeling, then printer control. An unchanged, validated reprint reuses its artifact checks and refreshes printer readiness; it does not need a CAD rebuild or another orientation sweep.
- A status/camera request needs only the printer reference. A CAD-only request stops at the requested deliverable. These companion files are references to this entry point, not separately installed skills.
- Resolve repository paths relative to this file; run project commands from the repository root. Use the installed tools and their actual interfaces; do not invent missing CLI commands.

## Autonomy and decisions

- The user's current instructions and existing authorization take precedence over workflow preferences here. Choose routine dimensions that do not affect fit, orientation, local support, brim and slicer settings without asking. State consequential assumptions briefly.
- Ask only for missing information that changes the result materially: a mating dimension, required load/temperature, an ambiguous target, or authorization for an operation not already requested. Continue independent work while waiting.
- A clear instruction to print the identified job authorizes its preparation, upload and normal stock start sequence. Do not ask again just before starting. Preparing/slicing alone does not authorize a physical print; complete the printable artifact before asking to start.
- Local validation or an engineering review means the agent checks and resolves the issue. It is not automatically a request for user approval.
- Scale verification to the change. A simple spacer needs dimensions, an intact export and a sensible slice; a moving assembly also needs interference and fit checks. Reuse evidence only while the relevant geometry, settings, layout and equipment remain applicable.
- Block only the affected operation for a concrete unresolved problem, such as the wrong printer, conflicting fit dimensions, unintended unsupported extrusion, an occupied bed, or an unverified start outcome. Missing report formatting is not a manufacturing defect.

## Evidence and handoff

- User requirements and measurements govern the design. Keep editable CAD as the source when available; an imported mesh may be the source when no CAD exists. STEP/STL/3MF/G-code are derived artifacts when generated from that source.
- Rebuild affected artifacts after changes. Identify the exact printable revision and settings; never present stale or known-bad G-code as ready.
- Before describing a chosen print orientation as ready, require oriented-mesh evidence for bed contact and elevated downward-facing surfaces. A CAD-valid solid/bounding box alone is insufficient. Resolve each reported finding against the actual slice/support plan, and record its method and evidence in `ai-print review` before upload or physical start.
- Prefer a short result: files, critical dimensions, material/profile, orientation and support choice, estimated time/mass, and any unresolved limitation. Add tables or close-ups only when they clarify multiple parts or a specific concern.
- Distinguish **modeled**, **sliced and checked**, **uploaded**, **start accepted**, **printing observed**, and **completed**. Do not claim a stronger state than the evidence supports.
- When a print fails, identify the failure mechanism and change what addresses it. A brim fixes adhesion, not unsupported mid-air extrusion. Repeat checks affected by the fix, not the whole workflow by default.

## Repository discipline

Preserve unrelated user edits. Keep generated files under the repository's ignored build/output locations and local printer identity in its gitignored config. Before a requested commit, inspect status/diff, exclude generated build output, and use the configured author identity. Do not commit or change printer-control policy merely to make an ordinary task proceed.

## Executable workflow

For a normal ChatGPT conversation using Remote Desktop Commander, start with
`.venv/bin/ai-print context` and follow `CHAT_WORKFLOW.md`. Use `capabilities` when
only supported operations are needed, and `doctor` for a read-only end-to-end health
check. These commands are compact discovery entry points; they do not prepare, upload,
heat, move or start anything.

Prefer the tested `ai-print` CLI or its `ai-print-mcp` tools for trusted CadQuery
and oriented-STL preparation, existing Orca G-code import, job records and CC1 control.
Read [docs/WORKFLOW.md](docs/WORKFLOW.md) for commands
and actual check coverage. Reuse `check`/`repeat` for unchanged jobs; record actual
model/toolpath inspection via `review` without asking the user for another approval.
Do not interpret `sliced`, an upload receipt or a command Ack as physical printing.
