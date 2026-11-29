# Printer Control

Operate the configured Elegoo Centauri Carbon CC1 efficiently. Follow [SKILL.md](SKILL.md) for scope and existing authorization, and [MODELING_SKILL.md](MODELING_SKILL.md) for printable artifacts. This file records the locally observed CC1 firmware V1.4.49 / SDCP V3.0.0 behavior and installed pycentauri 0.9.1 interfaces; recheck relevant compatibility after a version change.

## Target and working material

- Identity/host configuration is `profiles/printer/local.toml` and remains gitignored. Keep persistent `control_enabled = false`; the current read-only adapter requires it. Do not expose credentials or identifiers unnecessarily.
- The validated Orca machine is `Elegoo Centauri Carbon 0.4 nozzle`: 256 × 256 × 256 mm printable volume, 0.4 mm hardened-steel nozzle, Klipper-flavor G-code. The known stock SDCP `XYZsize=218.88x128.88x220` is incorrect for this setup. Use the validated machine profile for slicing; investigate a new/unexplained equipment mismatch instead of ignoring all firmware differences.
- Default filament: SUNLU PLA+ 1.75 mm, `profiles/materials/sunlu-pla-plus-ecc.json`. Existing successful baseline: nozzle **210 C**, textured PEI bed **60 C**, flow ratio **0.98**, pressure advance **0.024**, maximum volumetric speed **19 mm³/s**. Retain these for the same setup; they are print-proven settings, not certified material/flow limits. User-supplied manufacturer ranges are 210–235 C nozzle and 55–65 C bed.
- Use a matching profile when the material/nozzle/plate changes. Do not transfer this baseline blindly or recalibrate a working spool for every ordinary print. Marketing strength claims are not design allowables; dimensional fits depend on the printed process.

## Tool routing

- When Remote Desktop Commander is available, it is the default bridge for local Mac access needed by this printer workflow: read/write project files, run `ai-print` and compatibility imports, open OrcaSlicer, inspect snapshots and operate the printer through the tested local tooling. Do **not** send the user to Work mode first just because the action is local or controls the printer. Use another mode only if this bridge is unavailable/fails or a higher-priority platform rule requires it.
- A connected Remote Desktop Commander plus the tested `ai-print` workflow is sufficient to execute an already-authorized START from normal chat; still follow all freshness, identity, bed-clear and no-duplicate-START rules below.

## Firmware V1.4.49 compatibility smoke (2026-09-15)

- OTA update from V1.1.29 to **V1.4.49** retained SDCP **V3.0.0**, the same MainboardID and the advertised `FILE_TRANSFER`, `PRINT_CONTROL`, and `VIDEO_STREAM` capabilities. Live identity/status, camera snapshot, file inventory, and chamber-light control all passed through `ai-print` / pycentauri 0.9.1.
- The V1.4.49 status payload adds `AmsConnectStatus`; the existing parser tolerates it. Idle was observed with `CurrentStatus=[0]` and `PrintInfo.Status=0`. Treat `PrintInfo.Status` as authoritative; do not encode coarse `CurrentStatus=[1]` as an idle requirement.
- Immediately after the firmware update, raw SDCP Cmd 320 returned `Ack=0` with `HistoryData=[]` while the pre-update G-code file inventory remained intact. This is a real empty firmware history response, not a pycentauri field-name/parser mismatch. Treat old print history as cleared/reset and recheck Cmd 320 after the first post-update completed print.
- V1.4.49 light Cmd 403 was accepted and the new light state was observed, then restored. Snapshot video enable/disable still works. No start/heat/motion command was issued solely for this smoke test.

## Scope of control

- Status, camera, file/history listing and chamber light needed for inspection are routine observation. No separate approval is needed for each read or light toggle.
- Upload a validated file when requested or needed for the authorized print workflow. Upload does not start printing. For a local file-preparation request, deliver the files without adding an unsolicited printer operation.
- A clear request such as “печатай” for the identified job already authorizes upload, start and its stock leveling/heating/cleaning sequence. Do not ask twice. If the request was preparation only, finish the concrete artifact before asking to print.
- Direct requests to pause, stop, resume, change light or select a supported speed authorize that operation. Check the relevant live job/state, then execute and verify. After a fault, resume only when the cause is resolved and the user has authorized resumption; do not repeatedly ask for the same authorized action.
- Use one-shot control for the requested operation and close the session afterward. Keep library control switches and any applicable wrapper checks in place. A user request is not a reason to change persistent policy or bypass a rejected operation.
- Prefer supported pycentauri methods and a narrow deterministic helper. Never pass natural-language text through as arbitrary G-code or guess motion/heater/protocol payloads. Maintenance, firmware changes and power automation are separate tasks.

## Available tools and freshness

Prefer `ai-print printer` or the equivalent `ai-print-mcp` tools for current CC1 operations; see [docs/WORKFLOW.md](docs/WORKFLOW.md). Run from the repository root:

```sh
.venv/bin/ai-print printer status
.venv/bin/ai-print printer snapshot
.venv/bin/ai-print printer files
.venv/bin/ai-print printer history
.venv/bin/ai-print check <job.json>
.venv/bin/ai-print printer upload --job <job.json>
.venv/bin/ai-print printer start --job <job.json> --approved --bed-clear
```

Upload/start examples apply only to an authorized workflow. `--approved` reflects existing user authorization; `--bed-clear` reflects current camera inspection or current direct confirmation, not a placeholder to set blindly. `ai-print check` must report `ready_for_upload: true`: record actual model/toolpath review and resolve every finding before upload.

The shared core verifies received identity, fresh pre-start status, artifact binding and command Ack. Job records retain review/upload evidence and ambiguous start attempts. A known preflight rejection permits a corrected explicit attempt; uncertainty after sending START requires reconciliation. `ai-print-printer` remains a read-only compatibility command. Existing 3MF/G-code enters the same gates through `ai-print import-gcode` or the compatibility import command. The old `ai-print-job` staged START is retired; upload and start only through `ai-print` or its MCP tools.

The new `ai-print` start operation performs only a bounded immediate observation. It may return `accepted` without `printing_observed` while healthy stock preparation continues for several minutes. This is not by itself a failure and must not trigger another START. Continue fresh observation in the active task or an explicitly established monitoring mechanism when needed; do not claim the CLI keeps monitoring after it returns. It does not provide background monitoring through completion. Use the monitoring guidance below, report meaningful transitions and avoid repetitive unchanged updates.

- `Printer.connect(host, enable_control=False, mainboard_id=...)` is the read-only starting point. On this firmware, supplying the configured ID avoids waiting for an idle Attributes push. Supplying an ID does **not** verify the responding device: compare the received `attrs.mainboard_id` / `attrs.raw["MainboardID"]` against the pinned ID. If absent, obtain the identity from a read-only discovery/SDCP envelope; never substitute `printer.mainboard_id`, which may be the value supplied at connect.
- In pycentauri 0.9.1, `status()` and `attributes()` may return cached values. A second call is not a fresh read. Use a new connection or a newly received status event with its receipt time; the first `watch()` item may also be cached. After a command, wait for telemetry received after that command. An acknowledgment alone does not show the resulting state.
- Reuse a connection during bounded preparation/monitoring when useful, but track freshness and identity. If evidence is stale or identity was not verified, obtain it before the affected action; use the tested shared core rather than duplicating protocol logic in an ad hoc script.
- With an unreachable host, make a bounded read-only retry and inspect route/Wi-Fi/host reachability. Failed ping, incomplete ARP and `No route to host` establish unreachability from this computer, not a unique cause. Do not diagnose a firewall or powered-off printer as proven from these alone.
- When reconnecting to a changed DHCP address, accept it only after a read-only response proves the same configured MainboardID. An exact identity match can restore the same target without another approval; ambiguous identity or a different printer requires clarification. Do not select another printer merely because its model/name matches.

For fresh status on the same connection in the installed 0.9.1 public API, the first watch item is the cache and the next is a newly received event. Keep a bounded timeout and handle absent `print_info`/fields as unknown:

```python
import asyncio
from contextlib import aclosing

async def fresh_status(printer):
    async with asyncio.timeout(30):
        await printer.status()
        async with aclosing(printer.watch()) as updates:
            await anext(updates)  # Initial cached item.
            return await anext(updates)
```

There is no public forced Attributes refresh on an existing 0.9.1 connection: reconnect and call `attributes(timeout=10)`. Do not invent `refresh=True` or force-read methods.

## Upload: verify the artifact, not the bed

1. Identify the exact checked G-code and record its bytes and local SHA-256. Prefer a revision plus short hash in the filename to avoid stale same-name files. Confirm target identity and the server's readiness to accept a file. A warm or occupied bed does not itself prevent upload.
2. `Printer.disk_info()` is not available for CC1 SDCP. Use Attributes `RemainingMemory` when present with known units; otherwise report space as unknown and use the upload result. Do not invent a successful free-space check or delete files without a deletion request.
3. Send this artifact with `upload_file()` through an authorized control session. The installed SDK supplies the transfer's MD5 and checks chunk responses. A failed or timed-out upload needs read-only reconciliation before another transfer.
4. Find the returned remote filename with `list_files("local", limit=0)` or paging; the default list covers only 100 entries. Compare name, byte size and available layer metadata with the local artifact. If initially absent, retry listing a few times with short backoff (for example 1, 2, 4, 8 seconds); do not immediately upload again.
5. SDCP listing does not expose a SHA-256. The local hash binds the checked file to the file sent; it does not prove a remote hash match. Missing optional metadata is unknown, not a fabricated match. Resolve an actual size/layer mismatch before start; use transfer acknowledgment plus available metadata when fields are unavailable.

## Start and reconcile

Immediately before starting, use fresh evidence that:

- the responding device is the configured printer;
- there is no active/paused job, maintenance operation or blocking error;
- the installed plate and loaded filament match the job, with enough material based on available spool information/estimate;
- the intended bed region is clear and the plate is in place, using a current readable camera view or the user's current direct confirmation if the camera cannot show it;
- the selected remote file is the checked upload and the requested start authorization still applies.

Residual heat is normal; expected authorized preheating is not a reason to cool down to zero. Investigate unexplained heater targets or an active operation instead of interrupting them automatically.

The locally verified call is `start_print(remote_name, storage="local", auto_leveling=True, timelapse=False)`. Use these stock options unless the task requires a supported change. In pycentauri 0.9.1, control calls return a `ParsedMessage`; check `((reply.inner or {}).get("Data") or {}).get("Ack")`. `Ack == 0` means accepted, not yet printing. Missing/nonzero Ack or a timeout needs state inspection, not a blind repeated start.

- Read `PrintInfo.Status`; `CurrentStatus` is only coarse idle/busy. V1.4.49 idle has been observed as `[0]`; older firmware also used `[1]` in busy/printing observations. Do not derive print state from this field; use `PrintInfo.Status`.
- Relevant states: **6 paused, 8 stopped, 9 completed, 13 printing, 14 error, 15 auto-leveling, 16 preheating, 20 preheating completed**. Do not classify every non-13 state as failure.
- **Completed-screen / physical Confirm case:** after a finished print, the Centauri Carbon may remain on a physical `Completed` / `Confirm` screen even though LAN state is already `PrintInfo.Status=9`, `Filename=""`, with no active task. There is no verified pycentauri API method that presses/acknowledges that touchscreen Confirm, and none is required for the observed remote workflow. Treat status 9 + empty filename as idle only after the normal fresh identity/status and bed-clear checks. Confirm the exact next remote file (name, size, and expected layer count) before START, send exactly one START, then observe the stock startup transitions. An accepted Ack followed by normal states such as 16/1/20/21 means the new job has begun even if the panel had still shown Confirm immediately before START. Never emulate a touchscreen press or send a duplicate START merely to clear the old completed screen.
- Stock preparation took roughly seven minutes on one job, with filename/layer count initially empty. Allow healthy preparation to progress; inspect explicit errors immediately. Around ten minutes without meaningful state/progress is a reason to diagnose, not to resend the start command. Use bounded polls and communicate only meaningful transitions.
- Report “printing observed” only after fresh printing state, expected filename and plausible nonzero layer metadata identify this job. If start outcome remains uncertain, report it and prevent duplicate starts while reconciling status/history.
- Confirm completion from `print_history()` matched to the submitted filename and this run's start time. In the installed SDK, normalized `task_status` is 1 completed / 2 aborted; raw CC1 codes differ. `CurrentLayer == TotalLayer` alone is not proof (it can be 0/0 or stale). If history lags, report the fresh completion state as awaiting history confirmation rather than calling it a failure.

## Minimal-support slicing policy

- “Minimal support” means the **minimum local support required for a reliable print**, not global `support=OFF`. If a feature would begin in free air, a tall/narrow orientation is unstable, or a critical bridge is not credible, add local/manual support or change orientation before printing.
- Prefer orientation first, then intentional bridges, then small breakaway/manual supports, and only then auto-support. Keep precision interfaces such as printed threads, quick-release fits, detents and card-grip surfaces free of support whenever neighboring smooth geometry can be supported instead.
- For mixed-risk assemblies, isolate a tall/risky part on its own plate so its failure cannot ruin already-completed precision parts. Use object-specific support decisions rather than one global rule for the whole plate.
- A slicer reporting zero support is not itself a success criterion. Check bed contact area, unsupported first material, large down-facing regions, tall cantilevers and the layer direction of flexures before approving the job.

## Monitoring and active controls

- For a new or changed print, inspect a fresh image once actual first-layer extrusion is visible. For a known stable reprint, use the existing supervision arrangement. For tall/fragile parts or a known weak transition, choose an extra observation near the relevant layer/height; fixed 25%/50% checkpoints are not mandatory for every tall shape.
- Look for detached/shifted bases, lifting edges, leaning parts, failed supports and extrusion into empty space. An unclear frame means visual status is unconfirmed, not that the print has failed. Improve light/view first.
- Do not promise future monitoring without an active bounded monitoring session or an available scheduled mechanism requested by the user. For an unattended handoff, state whether anyone/anything is actually watching. Avoid a permanent high-frequency polling loop or repetitive unchanged notifications.
- **Defect-after-START rule:** if a concrete defect is discovered in the exact artifact that is currently being printed — for example the wrong model/revision, malformed or incorrect plate layout, wrong quantity/orientation, slicing/process/material mistake, corrupt G-code, unsafe toolpath, or a geometry error that can compromise the intended part — **STOP the active print first, before further diagnosis**. Do not leave the printer running while investigating a known defect in the launched job. Then verify the stopped state and report what was found. This standing stop condition applies only when the defect is positively tied to the active launched artifact; an unclear camera frame, a merely suspected issue, or a defect found only in an abandoned pre-START draft does not by itself trigger STOP.
- On any other fault, promptly report the observed problem. Carry out a previously authorized pause/stop policy when its conditions match; otherwise do not invent permission to alter the job. A direct “stop/pause” request needs no second confirmation. Verify the current job and the new state; uncertain results require read-only reconciliation before retrying.
- Speed presets are **50/100/130/160%** (silent/balanced/sport/ludicrous) on this setup; use `set_print_speed("balanced")` or its supported percentage equivalent. An arbitrary 120% may acknowledge without effect. If the user requests an unsupported value, explain the supported choices instead of silently rounding upward. For a requested increase, check flow/cooling implications from the slice; retain the working speed if the requested mode exceeds the process limit and explain the specific constraint.
- After a supported speed/light/pause/resume/stop command, check Ack and **new** telemetry for the expected change. `PrintSpeedPct` multiplies feature-specific G-code speeds; it is not an independent mm/s setting.

## Camera and light

- CC1 V1.1.29 requires temporary SDCP Cmd 386 video enable. Prefer the repository snapshot path; release a stream enabled for a snapshot afterward, including cleanup on failure. Do not claim that an old saved frame is current. Do not interrupt an already active user stream unnecessarily.
- If visibility is too dark, read `LightStatus.SecondLight` and call `set_light(True)` only when needed. In the installed SDK this uses Cmd 403 with exactly `{"LightStatus":{"SecondLight":1}}`. Check Ack/new light state, then take a **new** snapshot.
- Keep this light operation restricted to that field; never append temperature, fan, speed or motion settings. If the light is on and the view remains obscured, report the visibility limit. Obtain direct bed confirmation only when clearance is needed for a start or other requested operation; a camera-only request does not need it. Do not home/jog just to improve the camera view. Leave light on for active observation unless the user requests otherwise.

## Preserve validated stock behavior

- Stock PLA print-phase temperatures are 210/60 C. Temporary 140/250 C targets during cleaning/preparation are a known stock sequence, not the filament's steady print settings. Start G-code includes `G28` then `M729` nozzle cleaning.
- Short homing endpoint taps were observed; do not tune stall/homing merely to suppress an expected sound. Diagnose a changed or persistent collision as a separate issue.
- Stock end parking includes X202, Y250 and Y264.5. Y264.5 is a validated service move outside the nominal print area; this exception is for the matching stock sequence, not arbitrary model extrusion or travel outside bounds. Preserve heater-off commands and clone user profiles for any requested sequence experiment.

## Known unsupported operations

These are limitations of the checked CC1 firmware/API path, not permanent statements about all Elegoo printers. Resolve them only through a separately requested, documented compatibility investigation.

- **Filament load/unload:** Cmd 1025 with the SDK empty payload previously produced no Ack/activity; official `elegoo-link` mappings for 1024/1025 were disabled and pycentauri marked them unprobed. Use the touchscreen for Load/Unload; do not retry guessed payloads or substitute raw extrusion.
- **Idle/post-print jog:** Cmd 401 and the web-envelope variation returned Ack 3 without motion. Do not retry blindly or automatically home to enable jogging.
- **Power:** no stock CC1 LAN sleep/off/wake command is verified. External switched power would need its own supported device and idle/cooldown handling. Do not use power loss as a normal stop command.


## Material selection rule

- CAD/STEP/STL geometry does not bind a filament. A slicer project/3MF may carry a selected filament preset, and final G-code binds the actual material-dependent temperatures, cooling, flow and retraction used for that print.
- Record a project's preferred material in its README/job metadata, but do not assume that preference when creating a new slice after the context has changed.
- If the user explicitly names the material for the current job, use that matching profile without asking again. If material is not explicit and the job is being newly sliced/prepared, ask which filament to use before producing the final printable G-code.
- For an unchanged validated G-code reprint, do not re-ask the material choice; instead verify that the physically loaded spool/filament matches the material already baked into that G-code before START.
