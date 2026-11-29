from pathlib import Path

import cadquery as cq
import pytest

from ai_print_workbench.job.artifacts import inspect_mesh
from ai_print_workbench.validation import validate_mesh, validate_shape


def _export(shape, path: Path) -> None:
    cq.exporters.export(shape, str(path), tolerance=0.01, angularTolerance=0.1)


def test_flat_part_reports_meaningful_bed_contact_without_orientation_warning(tmp_path: Path):
    shape = cq.Workplane("XY").box(20, 10, 2, centered=(True, True, False)).val()
    cad = validate_shape(shape)
    stl = tmp_path / "flat.stl"
    _export(shape, stl)

    orientation = validate_mesh(stl, cad)["orientation"]

    assert orientation["planar_bed_contact_area_mm2"] == pytest.approx(200.0, rel=1e-3)
    assert orientation["planar_bed_contact_ratio"] == pytest.approx(1.0, rel=1e-3)
    assert orientation["largest_elevated_downward_surface"] is None
    assert orientation["warnings"] == []
    assert orientation["review_required"] is False


def test_large_elevated_downward_surface_is_reported(tmp_path: Path):
    base = cq.Workplane("XY").box(10, 10, 2, centered=(True, True, False))
    post = cq.Workplane("XY").box(4, 4, 5, centered=(True, True, False)).translate((0, 0, 2))
    roof = cq.Workplane("XY").box(40, 10, 2, centered=(True, True, False)).translate((0, 0, 7))
    shape = base.union(post).union(roof).val()
    cad = validate_shape(shape)
    stl = tmp_path / "suspended_roof.stl"
    _export(shape, stl)

    orientation = validate_mesh(stl, cad)["orientation"]
    largest = orientation["largest_elevated_downward_surface"]

    assert largest is not None
    assert largest["height_above_bed_mm"] == pytest.approx(7.0, abs=0.05)
    assert largest["area_mm2"] > 300
    assert max(largest["span_xy_mm"]) >= 40
    assert any("elevated downward-facing" in warning for warning in orientation["warnings"])
    assert orientation["review_required"] is True


def test_legacy_mesh_inspector_exposes_same_orientation_evidence(tmp_path: Path):
    shape = cq.Workplane("XY").box(20, 10, 2, centered=(True, True, False)).val()
    stl = tmp_path / "flat.stl"
    _export(shape, stl)

    evidence = inspect_mesh(stl)

    assert evidence.passed
    assert evidence.orientation["planar_bed_contact_area_mm2"] == pytest.approx(200.0, rel=1e-3)
    assert evidence.orientation["warnings"] == []


def test_multiple_elevated_surfaces_remain_available_for_layer_audit(tmp_path: Path):
    base = cq.Workplane("XY").box(10, 10, 2, centered=(True, True, False))
    post = cq.Workplane("XY").box(4, 4, 10, centered=(True, True, False)).translate((0, 0, 2))
    lower = cq.Workplane("XY").box(40, 10, 1, centered=(True, True, False)).translate((0, 0, 7))
    upper = cq.Workplane("XY").box(30, 10, 1, centered=(True, True, False)).translate((0, 0, 10))
    shape = base.union(post).union(lower).union(upper).val()
    stl = tmp_path / "two_roofs.stl"
    _export(shape, stl)

    orientation = validate_mesh(stl, validate_shape(shape))["orientation"]

    heights = {round(item["height_above_bed_mm"]) for item in orientation["elevated_downward_surfaces"]}
    assert {7, 10} <= heights
    assert orientation["elevated_downward_surface_count"] >= 2
