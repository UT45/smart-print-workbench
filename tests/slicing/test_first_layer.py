from pathlib import Path

from ai_print_workbench.slicing.first_layer import inspect_first_layer


def test_first_layer_unions_model_and_separates_brim_support_from_startup(tmp_path: Path):
    path = tmp_path / "layer.gcode"
    path.write_text(
        """G90
M83
G1 X100 Y100
G1 X110 Y100 E1 ; startup purge, not the model layer
;LAYER_CHANGE
G1 X0 Y0 Z0.2
;TYPE:Brim
G1 X10 Y0 E1
;TYPE:Inner wall
G1 X0 Y0
G1 X10 Y0 E1
G1 X10 Y1 E1
;TYPE:Support material
G1 X20 Y0
G1 X30 Y0 E1
;LAYER_CHANGE
;TYPE:Inner wall
G1 X100 Y100 E1
"""
    )

    result = inspect_first_layer(path, line_width_mm=0.5, support_width_mm=0.3)

    assert result["complete"]
    assert result["model_components"] == 1
    assert 5 < result["areas_mm2"]["model"] < 6
    assert 5 < result["areas_mm2"]["brim"] < 6
    assert 3 < result["areas_mm2"]["support"] < 4
    assert result["widths_mm"]["support"] == 0.3
    assert result["segments"] == {"brim": 1, "model": 2, "support": 1}


def test_first_layer_handles_extruded_arcs_and_reports_unsupported_arcs(tmp_path: Path):
    path = tmp_path / "arcs.gcode"
    path.write_text(
        """G90
M83
G1 X0 Y0
;LAYER_CHANGE
;TYPE:Outer wall
G2 X0 Y0 I5 J0 E1
G2 X10 Y0 R5 E1
;LAYER_CHANGE
"""
    )

    result = inspect_first_layer(path, line_width_mm=0.5)

    assert not result["complete"]
    assert any("arc without I/J center" in problem for problem in result["problems"])
    assert 15 < result["areas_mm2"]["model"] < 17


def test_unrecognized_deposition_role_makes_footprint_incomplete(tmp_path: Path):
    path = tmp_path / "unknown-role.gcode"
    path.write_text(
        """G90
M83
G1 X0 Y0
;LAYER_CHANGE
;TYPE:Inner wall
G1 X10 Y0 E1
;TYPE:New slicer role
G1 X20 Y0 E1
;LAYER_CHANGE
"""
    )

    result = inspect_first_layer(path, line_width_mm=0.5)

    assert not result["complete"]
    assert "unclassified deposition role on layer 1: New slicer role" in result["problems"]
    assert result["segments"] == {"model": 1, "other": 1}
