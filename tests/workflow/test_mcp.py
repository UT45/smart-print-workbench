import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pycentauri.mcp.server import build_server as upstream_server

from ai_print_workbench.mcp_server import build_server

ROOT = Path(__file__).resolve().parents[2]


def test_upstream_mcp_dependency_and_own_tool_allowlist():
    assert upstream_server() is not None

    async def check():
        readonly = {tool.name for tool in await build_server().list_tools()}
        controlled = {tool.name for tool in await build_server(enable_control=True).list_tools()}
        assert "printer_files" in readonly and "printer_history" in readonly
        assert "import_gcode" in readonly
        assert "start_job" not in readonly
        assert controlled - readonly == {
            "upload_job",
            "start_job",
            "job_action",
            "printer_light",
            "printer_speed",
        }

    asyncio.run(check())


def test_real_stdio_handshake_and_model_tool(tmp_path):
    async def check():
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "ai_print_workbench.mcp_server"],
            cwd=str(ROOT),
            env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        )
        async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
            reply = await session.initialize()
            assert reply.serverInfo.name == "AI Print Workbench"
            listed = await session.list_tools()
            assert any(tool.name == "prepare_model" for tool in listed.tools)
            result = await session.call_tool(
                "prepare_model",
                {
                    "model_path": str(ROOT / "models/fixtures/washer/model.py"),
                    "out_dir": str(tmp_path),
                    "geometry_only": True,
                    "params": {"outer_diameter": 24, "inner_diameter": 8, "thickness": 3},
                },
            )
            assert not result.isError
            payload = json.loads(result.content[0].text)
            assert payload["geometry"]["size_mm"] == [24, 24, 3]
            checked = await session.call_tool("check_job", {"job_path": payload["job_path"]})
            assert json.loads(checked.content[0].text)["valid"]

    asyncio.run(check())
