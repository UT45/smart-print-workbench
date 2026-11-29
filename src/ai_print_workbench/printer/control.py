"""Bounded CC1 operations shared by the CLI and MCP adapter.

No discovery, raw G-code, persistent control switch, or automatic command
retry. Approval/bed flags describe the current user-authorized operation;
callers must not manufacture them from an old or unreadable camera frame.
"""

from __future__ import annotations

import asyncio
import hashlib
import re
import shutil
import tempfile
from pathlib import Path

from .connection import (
    CONFIG_PATH,
    OutcomeUnknown,
    PreflightError,
    fresh_status,
    load_config,
    require_ack,
    verified_session,
    verify_identity,
)

_LAYERS = re.compile(
    r"^;\s*(?:total layer number|total layers|layer_count)\s*[:=]\s*(\d+)", re.IGNORECASE
)
_TERMINAL = {0, 8, 9}
_PREPARING = {1, 10, 11, 15, 16, 17, 18, 19, 20, 21, 22}


def _remote_name(name: str) -> str:
    if (
        not isinstance(name, str)
        or not name.lower().endswith(".gcode")
        or any(char in name for char in "/\\\x00\r\n")
        or name in {".gcode", "..gcode"}
    ):
        raise PreflightError("remote_name must be a bare .gcode filename")
    return name


def inspect_artifact(path, expected_sha256: str) -> dict:
    if not isinstance(expected_sha256, str) or not re.fullmatch(
        r"[0-9a-fA-F]{64}", expected_sha256
    ):
        raise PreflightError("expected_sha256 must identify the checked G-code")
    path = Path(path).resolve(strict=True)
    if not path.is_file() or path.suffix.lower() != ".gcode":
        raise PreflightError("artifact must be a local .gcode file")
    digest = hashlib.sha256()
    layers = None
    size = 0
    with path.open("rb") as source:
        for line in source:
            digest.update(line)
            size += len(line)
            match = _LAYERS.match(line.decode("ascii", errors="ignore"))
            if match:
                layers = int(match.group(1))
    if size == 0:
        raise PreflightError("G-code is empty")
    if digest.hexdigest() != expected_sha256.lower():
        raise PreflightError("G-code changed since validation: SHA-256 does not match")
    return {"path": str(path), "sha256": digest.hexdigest(), "size": size, "layers": layers}


def _state(status) -> dict:
    return {"print_status": status.print_status, "filename": status.filename, "raw": status.raw}


def _ready(status) -> None:
    if status.print_status not in _TERMINAL:
        raise PreflightError(
            "printer is not ready: active/paused/maintenance/error or unknown state"
        )
    if status.current_status and status.current_status != [0]:
        raise PreflightError("printer still reports busy; wait for its current operation")
    if status.print_info and status.print_info.err_num not in (None, 0):
        raise PreflightError("printer reports an unresolved error")


class PrinterController:
    def __init__(
        self,
        config_path=CONFIG_PATH,
        *,
        connect=None,
        status_timeout: float = 30,
        verify_timeout: float = 20,
        listing_delays=(0, 1, 2, 4),
    ):
        self.config_path = Path(config_path)
        self.connect = connect
        self.status_timeout = status_timeout
        self.verify_timeout = verify_timeout
        self.listing_delays = tuple(listing_delays)
        if not self.listing_delays:
            raise ValueError("at least one listing attempt is required")

    def _session(self, *, control=False):
        return verified_session(self.config_path, connect=self.connect, control=control)

    async def status(self) -> dict:
        async with self._session() as (printer, attributes, expected_id):
            async with asyncio.timeout(self.status_timeout):
                status = await printer.status()
            verify_identity(printer, attributes, expected_id)
            return {"identity_verified": True, "attributes": attributes.raw, "status": status.raw}

    async def list_files(self) -> dict:
        async with self._session() as (printer, _, __):
            return await printer.list_files("local", limit=0)

    async def history(self) -> dict:
        async with self._session() as (printer, _, __):
            return await printer.print_history()

    async def snapshot(self, path=None) -> dict:
        from .read_only import SNAPSHOT_PATH, save_snapshot

        saved = await save_snapshot(path or SNAPSHOT_PATH, config_path=self.config_path)
        return {"path": str(saved)}

    async def _remote_entry(self, printer, name: str, artifact: dict) -> dict:
        for delay in self.listing_delays:
            if delay:
                await asyncio.sleep(delay)
            listing = await printer.list_files("local", limit=0)
            entries = [row for row in listing.get("file_list", []) if row.get("filename") == name]
            if len(entries) > 1:
                raise PreflightError("multiple remote entries match the selected filename")
            if not entries:
                continue
            entry = entries[0]
            # The checked CC1 supplies bytes. Without bytes this wrapper cannot
            # bind an existing remote file to a local artifact merely by name.
            if entry.get("size") != artifact["size"]:
                raise PreflightError("remote G-code byte size is missing or does not match")
            if (
                artifact["layers"] is not None
                and entry.get("layer") is not None
                and entry["layer"] != artifact["layers"]
            ):
                raise PreflightError("remote G-code layer count does not match")
            return entry
        raise PreflightError("uploaded file not yet listed; reconcile before upload/start retry")

    async def upload(self, path, *, expected_sha256: str, remote_name: str | None = None) -> dict:
        artifact = inspect_artifact(path, expected_sha256)
        name = _remote_name(remote_name or Path(artifact["path"]).name)
        # Upload an immutable task-owned copy; changes to the source during a
        # transfer cannot silently replace the artifact that was checked.
        with tempfile.TemporaryDirectory(prefix="ai-print-upload-") as temporary:
            staged = Path(temporary) / name
            shutil.copyfile(artifact["path"], staged)
            inspect_artifact(staged, artifact["sha256"])
            async with self._session(control=True) as (printer, attributes, expected_id):
                verify_identity(printer, attributes, expected_id)
                try:
                    returned = await printer.upload_file(staged, remote_name=name)
                except Exception as error:
                    raise OutcomeUnknown(
                        "upload outcome unknown; inspect file listing before retry"
                    ) from error
                if returned != name:
                    raise OutcomeUnknown("upload returned an unexpected remote filename")
                entry = await self._remote_entry(printer, name, artifact)
                return {
                    "uploaded": True,
                    "target": {
                        "host": load_config(self.config_path)[0],
                        "mainboard_id": expected_id,
                    },
                    "filename": name,
                    "artifact": artifact,
                    "remote": entry,
                }

    async def _send(self, operation: str, call):
        try:
            reply = await call()
        except Exception as error:
            raise OutcomeUnknown(
                f"{operation} outcome unknown; inspect state before retrying"
            ) from error
        require_ack(reply, operation)
        return reply

    async def _observation(self, printer, *, matches=None) -> dict:
        try:
            async with asyncio.timeout(self.verify_timeout):
                while True:
                    state = await fresh_status(printer, timeout=self.verify_timeout)
                    if matches is None or matches(state):
                        return {"observed": True, "state": _state(state)}
        except (TimeoutError, StopAsyncIteration):
            return {"observed": False, "reason": "no confirming fresh telemetry within timeout"}

    async def start(
        self,
        path,
        *,
        expected_sha256: str,
        remote_name: str,
        approved: bool,
        bed_clear: bool,
        auto_leveling: bool = True,
        timelapse: bool = False,
    ) -> dict:
        if approved is not True:
            raise PreflightError(
                "starting this print requires the user's existing explicit authorization"
            )
        if bed_clear is not True:
            raise PreflightError("current bed clearance must be confirmed for this start")
        artifact = inspect_artifact(path, expected_sha256)
        name = _remote_name(remote_name)
        async with self._session(control=True) as (printer, attributes, expected_id):
            await self._remote_entry(printer, name, artifact)
            try:
                state = await fresh_status(printer, timeout=self.status_timeout)
            except TimeoutError as error:
                raise PreflightError(
                    "No fresh status before START; no start command sent"
                ) from error
            verify_identity(printer, attributes, expected_id)
            _ready(state)
            # Check again immediately before the only start command.
            inspect_artifact(path, expected_sha256)
            await self._send(
                "start",
                lambda: printer.start_print(
                    name, storage="local", auto_leveling=auto_leveling, timelapse=timelapse
                ),
            )
            result = {"accepted": True, "filename": name, "artifact": artifact}
            result.update(await self._observation(printer))
            result["printing_observed"] = False
            if result["observed"]:
                raw = result["state"]["raw"].get("PrintInfo", {})
                result["printing_observed"] = (
                    raw.get("Status") == 13
                    and str(raw.get("Filename", "")).rsplit("/", 1)[-1] == name
                    and isinstance(raw.get("TotalLayer"), (int, float))
                    and raw["TotalLayer"] > 0
                )
                result["preparing"] = raw.get("Status") in _PREPARING
            return result

    async def _job_action(self, action: str, *, approved: bool) -> dict:
        if approved is not True:
            raise PreflightError(f"{action} requires authorization for this job")
        async with self._session(control=True) as (printer, attributes, expected_id):
            state = await fresh_status(printer, timeout=self.status_timeout)
            verify_identity(printer, attributes, expected_id)
            code = state.print_status
            if action == "resume" and code != 6:
                raise PreflightError("resume requires a paused job")
            if action == "pause" and code != 13:
                raise PreflightError("pause requires an actively printing job")
            if action == "stop" and (code is None or code in _TERMINAL):
                raise PreflightError("stop requires a current nonterminal job")
            await self._send(action, getattr(printer, action))
            targets = {"pause": {6}, "resume": {13}, "stop": {0, 8}}
            observed = await self._observation(
                printer, matches=lambda st: st.print_status in targets[action]
            )
            return {"accepted": True, "action": action, **observed}

    async def pause(self, *, approved: bool) -> dict:
        return await self._job_action("pause", approved=approved)

    async def resume(self, *, approved: bool) -> dict:
        return await self._job_action("resume", approved=approved)

    async def stop(self, *, approved: bool) -> dict:
        return await self._job_action("stop", approved=approved)

    async def light(self, on: bool) -> dict:
        if type(on) is not bool:
            raise PreflightError("light state must be true or false")
        async with self._session(control=True) as (printer, attributes, expected_id):
            state = await fresh_status(printer, timeout=self.status_timeout)
            verify_identity(printer, attributes, expected_id)
            if state.light.get("SecondLight") == int(on):
                return {
                    "accepted": True,
                    "changed": False,
                    "observed": True,
                    "state": _state(state),
                }
            await self._send("light", lambda: printer.set_light(on))
            observed = await self._observation(
                printer, matches=lambda st: st.light.get("SecondLight") == int(on)
            )
            return {"accepted": True, "changed": True, **observed}

    async def speed(self, percent: int) -> dict:
        if type(percent) is not int or percent not in (50, 100, 130, 160):
            raise PreflightError("CC1 speed must be exactly 50, 100, 130 or 160 percent")
        async with self._session(control=True) as (printer, attributes, expected_id):
            state = await fresh_status(printer, timeout=self.status_timeout)
            verify_identity(printer, attributes, expected_id)
            if state.print_status not in (6, 13):
                raise PreflightError("Speed change requires an active or paused job")
            await self._send("speed", lambda: printer.set_print_speed(percent))
            return {"accepted": True, "percent": percent}
