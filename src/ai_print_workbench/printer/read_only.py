from __future__ import annotations

import argparse
import asyncio
import json
import logging
from pathlib import Path
from urllib.parse import urlsplit

import websockets
from pycentauri import sdcp
from pycentauri.camera import snapshot as camera_snapshot

from .connection import CONFIG_PATH, ROOT, load_config, require_ack, verified_session

SNAPSHOT_PATH = ROOT / "build/camera/latest.jpg"
VIDEO_STREAM_CMD = 386


async def get_state(config_path=CONFIG_PATH) -> dict:
    from .control import PrinterController

    return await PrinterController(config_path).status()


async def _set_video_stream(ws, mainboard_id: str, enabled: bool) -> str:
    packet = sdcp.build_request(VIDEO_STREAM_CMD, {"Enable": int(enabled)}, mainboard_id)
    await ws.send(sdcp.encode(packet))
    async with asyncio.timeout(10):
        while True:
            message = sdcp.parse_message(await ws.recv())
            if message.mainboard_id and message.mainboard_id != mainboard_id:
                raise RuntimeError("Camera connection returned a different printer identity")
            if message.request_id != packet["Data"]["RequestID"]:
                continue
            if not message.inner or message.inner.get("Cmd") != VIDEO_STREAM_CMD:
                continue
            require_ack(message, "camera stream")
            return str(message.inner["Data"].get("VideoUrl", ""))


async def save_snapshot(path: Path = SNAPSHOT_PATH, *, config_path=CONFIG_PATH) -> Path:
    host, mainboard_id = load_config(Path(config_path))
    async with verified_session(config_path):
        pass
    async with websockets.connect(f"ws://{host}:3030/websocket", max_size=None) as ws:
        original_error = None
        try:
            video_url = await _set_video_stream(ws, mainboard_id, True)
            parsed = urlsplit(video_url if "://" in video_url else f"http://{video_url}")
            if parsed.hostname and parsed.hostname != host:
                raise RuntimeError("Camera URL does not match the configured printer host")
            jpeg = await camera_snapshot(
                host, port=parsed.port or 3031, path=parsed.path or "/video"
            )
            path = Path(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(jpeg)
        except BaseException as error:
            original_error = error
            raise
        finally:
            try:
                await _set_video_stream(ws, mainboard_id, False)
            except Exception:
                if original_error is None:
                    raise
                logging.getLogger(__name__).warning("Camera cleanup also failed", exc_info=True)
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description="Read-only Centauri Carbon adapter")
    parser.add_argument("command", choices=("status", "snapshot"))
    parser.add_argument("--config", type=Path, default=CONFIG_PATH)
    args = parser.parse_args()
    if args.command == "status":
        print(json.dumps(asyncio.run(get_state(args.config)), indent=2))
    else:
        print(asyncio.run(save_snapshot(config_path=args.config)))


if __name__ == "__main__":
    main()
