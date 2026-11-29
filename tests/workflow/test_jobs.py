import asyncio
import json
from pathlib import Path
from unittest.mock import patch

import cadquery as cq
import pytest

from ai_print_workbench.jobs import (
    check_job,
    load_job,
    prepare_job,
    review_job,
    save_job,
    start_job,
    upload_job,
)
from ai_print_workbench.validation import validate_mesh, validate_shape

ROOT = Path(__file__).resolve().parents[2]


def test_mesh_scale_and_disconnected_geometry_are_detected(tmp_path):
    shape = cq.Workplane("XY").box(20, 10, 2).val()
    cad = validate_shape(shape)
    export = tmp_path / "scaled.stl"
    cq.exporters.export(shape.scale(25.4), str(export))
    with pytest.raises(ValueError, match="dimensions"):
        validate_mesh(export, cad)
    compound = cq.Compound.makeCompound([shape, shape.translate((40, 0, 0))])
    with pytest.raises(ValueError, match="solid"):
        validate_shape(compound)
    with pytest.raises(ValueError, match="exceeds"):
        validate_shape(shape, build_volume=(10, 10, 10))


def test_full_orca_workflow_and_reuse_without_rebuild(tmp_path):
    model = tmp_path / "model.py"
    model.write_text((ROOT / "models/fixtures/washer/model.py").read_text())
    job = prepare_job(model, tmp_path / "jobs")
    assert job["state"] == "sliced"
    assert job["geometry"]["size_mm"] == pytest.approx([20, 20, 2])
    inspection = job["slice"]["inspection"]
    assert inspection["layer_count"] == 10
    assert inspection["model_nozzle_targets_c"] == [210]
    assert inspection["model_bed_targets_c"] == [60]
    assert inspection["filament_grams"] > 0
    assert inspection["first_layer"]["complete"]
    assert inspection["first_layer"]["areas_mm2"]["model"] > 0
    assert inspection["layer_audit"]["complete"]
    assert inspection["layer_audit"]["layers_analyzed"] == 10
    assert inspection["layer_audit"]["detached_island_count"] == 0
    path = job["job_path"]
    with patch(
        "ai_print_workbench.slicing.orca.subprocess.run", side_effect=AssertionError("No reslice")
    ):
        assert check_job(path)["valid"]
    model.write_text(model.read_text() + "\n# changed source\n")
    assert not check_job(path)["valid"]
    with pytest.raises(ValueError, match="Changed"):
        review_job(path, "Previously checked")



def test_unresolved_orientation_warning_cannot_be_reviewed(tmp_path):
    model = tmp_path / "suspended.py"
    model.write_text(
        """import cadquery as cq

def build(params):
    base = cq.Workplane("XY").box(10, 10, 2, centered=(True, True, False))
    post = cq.Workplane("XY").box(4, 4, 5, centered=(True, True, False)).translate((0, 0, 2))
    roof = cq.Workplane("XY").box(40, 10, 2, centered=(True, True, False)).translate((0, 0, 7))
    return base.union(post).union(roof)
"""
    )
    job = prepare_job(model, tmp_path / "jobs")
    path = Path(job["job_path"])
    check = check_job(path)
    assert check["orientation_warnings"]
    assert {finding["id"] for finding in check["findings"]} == {
        "elevated_downward_surface",
    }
    layer_screen = job["slice"]["inspection"]["layer_audit"]
    assert layer_screen["complete"]
    assert check["findings"][0]["toolpath_layers"] == [
        layer_screen["critical_surfaces"][0]["layer"]
    ]
    assert layer_screen["critical_surfaces"][0]["support_overlap_mm2"] == 0
    assert layer_screen["critical_surfaces"][0]["uncovered_lines_mm2"] > 100
    with pytest.raises(ValueError, match="Resolve each finding"):
        review_job(path, "Inspected orientation warning; support or reorientation is required")
    with pytest.raises(ValueError, match="support is disabled"):
        review_job(
            path,
            "Checked the relevant Orca layer",
            {
                "elevated_downward_surface": {
                    "method": "support_verified", "evidence": "Support reaches the roof"
                },
            },
        )
    assert check_job(path)["reviewed"] is False

    from ai_print_workbench.qa import validate_resolutions

    no_reach = load_job(path)
    no_reach["slice"]["settings"]["process"]["enable_support"] = "1"
    with pytest.raises(ValueError, match="no support footprint reaches"):
        validate_resolutions(no_reach, {
            "elevated_downward_surface": {
                "method": "support_verified", "evidence": "Support enabled in the preset"
            },
        })

    supported = prepare_job(model, tmp_path / "supported", process_overrides={"enable_support": "1"})
    supported_screen = supported["slice"]["inspection"]["layer_audit"]
    assert supported_screen["complete"]
    assert supported_screen["detached_island_count"] == 0
    assert supported_screen["critical_surfaces"][0]["support_overlap_mm2"] > 100
    assert {item["id"] for item in check_job(supported["job_path"])["findings"]} == {
        "elevated_downward_surface"
    }
    review_job(
        supported["job_path"],
        "Inspected generated support under the roof at layer 57 in Orca",
        {"elevated_downward_surface": {
            "method": "support_verified", "evidence": "Support interface spans the roof on layer 57"
        }},
    )
    assert check_job(supported["job_path"])["ready_for_upload"]


def test_imported_stl_uses_same_prepare_and_mesh_audit(tmp_path):
    source = tmp_path / "oriented.stl"
    shape = cq.Workplane("XY").box(20, 10, 2, centered=(True, True, False)).val()
    cq.exporters.export(shape, str(source))

    job = prepare_job(source, tmp_path / "jobs", slice=False)

    assert job["source_kind"] == "oriented_stl"
    assert job["geometry"]["source"] == "oriented_stl"
    assert job["mesh"]["size_mm"] == pytest.approx([20, 10, 2])
    assert job["printability"]["engine"] == "openscad-mcp"
    assert job["mesh"]["orientation"]["findings"] == []
    checked = check_job(job["job_path"])
    assert checked["valid"]
    assert [item["id"] for item in checked["findings"]] == ["imported_stl_scale"]
    source.write_bytes(b"changed")
    assert not check_job(job["job_path"])["valid"]


def test_explicit_do_not_print_source_is_audit_only(tmp_path):
    source = tmp_path / "rejected_DO_NOT_PRINT.stl"
    shape = cq.Workplane("XY").box(20, 10, 2, centered=(True, True, False)).val()
    cq.exporters.export(shape, str(source))

    with pytest.raises(ValueError, match="DO_NOT_PRINT"):
        prepare_job(source, tmp_path / "jobs")
    job = prepare_job(source, tmp_path / "jobs", slice=False)
    assert check_job(job["job_path"])["valid"]
    assert not check_job(job["job_path"])["ready_for_upload"]

    # The upload gate also catches an older sliced record with this source name.
    sliced = prepare_job(ROOT / "models/fixtures/washer/model.py", tmp_path / "jobs")
    record = load_job(sliced["job_path"])
    previous_path = record["model_path"]
    rejected_model = tmp_path / "rejected_DO_NOT_PRINT.py"
    rejected_model.write_bytes(Path(previous_path).read_bytes())
    record["model_path"] = str(rejected_model)
    for item in record["inputs"]:
        if item["path"] == previous_path:
            item["path"] = str(rejected_model)
    from ai_print_workbench.jobs import recipe_digest

    record["recipe_sha256"] = recipe_digest(record)
    save_job(Path(sliced["job_path"]), record)
    checked = check_job(sliced["job_path"])
    assert not checked["valid"]
    assert any("DO_NOT_PRINT" in problem for problem in checked["problems"])


def test_review_is_bound_to_exact_gcode(tmp_path):
    job = prepare_job(ROOT / "models/fixtures/washer/model.py", tmp_path)
    path = Path(job["job_path"])
    review_job(path, "Checked washer model and ten deposited layers")
    assert check_job(path)["ready_for_upload"]

    changed = load_job(path)
    gcode = Path(changed["artifacts"]["gcode"]["path"])
    alternate = gcode.with_name("alternate.gcode")
    alternate.write_bytes(gcode.read_bytes() + b"\n; revised after review\n")
    from ai_print_workbench.jobs import digest

    changed["artifacts"]["gcode"] = {"path": str(alternate), "sha256": digest(alternate)}
    changed["slice"]["gcode_path"] = str(alternate)
    changed["slice"]["gcode_sha256"] = digest(alternate)
    manifest = Path(changed["artifacts"]["slice_manifest"]["path"])
    manifest.write_text(json.dumps(changed["slice"], indent=2) + "\n")
    changed["artifacts"]["slice_manifest"]["sha256"] = digest(manifest)
    save_job(path, changed)
    checked = check_job(path)
    assert checked["valid"]
    assert not checked["reviewed"]
    assert not checked["ready_for_upload"]

def test_failed_build_has_persistent_reason(tmp_path):
    model = tmp_path / "broken.py"
    model.write_text('def build(params):\n    raise ValueError("broken model")\n')
    with pytest.raises(ValueError, match="broken model"):
        prepare_job(model, tmp_path / "jobs", slice=False)
    job = json.loads(next((tmp_path / "jobs").rglob("job.json")).read_text())
    assert job["state"] == "failed" and job["error"] == "broken model"


def test_start_is_not_resent_after_lost_ack_across_calls(tmp_path):
    # Use actual prepared job + real hash checks; only printer transport is replaced.
    job = prepare_job(ROOT / "models/fixtures/washer/model.py", tmp_path)
    path = Path(job["job_path"])
    review_job(path, "Offline regression fixture: inspected 20/6/2 washer and ten layers")

    class Controller:
        calls = 0

        async def upload(self, file, *, expected_sha256, remote_name):
            return {"filename": remote_name, "artifact": {"sha256": expected_sha256}}

        async def start(self, *args, **kwargs):
            self.calls += 1
            raise TimeoutError("Lost response")

    controller = Controller()
    asyncio.run(upload_job(path, controller))
    with pytest.raises(TimeoutError):
        asyncio.run(start_job(path, controller, approved=True, bed_clear=True))
    with pytest.raises(ValueError, match="already attempted"):
        asyncio.run(start_job(path, controller, approved=True, bed_clear=True))
    assert controller.calls == 1
    assert load_job(path)["printer"]["start_attempt"]["outcome"] == "failed_or_unknown"


def test_reprint_reuses_hashes_and_parameter_changes_invalidate(tmp_path):
    from ai_print_workbench.jobs import repeat_job

    job = prepare_job(ROOT / "models/fixtures/washer/model.py", tmp_path, slice=False)
    with patch(
        "ai_print_workbench.slicing.orca.subprocess.run", side_effect=AssertionError("No reslice")
    ):
        repeat = repeat_job(job["job_path"], tmp_path)
    assert repeat["reused_artifacts"]
    copied = load_job(repeat["job_path"])
    assert copied["artifacts"] == job["artifacts"]
    assert check_job(repeat["job_path"])["valid"]
    copied["params"]["outer_diameter"] = 40
    save_job(Path(repeat["job_path"]), copied)
    assert not check_job(repeat["job_path"])["valid"]


def test_known_preflight_rejection_allows_corrected_explicit_attempt(tmp_path):
    from ai_print_workbench.printer.connection import PreflightError

    job = prepare_job(ROOT / "models/fixtures/washer/model.py", tmp_path)
    path = Path(job["job_path"])
    review_job(path, "Offline regression fixture")

    class Controller:
        calls = 0

        async def upload(self, file, *, expected_sha256, remote_name):
            return {"filename": remote_name, "artifact": {"sha256": expected_sha256}}

        async def start(self, *args, **kwargs):
            self.calls += 1
            if self.calls == 1:
                raise PreflightError("Printer busy; no START sent")
            return {"accepted": True}

    controller = Controller()
    asyncio.run(upload_job(path, controller))
    with pytest.raises(PreflightError):
        asyncio.run(start_job(path, controller, approved=True, bed_clear=True))
    assert not path.with_suffix(".start-attempt").exists()
    assert asyncio.run(start_job(path, controller, approved=True, bed_clear=True))["accepted"]
    assert controller.calls == 2
