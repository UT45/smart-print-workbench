import math
import random
from pathlib import Path

import pytest
from shapely import LineString, unary_union

from ai_print_workbench.qa import add_toolpath_findings, validate_resolutions
from ai_print_workbench.slicing.layer_audit import _candidate_islands, inspect_layer_transitions


def _audit(path: Path) -> dict:
    return inspect_layer_transitions(
        path,
        line_width_mm=0.5,
        support_width_mm=0.5,
        layer_height_mm=0.2,
        support_gap_mm=0.15,
        critical_heights_mm=[0.2],
    )


def test_detached_model_island_and_targeted_support_gap(tmp_path: Path):
    gcode = tmp_path / "island.gcode"
    gcode.write_text(
        """G90
M83
G1 X0 Y0
;LAYER_CHANGE
;Z:0.2
;TYPE:Outer wall
G1 X10 Y0 E1
;LAYER_CHANGE
;Z:0.4
;TYPE:Outer wall
G1 X0 Y0
G1 X10 Y0 E1
G1 X30 Y0
G1 X40 Y0 E1
"""
    )

    result = _audit(gcode)

    assert result["complete"]
    assert result["layers_analyzed"] == 2
    assert result["detached_island_count"] == 1
    assert result["detached_islands"][0]["layer"] == 2
    surface = result["critical_surfaces"][0]
    assert surface["layer"] == 2
    assert surface["uncovered_lines_mm2"] > 4
    assert surface["support_overlap_mm2"] == 0


def test_real_support_below_layer_removes_island_and_covers_target(tmp_path: Path):
    gcode = tmp_path / "supported.gcode"
    gcode.write_text(
        """G90
M83
G1 X0 Y0
;LAYER_CHANGE
;Z:0.2
;TYPE:Outer wall
G1 X10 Y0 E1
;TYPE:Support interface
G1 X30 Y0
G1 X40 Y0 E1
;LAYER_CHANGE
;Z:0.4
;TYPE:Outer wall
G1 X0 Y0
G1 X10 Y0 E1
G1 X30 Y0
G1 X40 Y0 E1
"""
    )

    result = _audit(gcode)

    assert result["complete"]
    assert result["detached_island_count"] == 0
    surface = result["critical_surfaces"][0]
    assert surface["support_overlap_mm2"] > 4
    assert surface["uncovered_lines_mm2"] < 1


def test_anchored_bridge_is_not_a_detached_island(tmp_path: Path):
    gcode = tmp_path / "bridge.gcode"
    gcode.write_text(
        """G90
M83
G1 X0 Y0
;LAYER_CHANGE
;Z:0.2
;TYPE:Outer wall
G1 X10 Y0 E1
;LAYER_CHANGE
;Z:0.4
;TYPE:Bridge
G1 X0 Y0
G1 X40 Y0 E1
"""
    )

    result = _audit(gcode)

    assert result["complete"]
    assert result["detached_island_count"] == 0
    assert result["critical_surfaces"][0]["uncovered_lines_mm2"] > 10


def test_interleaved_support_only_layer_preserves_previous_model(tmp_path: Path):
    gcode = tmp_path / "interleaved.gcode"
    gcode.write_text(
        """G90
M83
G1 X0 Y0
;LAYER_CHANGE
;Z:0.2
;TYPE:Outer wall
G1 X10 Y0 E1
;LAYER_CHANGE
;Z:0.3
;TYPE:Support
G1 X30 Y0
G1 X40 Y0 E1
;LAYER_CHANGE
;Z:0.4
;TYPE:Outer wall
G1 X0 Y0
G1 X10 Y0 E1
"""
    )

    result = _audit(gcode)

    assert result["complete"]
    assert result["layers_analyzed"] == 3
    assert result["detached_island_count"] == 0


def test_small_detached_island_survives_fast_screen(tmp_path: Path):
    gcode = tmp_path / "small_island.gcode"
    gcode.write_text(
        """G90
M83
G1 X0 Y0
;LAYER_CHANGE
;Z:0.2
;TYPE:Outer wall
G1 X10 Y0 E1
;LAYER_CHANGE
;Z:0.4
;TYPE:Outer wall
G1 X0 Y0
G1 X10 Y0 E1
G1 X30 Y0
G1 X32 Y0 E1
"""
    )

    result = inspect_layer_transitions(
        gcode, line_width_mm=0.5, support_width_mm=0.5,
        layer_height_mm=0.2, support_gap_mm=0.15,
    )

    assert result["complete"]
    assert result["detached_island_count"] == 1
    assert 1.0 < result["detached_islands"][0]["area_mm2"] < 2.0


def _exact_island_count(model, prior, support, width, support_width):
    tolerance = min(0.3, max(0.1, width / 2))
    model_area = unary_union([LineString(path).buffer(width / 2, quad_segs=4)
                              for path in model])
    contact_parts = [LineString(path).buffer(width / 2, quad_segs=4)
                     for path in prior]
    contact_parts += [LineString(path).buffer(support_width / 2, quad_segs=4)
                      for path in support]
    contact = unary_union(contact_parts).buffer(tolerance)
    components = getattr(model_area, "geoms", [model_area])
    return sum(part.area >= 1 and not part.intersects(contact) for part in components)


@pytest.mark.parametrize("width, offset, rows", [
    (0.4, (0.0786, 0.0725), [0, 0.6524]),
    (0.4, (0.1253, 0.0133), [0, 0.3136, 0.7211]),
    (0.45, (0.1325, 0.0756), [0, 0.3761, 0.8913]),
])
def test_narrow_detached_islands_without_critical_target(tmp_path, width, offset, rows):
    tx, ty = offset
    prior = [[(tx, ty), (10 + tx, ty)]]
    model = [[(tx, ty + row), (10 + tx, ty + row)] for row in rows]
    lines = ["G90", "M83", ";LAYER_CHANGE", ";Z:0.2", ";TYPE:Outer wall"]
    for path in prior:
        lines += [f"G1 X{path[0][0]:.4f} Y{path[0][1]:.4f}",
                  f"G1 X{path[1][0]:.4f} Y{path[1][1]:.4f} E1"]
    lines += [";LAYER_CHANGE", ";Z:0.4", ";TYPE:Outer wall"]
    for path in model:
        lines += [f"G1 X{path[0][0]:.4f} Y{path[0][1]:.4f}",
                  f"G1 X{path[1][0]:.4f} Y{path[1][1]:.4f} E1"]
    gcode = tmp_path / "nearby.gcode"
    gcode.write_text("\n".join(lines) + "\n")

    result = inspect_layer_transitions(
        gcode, line_width_mm=width, support_width_mm=width,
        layer_height_mm=0.2, support_gap_mm=0.15,
    )

    assert result["complete"]
    assert result["critical_surfaces"] == []
    assert result["detached_island_count"] == _exact_island_count(
        model, prior, [], width, width
    ) == 1


def test_vector_screen_never_dismisses_exact_islands_at_varied_angles():
    randomizer = random.Random(19)
    for width in (0.3, 0.4, 0.45, 0.5, 0.6):
        for _ in range(100):
            x, y = randomizer.random() * 0.15, randomizer.random() * 0.15
            first = randomizer.uniform(width * 0.75, width + 0.18)
            second = first + width + randomizer.uniform(0.001, 0.25)
            prior = [[(x, y), (10 + x, y)]]
            model = [prior[0], [(3 + x, y + first), (8 + x, y + first)],
                     [(4 + x, y + second), (7 + x, y + second)]]
            angle = randomizer.uniform(0, math.pi)
            cosine, sine = math.cos(angle), math.sin(angle)

            def rotate(paths, cosine=cosine, sine=sine):
                return [[(px * cosine - py * sine, px * sine + py * cosine)
                         for px, py in path] for path in paths]

            prior, model = rotate(prior), rotate(model)
            support_width = width * 0.9
            support = [[(4 + x, y + second + randomizer.uniform(-0.4, 0.4)),
                        (7 + x, y + second + randomizer.uniform(-0.4, 0.4))]]
            support = rotate(support)
            exact = _exact_island_count(model, prior, support, width, support_width)
            candidate = _candidate_islands(
                [LineString(path) for path in model],
                [LineString(path) for path in prior],
                [LineString(path) for path in support],
                width, support_width, min(0.3, max(0.1, width / 2)),
            )
            assert not exact or candidate


def test_detached_island_becomes_unresolved_review_finding(tmp_path: Path):
    gcode = tmp_path / "island.gcode"
    gcode.write_text(
        """G90
M83
G1 X0 Y0
;LAYER_CHANGE
;Z:0.2
;TYPE:Outer wall
G1 X10 Y0 E1
;LAYER_CHANGE
;Z:0.4
;TYPE:Outer wall
G1 X30 Y0
G1 X40 Y0 E1
"""
    )
    job = {"slice": {"inspection": {
        "first_layer": {"complete": True}, "layer_audit": _audit(gcode)
    }}, "mesh": {"orientation": {"findings": []}}}

    add_toolpath_findings(job)

    assert [item["id"] for item in job["qa_findings"]] == ["detached_islands"]
    with pytest.raises(ValueError, match="detached_islands needs method"):
        validate_resolutions(job, {"detached_islands": {
            "method": "bridge_verified", "evidence": "It looks like a bridge"
        }})


def test_bounded_audit_reports_incomplete_evidence(tmp_path: Path):
    gcode = tmp_path / "long.gcode"
    gcode.write_text(
        "G90\nM83\nG1 X0 Y0\n;LAYER_CHANGE\n;Z:0.2\n;TYPE:Outer wall\n"
        + "".join(f"G1 X{i / 10:.1f} Y0 E0.01\n" for i in range(1, 600))
    )
    result = inspect_layer_transitions(
        gcode, line_width_mm=0.5, support_width_mm=0.5,
        layer_height_mm=0.2, support_gap_mm=0.15, time_budget_s=1e-9,
    )

    assert not result["complete"]
    assert any("time budget" in problem for problem in result["problems"])
    job = {"slice": {"inspection": {
        "first_layer": {"complete": True}, "layer_audit": result
    }}}
    add_toolpath_findings(job)
    assert job["qa_findings"][0]["id"] == "layer_audit_incomplete"


def test_same_surface_merges_findings_but_other_height_remains_visible():
    job = {
        "mesh": {"orientation": {
            "findings": [{"id": "elevated_downward_surface", "message": "Large roof"}],
            "warnings": ["Large roof"],
            "largest_elevated_downward_surface": {"height_above_bed_mm": 7.0},
            "bed_plane_source_z_mm": 0,
        }},
        "printability": {"facts": {"screen_patch": None}},
        "slice": {"inspection": {
            "first_layer": {"complete": True},
            "layer_audit": {
                "complete": True, "detached_island_count": 0,
                "critical_surfaces": [
                    {"mesh_height_mm": 7.0, "layer": 36, "z_mm": 7.2,
                     "uncovered_lines_mm2": 363, "support_overlap_mm2": 0},
                    {"mesh_height_mm": 10.0, "layer": 51, "z_mm": 10.2,
                     "uncovered_lines_mm2": 100, "support_overlap_mm2": 0},
                ],
            },
        }},
    }

    add_toolpath_findings(job)

    assert job["mesh"]["orientation"]["findings"][0]["toolpath_layers"] == [36]
    assert [item["id"] for item in job["qa_findings"]] == ["layer_support_gap"]
    assert job["qa_findings"][0]["layers"] == [51]
