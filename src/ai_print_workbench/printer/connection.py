"""Small, version-specific connection checks for the stock CC1 SDCP API."""

from __future__ import annotations

import asyncio
import tomllib
from contextlib import aclosing, asynccontextmanager
from pathlib import Path

from pycentauri import Printer, sdcp

from ..paths import project_root

ROOT = project_root()
CONFIG_PATH = ROOT / "profiles/printer/local.toml"


class PrinterControlError(RuntimeError):
    """An operation did not meet its contract; the caller must not assume success."""


class IdentityMismatch(PrinterControlError):
    pass


class CommandRejected(PrinterControlError):
    pass


class OutcomeUnknown(PrinterControlError):
    """A command may have reached the printer. Reconcile before another command."""


class PreflightError(PrinterControlError):
    pass


def load_config(path: Path = CONFIG_PATH) -> tuple[str, str]:
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("control_enabled") is not False:
        raise PreflightError("persistent config requires control_enabled = false")
    host = data.get("host")
    mainboard_id = data.get("mainboard_id")
    if not isinstance(host, str) or not isinstance(mainboard_id, str):
        raise PreflightError("printer host and mainboard_id must be nonempty strings")
    host, mainboard_id = host.strip(), mainboard_id.strip()
    if not host or not mainboard_id or mainboard_id.startswith("REPLACE_"):
        raise PreflightError("printer host and mainboard_id are required")
    if any(char.isspace() or char in "/@\\" for char in host):
        raise PreflightError("host must be the configured hostname/IP, not a URL")
    return host, mainboard_id


class VerifiedPrinter(Printer):
    """Retain received envelope IDs that pycentauri 0.9.1 otherwise discards.

    The inherited connect() constructs this subclass. Do not use the library's
    preseeded mainboard_id property as evidence of the responding device.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.observed_mainboard_ids: set[str] = set()

    def _handle_frame(self, raw: str | bytes) -> None:
        message = sdcp.parse_message(raw)
        if message.mainboard_id:
            self.observed_mainboard_ids.add(message.mainboard_id)
        super()._handle_frame(raw)


def verify_identity(printer, attributes, expected: str) -> None:
    observed = set(getattr(printer, "observed_mainboard_ids", ()))
    if attributes.mainboard_id:
        observed.add(str(attributes.mainboard_id))
    raw_id = attributes.raw.get("MainboardID")
    if raw_id:
        observed.add(str(raw_id))
    if not observed:
        raise IdentityMismatch("printer identity was not present in the received data")
    if observed != {expected}:
        raise IdentityMismatch("received printer identity does not match the configured target")


async def fresh_status(printer, *, timeout: float = 30):
    """Wait for a newly received status, not the initial watch() cache."""
    async with asyncio.timeout(timeout):
        await printer.status()
        async with aclosing(printer.watch()) as updates:
            await anext(updates)
            return await anext(updates)


def require_ack(reply, operation: str) -> None:
    inner = reply.inner if isinstance(reply.inner, dict) else {}
    payload = inner.get("Data")
    ack = payload.get("Ack") if isinstance(payload, dict) else None
    if type(ack) is not int:
        raise OutcomeUnknown(f"{operation}: no valid Ack; inspect state before retrying")
    if ack != 0:
        raise CommandRejected(f"{operation}: printer rejected command (Ack {ack})")


@asynccontextmanager
async def verified_session(config_path=CONFIG_PATH, *, connect=None, control=False):
    host, expected_id = load_config(Path(config_path))
    connector = connect or VerifiedPrinter.connect
    printer = await connector(host, enable_control=control, mainboard_id=expected_id)
    async with printer:
        async with asyncio.timeout(20):
            attributes = await printer.attributes(timeout=10)
        verify_identity(printer, attributes, expected_id)
        yield printer, attributes, expected_id
