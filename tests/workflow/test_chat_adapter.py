import asyncio

from ai_print_workbench import chat_adapter


def _config(tmp_path):
    path = tmp_path / "local.toml"
    path.write_text(
        'host = "192.0.2.10"\n'
        'mainboard_id = "test-mainboard"\n'
        'control_enabled = false\n'
    )
    return path


def test_capabilities_keep_persistent_control_off():
    result = chat_adapter.capabilities()
    assert result["model"] and result["slice"] and result["check"]
    assert result["printer"]["persistent_control_enabled"] is False
    assert result["printer"]["physical_actions_require_current_user_authorization"] is True
    assert result["printer"]["speed_presets_pct"] == [50, 100, 130, 160]


def test_context_is_compact_and_summarizes_live_print(tmp_path, monkeypatch):
    async def fake_status(self):
        return {
            "identity_verified": True,
            "attributes": {
                "MachineName": "Centauri Carbon",
                "FirmwareVersion": "V1.4.49",
                "NetworkStatus": "wlan",
                "MainboardID": "must-not-leak",
            },
            "status": {
                "TempOfNozzle": 210.1,
                "TempOfHotbed": 60.0,
                "TempOfBox": 35.7,
                "TempTargetNozzle": 210,
                "TempTargetHotbed": 60,
                "PrintInfo": {
                    "Status": 13,
                    "Filename": "part.gcode",
                    "Progress": 21,
                    "CurrentLayer": 77,
                    "TotalLayer": 400,
                    "PrintSpeedPct": 100,
                },
            },
        }

    monkeypatch.setattr(chat_adapter.PrinterController, "status", fake_status)
    result = asyncio.run(chat_adapter.context(_config(tmp_path)))
    assert result["printer"]["reachable"] is True
    assert result["printer"]["identity_verified"] is True
    assert result["printer"]["print"]["filename"] == "part.gcode"
    assert result["printer"]["print"]["layer"] == 77
    assert "MainboardID" not in str(result["printer"])
    assert result["printer_target"]["persistent_control_enabled"] is False


def test_context_reports_unreachable_printer_without_losing_local_context(tmp_path, monkeypatch):
    async def fail_status(self):
        raise TimeoutError("offline")

    monkeypatch.setattr(chat_adapter.PrinterController, "status", fail_status)
    result = asyncio.run(chat_adapter.context(_config(tmp_path)))
    assert result["printer"]["reachable"] is False
    assert result["printer"]["error"] == "TimeoutError"
    assert result["software"]["cadquery"]
    assert result["capabilities"]["model"] is True


def test_doctor_is_read_only_and_checks_whole_chain(tmp_path, monkeypatch):
    async def fake_status(self):
        return {
            "identity_verified": True,
            "attributes": {"MachineName": "Centauri Carbon"},
            "status": {"PrintInfo": {"Status": 0}},
        }

    fake_orca = tmp_path / "OrcaSlicer"
    fake_machine = tmp_path / "machine.json"
    fake_process = tmp_path / "process.json"
    for path in (fake_orca, fake_machine, fake_process):
        path.write_text("x")
    monkeypatch.setattr(chat_adapter, "DEFAULT_ORCA", fake_orca)
    monkeypatch.setattr(chat_adapter, "DEFAULT_MACHINE", fake_machine)
    monkeypatch.setattr(chat_adapter, "DEFAULT_PROCESS", fake_process)
    monkeypatch.setattr(chat_adapter, "_orca_version", lambda: "2.4.2")
    monkeypatch.setattr(chat_adapter.PrinterController, "status", fake_status)

    result = asyncio.run(chat_adapter.doctor(_config(tmp_path)))
    assert result["read_only"] is True
    assert result["ok"] is True
    names = {check["name"] for check in result["checks"]}
    assert {"project_root", "python_stack", "orca", "printer_config", "printer_lan"} <= names
