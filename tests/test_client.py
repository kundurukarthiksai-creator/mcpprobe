"""Tests for the stdio client harness against the fixture server."""

import asyncio
import sys
from pathlib import Path

from mcpprobe.client import connect_stdio, sample_arguments

FIXTURE = str(Path(__file__).with_name("fixture_server.py"))


def test_connect_fixture_handshake_and_snapshot():
    async def run():
        session = await connect_stdio([sys.executable, FIXTURE], timeout=5)
        try:
            assert session.attempted
            assert session.connected
            result = session.initialize_result
            assert result["serverInfo"]["name"] == "mcpprobe-fixture"
            assert result["protocolVersion"] == "2024-11-05"
            snap = await session.snapshot()
            assert snap.server_name == "mcpprobe-fixture"
            assert {tool["name"] for tool in snap.tools} == {
                "add",
                "weather_lookup",
                "echo_note",
                "get_counter",
                "big_dump",
                "loose_tool",
            }
            assert len(snap.resources) == 1
            assert len(snap.prompts) == 1
            assert snap.list_errors == {}
            response = await session.call(
                "tools/call", {"name": "add", "arguments": {"a": 2, "b": 3}}
            )
            assert response["result"]["content"][0]["text"] == "5"
        finally:
            await session.close()

    asyncio.run(run())


def test_connect_missing_command_records_error():
    async def run():
        session = await connect_stdio(
            ["/nonexistent/mcpprobe-no-such-server"], timeout=5
        )
        try:
            assert session.attempted
            assert not session.connected
            assert "could not launch" in session.initialize_error
        finally:
            await session.close()

    asyncio.run(run())


def test_connect_dead_process_records_error():
    async def run():
        # `true` exits at once without speaking MCP.
        session = await connect_stdio(["true"], timeout=5)
        try:
            assert session.attempted
            assert not session.connected
            assert session.initialize_error
        finally:
            await session.close()

    asyncio.run(run())


def test_sample_arguments_cover_required_types():
    schema = {
        "type": "object",
        "properties": {
            "city": {"type": "string"},
            "count": {"type": "integer"},
            "flag": {"type": "boolean"},
            "tags": {"type": "array"},
            "mode": {"type": "string", "enum": ["fast", "slow"]},
            "optional": {"type": "string"},
        },
        "required": ["city", "count", "flag", "tags", "mode"],
    }
    args = sample_arguments(schema)
    assert args == {
        "city": "test",
        "count": 1,
        "flag": True,
        "tags": [],
        "mode": "fast",
    }
    assert sample_arguments(None) == {}
    assert sample_arguments({}) == {}
