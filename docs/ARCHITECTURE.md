# Smart Print Workbench architecture 2.0

One job record and one set of review/printer gates handle every supported input.
`ai-print prepare <model.py|oriented.stl>` creates a new slice;
`ai-print import-gcode <existing.gcode>` brings an Orca slice into that same route.
`ai-print-mcp` calls the same implementation. The retained `ai-print-job` commands
only validate or import existing 3MF/G-code artifacts; their old staging and START
route is retired.

## The default path

1. **Source and intent.** Record source files, parameters and hashes. CadQuery is
   the editable source for generated parts; an imported STL is the source when
   no CAD exists. Model-specific critical dimensions, fits, load path and motion
   envelopes stay in the model's engineering review or meaningful tests.
2. **CAD and mesh.** A CadQuery source must be a valid solid with expected count,
   volume and build-volume fit. Its exported STL must agree in dimensions and
   volume. Every STL, including imported ones, must be closed, consistently
   wound, connected, positive-volume and within the build envelope. An imported
   STL also raises a dimension-review finding because STL does not declare units.
   A source named `DO_NOT_PRINT` can be audited with `--geometry-only`, but is
   rejected by slicing and the upload gate.
3. **Printability screen.** The built-in audit measures planar bed contact and
   elevated downward horizontal surfaces. The pinned OpenSCAD MCP printability
   library runs as a short-lived subprocess in a locked, isolated Python
   environment. It adds overhang patches and estimated unsupported reach; it
   does not replace CadQuery or start a second MCP server. Large facts become
   review findings, not automatic orientation choices. A bottom SVG is generated
   only when a CadQuery job has an orientation finding.
4. **Slice or import.** Orca CLI receives one oriented STL, machine/process/material
   presets and job-local overrides. It keeps GUI presets untouched. The job
   records resolved profiles, Orca version, G-code and hashes. An existing CC1
   Orca G-code can be imported without slicing; its embedded settings and heater
   shutdown are checked, but CAD/STL geometry and resolved preset provenance are
   unavailable. A 3MF sliced through the compatibility command is hash-bound to
   the imported job.
5. **Toolpath screen.** The first labelled layer is parsed from emitted G-code.
   Deposited centerlines, including Orca arcs, are buffered to preset model or
   support widths and unioned separately for model, support, brim and skirt.
   Startup/purge paths before the first layer are excluded. This measures
   approximate footprints and connected components, not adhesion. A second
   streaming pass compares model and recent support centerlines across layers.
   Conservative vector connectivity screens for detached islands; uncertain
   components are checked with buffered polygons. Support coverage of new lines
   at mesh-flagged heights is measured with buffered polygons. Interleaved
   support-only layers retain the last model footprint. Variable Arachne widths
   are not reconstructed from G-code. Unsupported syntax, unknown roles or an
   unfinished scan become findings.
6. **Review.** The agent inspects the model and relevant Orca layers. Every
   finding needs a named resolution method and actual evidence. The review is
   bound to the exact available source and G-code hashes. Imported G-code always
   raises a manual plate, orientation, material and toolpath review finding.
   An unresolved or stale review blocks upload and start; ordinary warnings do
   not make the geometry invalid.
7. **Printer.** The existing identity, artifact, upload, current bed-clear and
   one-attempt START protections remain. A reprint reuses checked geometry and
   G-code, but refreshes printer readiness.

## Why these tools

- **CadQuery + OCCT** stays the primary source for parametric mechanical parts.
  AgentCAD's executable specifications and stage reports are useful design
  patterns; migrating model source formats would add work without closing the
  current printability gap.
- **OpenSCAD MCP's printability library** is installed in `tools/printability`
  with its own `uv.lock`. Its FastMCP 2+ dependency conflicts with the workbench's
  MCP 1.x requirement, so its measured facts cross a JSON subprocess boundary.
  The full OpenSCAD app and MCP server are unnecessary for the STL screen.
- **FreeCAD** remains an on-demand imported STEP/assembly investigation tool.
  CadQuery and FreeCAD both use OCCT, so it is not a wholly independent BREP
  kernel. Blender and Manifold are also on-demand tools, not default gates.
- **Orca's Python slicing plugins** are experimental and unavailable in the
  installed 2.4.2 workflow. The pinned CLI/G-code boundary is the repeatable
  default until a controlled slicer upgrade proves a richer interface.

## Speed and evidence rules

Do one build and one final slice by default. Compare alternative orientations
only when the first screen or design requirements create a real choice. The
OpenSCAD screen skips thickness rays and broad orientation sweeps in the normal
path; it is typically subsecond for ordinary mechanical meshes. The G-code pass
keeps recent centerlines and builds polygon unions only for uncertain islands or
mesh-flagged heights. It has a bounded time budget. `check` and `repeat` reuse
unchanged artifacts and never rebuild or reslice.

The job JSON is the record of facts, settings, findings and resolutions. `check`
revalidates source/output/profile hashes and consistency of the Orca slice
record. The compact CLI/MCP response exposes the few facts needed to decide
what to inspect next; full details remain in the job directory.

## Remaining boundary

Mesh overhang reach is an estimate, not measured bridge span. The layer pass
compares buffered G-code line footprints at preset widths and within the
configured support Z gap. XY overlap at a flagged layer confirms emitted
support nearby; it does not certify physical contact, bridge anchors, variable
Arachne widths or print quality. A connected bridge can have unsupported middle
lines without being a detached island. The agent still inspects the reported
layer and anchors in Orca before resolving a finding. Large G-code jobs may hit
the time budget and require manual layer verification.
