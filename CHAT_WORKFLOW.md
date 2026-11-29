# ChatGPT Chat + Remote Desktop Commander

This is the short entry point for using Smart Print Workbench from a normal
ChatGPT conversation through Remote Desktop Commander. Do not require Codex
mode, Work mode, or direct MCP registration when RDC is available.

## First call

From the repository root, run:

```sh
.venv/bin/ai-print context
```

Use its compact JSON to learn the workbench paths, installed stack, profiles,
recent jobs, printer target and current printer state. Do not re-scan the Mac
unless this command reports missing or inconsistent state.

Use `.venv/bin/ai-print capabilities` when only the supported operations are
needed. Use `.venv/bin/ai-print doctor` for a read-only end-to-end health check.
## Read the right skill

- Read `SKILL.md` for every substantial 3D-print task.
- Read `MODELING_SKILL.md` for CAD, STL/STEP, orientation, supports or slicing.
- Read `PRINTER_SKILL.md` for live status, camera, upload or physical control.
- Do not read unrelated skill files just because they exist on the machine.

Interpret the user's natural-language request in ChatGPT. The Mac side should
receive narrow deterministic commands, not free-form instructions.

## Normal flow

For a new part: understand dimensions -> model -> `ai-print prepare` -> inspect
reported findings and relevant Orca layers -> record resolutions -> report.
Preparation does not authorize a physical print. Use the same `ai-print prepare`
for an already oriented STL; do not treat
zmin == 0, a valid solid or bounding-box fit as bed-contact evidence.

For an unchanged job: `ai-print check <job.json>` and reuse valid artifacts.
Use `repeat` only for a separately requested reprint.

For printer observation, use `ai-print printer status` or `snapshot`.
Do not infer current printer state from old files or old camera frames.
## Physical actions

A clear current instruction to print the identified job authorizes the normal
upload/start sequence described in `SKILL.md` and `PRINTER_SKILL.md`.
Do not ask for the same authorization twice.

Before START, use current evidence for printer identity, job binding and bed
clearance. Never invent `--approved` or `--bed-clear`.

After a completed print, the Centauri Carbon may still show a physical
`Completed` / `Confirm` screen while LAN `PrintInfo.Status=9` and an empty
filename already mean idle. Do not block a new authorized print just because of
that panel screen, and do not try to emulate a touchscreen press. Recheck identity,
idle state, bed clearance and the exact next remote file (name/size/layers), then
send one START only. Normal post-START transitions such as 16/1/20/21 are evidence
that the next job was accepted; never send another START just to clear the old
Confirm screen.

Pause, resume, stop, light and supported speed changes require the corresponding
current user request or authorization. One standing exception is the
defect-after-START rule from `PRINTER_SKILL.md`: if a concrete defect is found in
the exact artifact currently printing, STOP first, verify the stopped state, and
only then diagnose/report; do not keep a known-bad launched job running while
investigating it. Do not apply this exception to an unclear observation or to a
bad draft that was never launched. Do not change persistent
`control_enabled = false`; control is enabled only for the individual operation.

## Useful commands

```sh
.venv/bin/ai-print context
.venv/bin/ai-print capabilities
.venv/bin/ai-print doctor
.venv/bin/ai-print prepare <model.py|oriented.stl> [options]
.venv/bin/ai-print check <job.json>
.venv/bin/ai-print review <job.json> --note '<actual inspection>' [--resolutions '<JSON>']
.venv/bin/ai-print printer status
.venv/bin/ai-print printer snapshot
```
Keep user-facing replies short: identify the exact revision/job, important
dimensions, material/process, estimated time/mass, current printer state and any
real unresolved limitation. Distinguish prepared, sliced, reviewed, uploaded,
start accepted, printing observed and completed.
