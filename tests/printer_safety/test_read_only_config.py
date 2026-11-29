from pathlib import Path

import pytest

from ai_print_workbench.printer.read_only import load_config


def test_read_only_config_accepts_control_false(tmp_path: Path) -> None:
    cfg = tmp_path / "printer.toml"
    cfg.write_text('host = "192.0.2.10"\nmainboard_id = "abc"\ncontrol_enabled = false\n')
    assert load_config(cfg) == ("192.0.2.10", "abc")


def test_read_only_config_rejects_control_true(tmp_path: Path) -> None:
    cfg = tmp_path / "printer.toml"
    cfg.write_text('host = "192.0.2.10"\nmainboard_id = "abc"\ncontrol_enabled = true\n')
    with pytest.raises(RuntimeError, match="control_enabled = false"):
        load_config(cfg)
