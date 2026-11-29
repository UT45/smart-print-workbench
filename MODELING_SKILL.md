# Modeling and Slicing

Use for functional FDM parts, imported models and OrcaSlicer preparation. Follow the task scope and authorization rules in [SKILL.md](SKILL.md). Printer identity, material baseline and physical operations are in [PRINTER_SKILL.md](PRINTER_SKILL.md).

## Orchestration boundary

Design reasoning stays interactive: do not start a print workflow merely because a mechanism is being discussed or revised. For an authorized preparation task with a concrete trusted model, prefer `.venv/bin/ai-print prepare`; use `--geometry-only` when slicing is not needed. Use `check` for an existing job and `repeat` for a separately requested unchanged reprint. See [docs/WORKFLOW.md](docs/WORKFLOW.md) for the actual commands and check coverage.

Use `ai-print prepare` for trusted CadQuery `.py` sources and already oriented STL files. Use `ai-print import-gcode` for an existing CC1 Orca slice; its missing mesh/preset provenance requires a recorded manual review. The older `ai-print-job` commands only validate or import existing 3MF/G-code work into the same job route. Automated screens do not replace geometry-specific engineering review. Resolve fit, motion envelopes, functional support surfaces and unusual bridges/islands before physical start. Diagnostic slicing is allowed when it answers a concrete design question; avoid speculative multi-slice experiments.

## Design for the function

1. Establish the dimensions and interfaces that determine fit, load direction, motion, fastening and relevant operating temperature. Reuse measurements and decisions already supplied. Ask for an unknown mating dimension; parameterize noncritical assumptions and continue.
2. Use CadQuery for parametric mechanical parts; keep an existing suitable CAD workflow. Prefer a straightforward extrusion/revolve, ribs and standard fasteners over elaborate mechanisms or decorative bulk.
3. Name critical dimensions, clearances, wall thicknesses and fastener parameters. State whether a clearance is radial/per-side or diametral/total. Do not stack CAD clearance and slicer XY/hole compensation unknowingly. STL has no reliable unit declaration: verify millimeters and imported scale.
4. Design the load path and print orientation together. Protect loaded sections and fastener bosses, account for weaker layer-to-layer loading, and use fillets/gussets where they help. A self-supporting chamfer often prints more cleanly than a downward fillet. Preserve assembly/tool access and space for support removal.
5. Base screw pilots, snap-fits, inserts and sliding fits on known printer/material results. Use a small fit coupon only when an unproven interface could waste a substantial print or when requested; do not require recalibration for routine parts. [docs/TOLERANCES.md](docs/TOLERANCES.md) records the repository's fit conventions.

## Match detail to the nozzle and actual toolpaths

Prefer a clean, useful printed surface over CAD-only detail. For the usual 0.4 mm nozzle, do not add decorative microtexture, dense tiny teeth, needle tips or hairline lettering that cannot survive the selected process. Simplify noncritical imported detail as well; do not spend print time reproducing noise.

- Judge **XY feature width, tooth root, pitch and gaps** against the resolved extrusion widths, not nozzle diameter alone. The local 0.4 mm profiles commonly use about 0.42–0.45 mm lines; read the actual profile. A narrow ridge may collapse to one bead, neighboring teeth may merge, and a groove may disappear. Arachne's variable widths can preserve some thin features, but an emitted line does not prove useful shape or strength.
- For noncritical grip texture or decorative serrations, use fewer, wider, blunt ribs/teeth with open valleys instead of dense sharp microteeth. As a starting design heuristic, give a robust rib/tooth root room for roughly two extrusion lines or more, then inspect the slice; this is not a universal minimum dimension or strength guarantee. A smooth face is better when the texture adds no practical benefit. Example: replace optional 0.15 mm-wide microteeth with a coarser printable grip pattern; choose pitch, root and depth for that function, not by scaling the whole part.
- Judge **relief height/depth in Z** against layer height and orientation. Lowering layer height improves Z sampling; it does not automatically resolve narrower XY teeth or lettering. Broad shallow relief may print with a 0.4 mm nozzle even when its height is below 0.4 mm, so do not delete every sub-nozzle dimension. For example, 0.05 mm decorative relief is not a dependable distinct level in a fixed 0.20 mm-layer process; enlarge it, change the relevant process/orientation, or omit it when unimportant.
- Do not automatically erase or enlarge functional gear teeth, ratchets, snap features, mating serrations or calibrated clearances. Preserve pitch, tooth count, fit and required function. If those features cannot be manufactured with the current nozzle, redesign within those constraints or identify the specific need for another nozzle/process; ask only when a required interface or user requirement must change.
- Inspect the affected region in the final layer preview: do teeth/valleys remain distinct, does relief exist, are intended roots continuous, and does lettering remain readable? If the region vanishes, fuses, or degenerates into ineffective short starts/stops, simplify or enlarge the noncritical geometry and re-slice. Do not try to rescue unnecessary microdetail with extreme line widths, very slow printing or repeated calibration.
- Make routine simplification autonomously and briefly report what changed and why. Use a small coupon only for a consequential unproven functional texture/interface, not for every decorative detail.

For extrusion-width and variable-width background, see [Prusa's modeling guidance](https://help.prusa3d.com/article/modeling-with-3d-printing-in-mind_164135) and [Arachne documentation](https://help.prusa3d.com/article/arachne-perimeter-generator_352769). The local dimensions above are working heuristics; actual toolpaths and relevant print evidence decide.

## Check the geometry that matters

- For generated solids, check CAD validity, expected solid count, bounds and positive volume. Assert critical hole sizes/counts/spacing, wall/seat thicknesses and mounting offsets. Do not create tests that merely repeat assignments in the model.
- For assemblies, inspect motion endpoints and intermediate interference positions, keep-outs and hardware access. Verify that bosses, legs and pedestals actually join their intended base; deliberate separate printable bodies are valid.
- Inspect the exported model in useful views. One overall view plus a relevant detail is enough for a simple part; add underside/cross-section views for hidden elevated features and close-ups for critical interfaces. Five fixed views are not required.
- Export editable CAD/STEP where useful and STL/3MF for the slicer. Check the actual print export for scale, intended bodies, missing features, winding and watertightness when it is meant to represent a solid. Intentional surface/vase workflows need checks appropriate to that process.
- Fix export defects at the source first. For duplicate-vertex seams, use a weld tolerance well below the smallest intended feature or clearance, and inspect local changes plus bounds, topology and volume. Do not round every model to 0.001 mm or fill all holes automatically; a small global volume delta can hide a damaged fit feature.

## Orientation and support

Choose a pose that preserves load direction and fit, gives useful bed contact and limits cleanup. Start with the natural or previously successful pose. Compare two or three plausible alternatives only when the choice matters; angled poses and splitting a difficult part are valid options. A previous success is evidence when geometry and process still match.

Inspect the first appearance of raised features in the layer preview. Distinguish ordinary overhangs, bridges anchored to already printed material, and islands with no prior support. A CAD-valid suspended feature may be printable with supports or another pose; it is not automatically a CAD error. Diagnostic slicing is allowed before deciding the final support/orientation.

- **External bridge:** judge the actual unsupported distance between usable anchors, bridge direction, cooling and required underside quality. A G-code segment may include supported ends, or a single bridge may be split into many commands; maximum segment length is not the bridge span. For the existing CC1/PLA baseline, spans around 15 mm are often reasonable candidates; longer or critical spans deserve a layer-preview check, an applicable successful example, support or reorientation. There is no universal 15/25/40 mm pass/fail ladder.
- **Overhang wall:** judge overlap with the previous layer's deposited area, line width, local layer height and cooling. A long perimeter does not mean a long unsupported span. A nearest-centerline distance alone is not an overlap test. A roughly 45-degree slope is a starting heuristic, not a universal capability limit; define the angle convention if reporting an angle.
- **Internal bridge:** commonly crosses sparse infill. Inspect the actual gaps and anchors when relevant; neither its long path length nor its feature label establishes failure or success.
- **Bridge perimeter:** Orca can label nearby bridge outlines as overhang walls. Inspect the shared layer and anchors rather than reporting the same feature as a second independent defect.

Use support where it improves the finished part. Prefer a better pose, a printable bridge or targeted supports when equally effective; automatic support is acceptable when its generated result is sensible. Pick normal/tree and build-plate-only/everywhere based on whether they actually reach the feature and can be removed. Brim and mouse ears address bed attachment, not elevated islands.

Protect calibrated holes, mating flats, sliding faces and snap surfaces from support scars where practical. If contact is unavoidable, allow accessible cleanup or a designed machining allowance and verify fit; ask only if this compromises a user requirement. Report meaningful support cost when comparing alternatives, without arbitrary percentage-based approval gates.

After enabling support, inspect the affected layers: support may be omitted by bridge filtering, threshold, blockers or build-plate-only settings. Adjust the relevant setting or pose and re-slice if the air gap remains. Supports can reduce unsupported spans, but the checkbox alone does not prove that they did. See the installed-version equivalents of [Orca support settings](https://github.com/OrcaSlicer/OrcaSlicer/wiki/support_settings_support).

For small decorative figurines with fragile hair, fingers, crowns or similar features, prefer an easy-removal organic-tree baseline rather than dense generic auto-tree settings. The failed 80 mm Princess Duo print used 2.0 mm tree tips and 30% top branch density; removal broke hair and model features. For comparable 0.4 mm-nozzle / 0.20 mm-layer figurines, start around 1.0 mm tree tips, 2.0 mm main branches, 15% top branch density, 0.30 mm top Z gap and 0.50 mm XY distance, then inspect the actual contact points. Keep support on the build plate where practical and avoid placing contacts on fragile decorative details when a nearby stronger surface can carry the support. Treat these as a proven local recovery baseline, not universal minima; if removal is still destructive, reduce contact count or tip size before increasing model-support bonding.

## Bed contact and plate layout

**Mandatory orientation sanity gate:** before calling an oriented STL/3MF print-ready,
inspect the actual oriented mesh, not only CAD validity/bounds. For the primary model
workflow, read the orientation evidence returned by `ai-print prepare`. For an
existing/manually exported STL, use the same command on that oriented STL.
At minimum review planar model-to-bed contact area/ratio and any elevated
downward-facing horizontal surface (area, height and XY span). zmin == 0, a valid
solid, or a small overall Z height does **not** prove that the part is supported by
the bed. Resolve every orientation warning by changing pose, adding/reviewing real
support, or explicitly verifying an intentional bridge before recording the job
review. OpenSCAD mesh reach is a screen, not the span of a physical bridge;
inspect the actual relevant Orca layers. Resolve every finding with a named
method and evidence in `ai-print review --resolutions`.

- Inspect the actual first printed layer of each object, including intentional raft/support bases. Check narrow or curved contact, disconnected feet, warping-prone corners and tall flexible parts. Small area alone does not make a short washer unstable; height/base ratio alone does not establish a brim width.
- Keep a proven no-brim setup for stable parts. Add a modest outer brim or local mouse ears when attachment is doubtful; widen or adjust the pose when that addresses a specific tipping/warping problem. Account for height, center of mass, base shape, adhesion history and acceleration/nozzle interaction together.
- For stability that relies on brim attachment, inspect actual coupling at the model edge. Zero `brim_object_gap` is a useful starting choice for maximum attachment; a small nonzero gap reduces attachment and can still work. Neither a nonzero gap nor a zero setting proves the physical outcome by itself. Avoid fusing material into a precision opening. [Orca brim settings](https://github.com/OrcaSlicer/OrcaSlicer/wiki/others_settings_brim) explain the tradeoff.
- Check transformed part geometry against the bed and other parts, including support, brim, skirt and purge footprints. Bounding boxes are a broad screen; intersecting boxes do not prove intersecting geometry. Deliberately shared/merged brims are allowed if removable. Unintended part/support intersections or paths outside the printable region must be fixed.
- Use layer-by-layer printing for ordinary multi-part plates. Sequential/by-object printing additionally needs the printer's toolhead/gantry clearance envelope, not just nonoverlapping XY footprints.
- `ai-print prepare` reports a union of deposited first-layer line footprints, separated by Orca role into model/support/brim/skirt and excluding startup paths. It also screens later layers for fully detached model islands and checks generated support footprints at mesh-flagged heights. Inspect the reported layer, especially when the audit is incomplete or claims no support at a suspected roof. These are width-based XY estimates, not proof of physical adhesion, bridge anchors or support contact; Orca may label brim outside object comments. Do not substitute `sum(length × width)` or a convex hull for union contact area.

## Slice from a known baseline

Use the current installed OrcaSlicer and the correct machine, nozzle, filament and build-plate presets. Preserve working settings unless the task or a defect gives a reason to change them. Do not modify system presets in place.

- Select layer height for fit/surface detail, not simply minimum time. Use finer or variable layers where curvature or Z dimensions benefit; coarse layers are reasonable elsewhere within the nozzle/profile's supported range. Check that thin walls, hole roofs and small details survive as actual toolpaths.
- Choose perimeters and top/bottom **thickness**, not infill alone, for structural sections. Keep enough material around fasteners; use local modifiers where they avoid overbuilding the whole part. Check seam placement, elephant-foot effects and support access on functional faces.
- For time optimization, compare the same geometry, layout, slicer version and resolved profiles. Measure where time is spent: thin shells may have almost no sparse-infill cost. Tune the dominant features, layer height or acceleration within the working process, then re-slice. Path-length share is not time share, and `length / speed` omits acceleration and cooling delays.
- Check volumetric demand before increasing speed. `Q ≈ line_width × layer_height × speed` is a screening estimate; the slicer/extrusion plan provides a better value. A printer speed multiplier can exceed the slicer's flow cap and reduce cooling time. Do not promise a proportional time saving.
- Refresh affected exports and re-slice after a geometry, orientation, layout or setting change. Reuse unchanged CAD/mesh checks; inspect changed layers and repeat whole-plate settings/bounds checks on the new slice.

### Orca CLI and 3MF handling

The following are local observations from Orca 2.4.2, not guarantees for every version. Check local `--help`, preset schema and errors before adapting commands.

- Prefer a copy of a validated 3MF when retaining its layout/profiles. For geometry updates, use Orca's replace/reload model workflow and verify pose and settings afterward. Matching bounding boxes cannot prove orientation; inspect an asymmetric feature or the actual transform. Sampled shape signatures may help but are ambiguous on symmetric parts.
- `Metadata/project_settings.config` is a project config, not a typed preset for `--load-settings`. Use the correct machine/process/filament preset format and preserve their inheritance. Do not change `"from"` merely to disguise a config as another type.
- CLI inheritance or bed-type selection can leave wrong filament labels or zero bed targets. Verify resolved temperatures and material in both project and emitted G-code; flatten critical values when the installed CLI requires it.
- When relative-E validation asks for `G92 E0` in `layer_gcode`, resolve the profile's extrusion mode/layer reset convention using the installed machine preset. Loading through 3MF to bypass a validator is not evidence of correct G-code. Inspect emitted `M82`/`M83` and `G92` behavior.
- Direct 3MF archive editing is a fallback for automation, not the default. Work on a copy; preserve units, mesh/object IDs, component/build transforms, relationships, per-object settings and painted metadata, and invalidate cached toolpaths/previews. Reopen, inspect and re-slice. Do not assume meshes must be centered or keep the same bounding box.
- For a performance comparison, reproduce the baseline sufficiently to explain material/time differences. Investigate meaningful unexplained drift; do not require exact equality of estimates as proof of identical geometry.

## Final printable artifact

Before declaring a G-code ready, check these once for the final slice:

1. Exact model revision/file, scale, expected part count, placement, nozzle/printer and plate/material profiles.
2. Plausible layers/max Z, the first-layer footprint reported by `ai-print`, and actual toolpaths at relevant thin features, bridges, islands and support transitions. Resolve incomplete automatic evidence in the slicer preview; an ordinary job does not require building a new universal analyzer.
3. Actual first-layer and print-phase temperature commands, extrusion mode, wall/top/bottom/infill settings and flow limits. Distinguish startup cleaning/parking/purge paths from model extrusion using the printer's validated sequence.
4. Supports, brim and clearances match the chosen plan. Stock start/end behavior is preserved, including final heater-off commands.
5. Estimated time/material and any known cleanup or untested fit assumption. Keep a compact record of source revision, slicer/profile/settings identity and the G-code SHA-256 for upload handoff. A multi-part table is useful when parts have different concerns, not mandatory for every print.

If parsing G-code, honor units, `G90/G91`, `M82/M83`, `G92`, retractions, layer changes and arcs if present. Track modal feed rate and extrusion; travel moves and unretraction alone are not deposited material. Do not present a limited parser's output as a complete preflight. Resolve an uncertain critical region in the preview or with a targeted check.

If a model defect is found, invalidate only the affected downstream artifact and make the corrected file unambiguous. Preserve a failed slice for diagnosis with a clear `INVALID` label or manifest entry. Use geometry revisions for geometry changes and distinguish process/layout variants without forcing a new CAD version. Reprinting unchanged validated G-code needs fresh printer readiness, not another export.

## Executable model preparation

Use `ai-print prepare` for trusted models exposing `build(params)` or legacy
`build_model()` without parameters, and for already oriented STL sources; see
[docs/WORKFLOW.md](docs/WORKFLOW.md).
The command exports CAD/STL/previews, checks objective geometry and runs Orca with
resolved profiles. It does not replace the model-specific fit/strength/support
review above. Record that actual review in the job without asking for another
user confirmation. `check`/`repeat` reuse unchanged artifacts.


## User model catalog

- Store user-facing finished and in-progress model source/artifacts under an operator-selected local model directory outside the repository, organized by the existing thematic catalog. Create a sensible category/subfolder when a new project does not belong in an existing one.
- Treat the workbench repository as tooling, reusable profiles, tests and workflow code—not as the default permanent home for the user's model collection.
- Keep the editable source beside its exported STEP/STL when practical. Temporary preparation/slice outputs may still live in ignored workbench build locations or a model-specific `PREPARED` folder.
- Do not move an existing user model into the repository merely to use `ai-print`; operate on it in place or export derived temporary artifacts.
