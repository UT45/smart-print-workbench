from pathlib import Path

from ai_print_workbench.job.artifacts import inspect_gcode, sha256_file


def test_gcode_evidence_parses_orca_metadata(tmp_path: Path) -> None:
    path = tmp_path / "part.gcode"
    path.write_text(
        """; total layer number: 42
; total filament used [g] = 3.14
; estimated printing time (normal mode) = 12m 3s
; nozzle_temperature = 210
; hot_plate_temp = 60
; enable_support = 1
; brim_width = 8
; brim_object_gap = 0
G1 X1 Y1 E0.1
M104 S0
M140 S0
""",
        encoding="utf-8",
    )
    evidence = inspect_gcode(path)
    assert evidence.passed
    assert evidence.layers == 42
    assert evidence.filament_g == 3.14
    assert evidence.estimated_time == "12m 3s"
    assert evidence.nozzle_c == 210
    assert evidence.bed_c == 60
    assert evidence.support_enabled is True
    assert evidence.brim_width_mm == 8
    assert evidence.brim_gap_mm == 0
    assert evidence.sha256 == sha256_file(path)


def test_gcode_without_heater_shutdown_fails(tmp_path: Path) -> None:
    path = tmp_path / "unsafe.gcode"
    path.write_text("; total layer number: 1\nG1 X1 Y1 E0.1\n", encoding="utf-8")
    assert inspect_gcode(path).passed is False
