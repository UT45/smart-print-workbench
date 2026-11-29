# Models

Each functional part should live in its own directory and contain:
- `requirements.toml`: measured inputs, interfaces, loads, material, and constraints.
- `model.py`: parametric CadQuery source.
- `README.md`: purpose, assembly notes, and revision context.
- optional model-specific tests under `tests/geometry/`.

Generated STEP/STL/3MF files belong under `build/` and are not source-of-truth.

Prefer dimensions that describe interfaces: PCB outline, hole pattern, shaft diameter, bearing seat, fastener type, insertion depth, wall thickness, and clearances.
