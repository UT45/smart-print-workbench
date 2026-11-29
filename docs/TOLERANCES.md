# Engineering Tolerances

These are starting assumptions, not universal truths. Calibrate against the actual printer/material/process.

## Default fit policy
- Critical dimensions must be explicit model parameters.
- Holes, shafts, bearings, inserts, and mating faces need named clearance values.
- Never infer a press fit from nominal dimensions alone.

## Calibration roadmap
Create dedicated coupons for:
- XY hole compensation.
- External/internal dimensional accuracy.
- Sliding-fit clearances.
- M3/M4 screw clearance holes.
- Heat-set insert pockets.
- Snap-fit behavior.
- Thin-wall reliability.

## Functional-part rule
For brackets, guides, flywheels, PCB fixtures, and enclosures, document load direction, fastening method, expected temperature, material, and failure consequence before selecting wall/perimeter/infill settings.

Measured calibration data will replace generic defaults in version-controlled material/process profiles.
