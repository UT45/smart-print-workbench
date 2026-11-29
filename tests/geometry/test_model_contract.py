"""Import/build contracts and independent dimensional checks for pipeline fixtures."""

from __future__ import annotations

import builtins
import importlib.util
import io
import math
import os
import sys
from pathlib import Path

import cadquery as cq
import pytest

REPO = Path(__file__).resolve().parents[2]
FIXTURES = REPO / "models" / "fixtures"


def load_model(name: str):
    path = FIXTURES / name / "model.py"
    spec = importlib.util.spec_from_file_location(f"contract_{name}", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("name", ["washer"])
def test_import_neither_builds_nor_writes(name, monkeypatch, capsys):
    """Ensure model imports never build geometry or write files."""
    real_open = builtins.open
    real_io_open = io.open
    real_os_open = os.open

    def checked_open(opener):
        def open_readonly(file, mode="r", *args, **kwargs):
            if any(flag in mode for flag in "wax+"):
                pytest.fail(f"Model import opened a file for writing: {file}")
            return opener(file, mode, *args, **kwargs)

        return open_readonly

    def os_open_readonly(path, flags, *args, **kwargs):
        if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            pytest.fail(f"Model import opened a file for writing: {path}")
        return real_os_open(path, flags, *args, **kwargs)

    def forbidden(*args, **kwargs):
        pytest.fail("Model import attempted to build, create directories or export")

    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    monkeypatch.setattr(builtins, "open", checked_open(real_open))
    monkeypatch.setattr(io, "open", checked_open(real_io_open))
    monkeypatch.setattr(os, "open", os_open_readonly)
    monkeypatch.setattr(os, "mkdir", forbidden)
    monkeypatch.setattr(cq, "Workplane", forbidden)
    monkeypatch.setattr(cq.exporters, "export", forbidden)
    module = load_model(name)
    assert callable(module.build)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize(
    "params, outer, inner, thickness",
    [({}, 20, 6, 2), ({"outer_diameter": 30, "inner_diameter": 12, "thickness": 3}, 30, 12, 3)],
)
def test_washer_is_an_annulus_with_requested_diameters(params, outer, inner, thickness):
    part = load_model("washer").build(params)
    assert isinstance(part, cq.Workplane)
    shape = part.val()
    assert shape.isValid() and len(shape.Solids()) == 1
    bounds = shape.BoundingBox()
    assert (bounds.xlen, bounds.ylen, bounds.zmin, bounds.zmax) == pytest.approx(
        (outer, outer, 0, thickness)
    )
    cylinders = [face for face in shape.Faces() if face.geomType() == "CYLINDER"]
    assert len(cylinders) == 2
    assert sorted(face.BoundingBox().xlen for face in cylinders) == pytest.approx([inner, outer])
    expected_volume = math.pi * (outer**2 - inner**2) * thickness / 4
    assert shape.Volume() == pytest.approx(expected_volume, rel=1e-10)


@pytest.mark.parametrize(
    "params",
    [
        {"outer_diameter": 0},
        {"outer_diameter": -20},
        {"inner_diameter": 0},
        {"inner_diameter": 20},
        {"inner_diameter": 21},
        {"thickness": 0},
        {"thickness": -1},
        {"thickness": float("nan")},
        {"outer_diameter": float("inf")},
        {"outer_diameter": True},
        {"inner_diameter": "6"},
        {"outer_radius": 10},
    ],
)
def test_washer_rejects_impossible_or_ambiguous_parameters(params):
    with pytest.raises(ValueError):
        load_model("washer").build(params)



def test_washer_exports_only_to_explicit_output_directory(tmp_path):
    output = tmp_path / "chosen-output"
    module = load_model("washer")
    assert module.main(["--out-dir", str(output)]) == 0
    assert {path.name for path in output.iterdir()} == {"washer.stl", "washer.step"}
    imported = cq.importers.importStep(str(output / "washer.step")).val()
    assert imported.isValid()
    assert imported.Volume() == pytest.approx(182 * math.pi)


@pytest.mark.parametrize("name", ["washer"])
def test_script_requires_explicit_destination(name):
    with pytest.raises(SystemExit) as exc:
        load_model(name).main([])
    assert exc.value.code == 2
