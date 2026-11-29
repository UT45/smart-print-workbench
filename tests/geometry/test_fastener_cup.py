from __future__ import annotations

import importlib.util
from pathlib import Path

import trimesh

REPO = Path(__file__).resolve().parents[2]
MODEL_PATH = REPO / "models" / "fixtures" / "fastener_cup_v1" / "model.py"


def _load_model_module():
    spec = importlib.util.spec_from_file_location("fastener_cup_v1", MODEL_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_fastener_cup_geometry_is_valid() -> None:
    module = _load_model_module()
    solid = module.build().val()
    assert solid.isValid()
    assert len(solid.Solids()) == 1
    box = solid.BoundingBox()
    assert round(box.xlen, 3) == 50.0
    assert round(box.ylen, 3) == 50.0
    assert round(box.zlen, 3) == 12.0
    assert 7_000 < solid.Volume() < 8_500


def test_fastener_cup_mesh_is_watertight(tmp_path: Path) -> None:
    module = _load_model_module()
    stl = tmp_path / "fastener_cup.stl"
    module.exporters.export(module.build(), str(stl), tolerance=0.01, angularTolerance=0.1)
    mesh = trimesh.load(stl, force="mesh")
    assert mesh.is_watertight
    extents = [float(v) for v in mesh.extents]
    assert 49.95 <= extents[0] <= 50.01
    assert 49.95 <= extents[1] <= 50.01
    assert 11.99 <= extents[2] <= 12.01
