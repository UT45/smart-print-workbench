# Functional A/B/C process profiles

Reusable functional-print family for Elegoo Centauri Carbon 0.4 mm nozzle.
Printer runtime mode stays **Balanced / 100%**; do not use Sport as part of these profiles.
Material flow remains controlled by the selected filament profile (SUNLU PLA+ is currently capped at 19 mm^3/s).

| Profile | Name | Layer | Walls | Infill | Top | Bottom | Intended use |
|---|---|---:|---:|---:|---:|---:|---|
| A | Functional A 0.20 Fine | 0.20 mm | 3 | 12% gyroid | 4 layers / 0.80 mm | 3 / 0.60 mm | cleaner detail / tighter Z sampling |
| B | Functional B 0.24 Standard | 0.24 mm | 3 | 10% gyroid | 3 / 0.72 mm | 2 / 0.48 mm | general functional option when selected explicitly |
| C | Functional C 0.28 Fast | 0.28 mm | 3 | 8% gyroid | 3 / 0.84 mm | 2 / 0.56 mm | fast brackets, fixtures and coarse functional parts |

`ai-print prepare` still defaults to Orca's 0.20 mm Standard process. A/B/C are
named choices for a particular part; B is not an implicit CLI or MCP default.

Common settings inherited from Safe Fast:
- Arachne wall generator.
- Outer wall 100 mm/s, inner wall 150 mm/s, sparse infill 200 mm/s, travel 500 mm/s.
- Default acceleration 10000 mm/s^2; outer wall acceleration 5000 mm/s^2.
- Support is off by default; enable it per part when geometry requires it.
- Brim remains a part/job decision rather than a defining A/B/C difference.
- Initial layer remains 0.20 mm.
- XY line widths are intentionally identical across A/B/C: outer 0.42 mm, inner 0.45 mm, sparse infill 0.45 mm, top/internal solid 0.42 mm, first layer 0.50 mm.
- xy_hole_compensation and xy_contour_compensation are explicitly 0 in all three profiles, so A/B/C do not silently change nominal XY geometry.

Reference slice: TAPPER V07.01 Lightweight 2 mm, servo-wall-down orientation, SUNLU PLA+, no brim.
- A: 300 layers, 31m45s, 7.47 g.
- B: 250 layers, 27m13s, 7.44 g.
- C: 215 layers, 23m51s, 7.45 g.

Infill-pattern comparison on this thin-wall bracket showed gyroid, cubic, crosshatch and rectilinear within ~2 seconds and essentially identical material, so gyroid is retained for continuity. The meaningful speed difference comes from layer height and shell geometry, not infill pattern.
