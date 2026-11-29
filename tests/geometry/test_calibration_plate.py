from __future__ import annotations

import importlib.util
from pathlib import Path

import trimesh

REPO = Path(__file__).resolve().parents[2]
MODEL_PATH = REPO / "models" / "fixtures" / "functional_calibration_plate_v1" / "model.py"


def _load_model_module():
    spec = importlib.util.spec_from_file_location("functional_calibration_plate_v1", MODEL_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_calibration_plate_geometry_is_valid() -> None:
    module = _load_model_module()
    solid = module.build_model().val()
    assert solid.isValid()
    box = solid.BoundingBox()
    assert round(box.xlen, 3) == 120.0
    assert round(box.ylen, 3) == 90.0
    assert round(box.zlen, 3) == 14.0


def test_calibration_plate_mesh_is_watertight(tmp_path: Path) -> None:
    module = _load_model_module()
    stl = tmp_path / "plate.stl"
    module.exporters.export(module.build_model(), str(stl), tolerance=0.01, angularTolerance=0.1)
    mesh = trimesh.load(stl, force="mesh")
    assert mesh.is_watertight
    assert [round(float(v), 3) for v in mesh.extents] == [120.0, 90.0, 14.0]
    assert mesh.volume > 40_000
