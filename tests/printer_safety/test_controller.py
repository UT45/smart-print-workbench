import asyncio
import hashlib
import json
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from pycentauri import Printer
from pycentauri.models import Attributes, Status

from ai_print_workbench.printer.connection import (
    CommandRejected,
    IdentityMismatch,
    OutcomeUnknown,
    PreflightError,
    VerifiedPrinter,
    fresh_status,
    verify_identity,
)
from ai_print_workbench.printer.control import PrinterController


def state(code=0, filename="", coarse=0):
    return Status.from_payload(
        {
            "CurrentStatus": [coarse],
            "PrintInfo": {
                "Status": code,
                "Filename": filename,
                "CurrentLayer": 1,
                "TotalLayer": 10,
                "ErrNum": 0,
            },
        }
    )


class FakePrinter:
    def __init__(self, code=0, ack=0, actual_id="expected", fail_start=False):
        self.current = state(code)
        self.ack = ack
        self.actual_id = actual_id
        self.fail_start = fail_start
        self.calls = []
        self.files = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def attributes(self, **kwargs):
        return Attributes.from_payload({"MainboardID": self.actual_id})

    async def status(self):
        return self.current

    async def watch(self):
        yield self.current  # SDK's initial cached value
        await asyncio.sleep(0)
        yield self.current  # New push, identity/state injected independently

    async def list_files(self, storage, *, limit):
        assert storage == "local" and limit == 0
        return {"file_list": self.files}

    async def upload_file(self, path, *, remote_name):
        self.calls.append("upload")
        self.files = [{"filename": remote_name, "size": path.stat().st_size, "layer": 10}]
        return remote_name

    async def start_print(self, name, **kwargs):
        self.calls.append("start")
        if self.fail_start:
            raise TimeoutError("Ack lost")
        self.current = state(13, name, 1)
        return SimpleNamespace(inner={"Data": {"Ack": self.ack}})

    async def pause(self):
        self.calls.append("pause")
        self.current = state(6, "test.gcode", 1)
        return SimpleNamespace(inner={"Data": {"Ack": self.ack}})


@pytest.fixture
def setup(tmp_path):
    config = tmp_path / "config.toml"
    config.write_text('host="offline.invalid"\nmainboard_id="expected"\ncontrol_enabled=false\n')
    gcode = tmp_path / "test.gcode"
    gcode.write_text("; total layer number: 10\nG1 X10 E1\n")
    sha = hashlib.sha256(gcode.read_bytes()).hexdigest()
    return config, gcode, sha


def controller(config, printer):
    async def connect(host, *, enable_control, mainboard_id):
        assert host == "offline.invalid" and mainboard_id == "expected"
        return printer

    return PrinterController(
        config, connect=connect, status_timeout=0.1, verify_timeout=0.1, listing_delays=(0,)
    )


@contextmanager
def no_network():
    with patch("socket.socket", side_effect=AssertionError("No network in printer tests")):
        yield


def run(coro):
    async def guarded():
        with no_network():
            return await coro

    return asyncio.run(guarded())


@pytest.mark.parametrize("actual_id", ["wrong", ""])
def test_identity_rejected_before_upload(setup, actual_id):
    config, file, sha = setup
    printer = FakePrinter(actual_id=actual_id)
    with pytest.raises(IdentityMismatch):
        run(controller(config, printer).upload(file, expected_sha256=sha))
    assert printer.calls == []


def test_upload_can_run_while_busy_and_checks_remote_bytes(setup):
    config, file, sha = setup
    printer = FakePrinter(code=13)
    result = run(controller(config, printer).upload(file, expected_sha256=sha))
    assert result["uploaded"] and result["remote"]["size"] == file.stat().st_size
    assert printer.calls == ["upload"]


def test_modified_gcode_rejected_before_connection(setup):
    config, file, sha = setup
    file.write_text("changed")
    printer = FakePrinter()
    with pytest.raises(PreflightError, match="changed"):
        run(controller(config, printer).upload(file, expected_sha256=sha))
    assert printer.calls == []


@pytest.mark.parametrize("code", [6, 13, 14, 15, 16, None])
def test_busy_paused_error_unknown_never_start(setup, code):
    config, file, sha = setup
    printer = FakePrinter(code=code)
    printer.files = [{"filename": file.name, "size": file.stat().st_size, "layer": 10}]
    with pytest.raises(PreflightError):
        run(
            controller(config, printer).start(
                file, expected_sha256=sha, remote_name=file.name, approved=True, bed_clear=True
            )
        )
    assert "start" not in printer.calls


@pytest.mark.parametrize(
    "ack, error", [(3, CommandRejected), (None, OutcomeUnknown), (False, OutcomeUnknown)]
)
def test_rejection_or_missing_ack_is_not_success(setup, ack, error):
    config, file, sha = setup
    printer = FakePrinter(ack=ack)
    printer.files = [{"filename": file.name, "size": file.stat().st_size, "layer": 10}]
    with pytest.raises(error):
        run(
            controller(config, printer).start(
                file, expected_sha256=sha, remote_name=file.name, approved=True, bed_clear=True
            )
        )
    assert printer.calls == ["start"]


def test_lost_start_ack_never_retried(setup):
    config, file, sha = setup
    printer = FakePrinter(fail_start=True)
    printer.files = [{"filename": file.name, "size": file.stat().st_size, "layer": 10}]
    with pytest.raises(OutcomeUnknown):
        run(
            controller(config, printer).start(
                file, expected_sha256=sha, remote_name=file.name, approved=True, bed_clear=True
            )
        )
    assert printer.calls == ["start"]


def test_success_requires_actual_printing_status(setup):
    config, file, sha = setup
    printer = FakePrinter()
    printer.files = [{"filename": file.name, "size": file.stat().st_size, "layer": 10}]
    result = run(
        controller(config, printer).start(
            file, expected_sha256=sha, remote_name=file.name, approved=True, bed_clear=True
        )
    )
    assert result["accepted"] and result["printing_observed"]
    assert printer.calls == ["start"]


def test_sdk_fresh_status_discards_cache_and_times_out_without_push():
    async def test():
        printer = Printer("offline.invalid", mainboard_id="expected")

        class Transport:
            async def send(self, packet):
                pass

        printer._ws = Transport()

        def frame(layer):
            return json.dumps(
                {
                    "Topic": "sdcp/status/expected",
                    "MainboardID": "expected",
                    "Status": {
                        "CurrentStatus": [1],
                        "PrintInfo": {"Status": 13, "Filename": "x.gcode", "CurrentLayer": layer},
                    },
                }
            )

        printer._handle_frame(frame(1))
        task = asyncio.create_task(fresh_status(printer, timeout=0.2))
        await asyncio.sleep(0.01)
        assert not task.done()
        printer._handle_frame(frame(2))
        assert (await task).print_info.current_layer == 2
        assert not printer._status_queues
        with pytest.raises(TimeoutError):
            await fresh_status(printer, timeout=0.02)
        assert not printer._status_queues

    run(test())


def test_actual_received_envelope_identity_overrides_preseed():
    printer = VerifiedPrinter("offline.invalid", mainboard_id="expected")
    printer._handle_frame(
        json.dumps(
            {
                "Topic": "sdcp/attributes/wrong",
                "MainboardID": "wrong",
                "Attributes": {"MachineName": "CC1"},
            }
        )
    )
    with pytest.raises(IdentityMismatch):
        verify_identity(printer, printer._latest_attributes, "expected")


def test_camera_matches_request_id():
    from ai_print_workbench.printer.read_only import _set_video_stream

    class Socket:
        async def send(self, encoded):
            request = json.loads(encoded)["Data"]
            self.messages = [
                {
                    "MainboardID": "expected",
                    "Data": {"Cmd": 386, "RequestID": "old", "Data": {"Ack": 3}},
                },
                {
                    "MainboardID": "expected",
                    "Data": {
                        "Cmd": 386,
                        "RequestID": request["RequestID"],
                        "Data": {"Ack": 0, "VideoUrl": "http://offline.invalid:3031/video"},
                    },
                },
            ]

        async def recv(self):
            return json.dumps(self.messages.pop(0))

    assert run(_set_video_stream(Socket(), "expected", True)).endswith("/video")
