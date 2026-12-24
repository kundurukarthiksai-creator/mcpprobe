"""Tests for the MCPProbe command-line interface."""

import json
import sys
from pathlib import Path

import pytest

from mcpprobe.cli import build_parser, main

FIXTURE = str(Path(__file__).with_name("fixture_server.py"))


def test_help_exits_zero(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main(["--help"])
    assert excinfo.value.code == 0
    out = capsys.readouterr().out
    assert "mcpprobe" in out
    assert "scan" in out


def test_scan_help_exits_zero(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main(["scan", "--help"])
    assert excinfo.value.code == 0
    out = capsys.readouterr().out
    assert "--url" in out
    assert "--format" in out


def test_version_exits_zero(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main(["--version"])
    assert excinfo.value.code == 0
    assert "0.1.0" in capsys.readouterr().out


def test_scan_requires_a_target():
    parser = build_parser()
    args = parser.parse_args(["scan"])
    args.server_command = []
    args.url = None
    args.transport = None
    with pytest.raises(SystemExit):
        from mcpprobe.cli import resolve_target

        resolve_target(args)


def test_scan_fixture_server_text_report(capsys):
    exit_code = main(["scan", sys.executable, FIXTURE])
    assert exit_code == 0
    out = capsys.readouterr().out
    assert "MCPProbe report card" in out
    assert "complete" in out
    assert "protocol.handshake" in out


def test_scan_fixture_server_json_report(capsys):
    exit_code = main(
        ["scan", "--format", "json", sys.executable, FIXTURE]
    )
    assert exit_code == 0
    report = json.loads(capsys.readouterr().out)
    assert report["target"]["transport"] == "stdio"
    assert report["target"]["command"] == [sys.executable, FIXTURE]
    assert report["status"] == "complete"
    assert report["summary"]["total"] == len(report["checks"])
    by_id = {check["id"]: check for check in report["checks"]}
    assert by_id["protocol.handshake"]["status"] == "pass"


def test_scan_dead_command_reports_failed_handshake(capsys):
    # `true` exits immediately without speaking MCP: the scan still
    # runs, the handshake honestly fails, and dependent checks stand
    # down as not_run.
    exit_code = main(
        ["scan", "--format", "json", "--timeout", "2", "true"]
    )
    assert exit_code == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "complete"
    by_id = {check["id"]: check for check in report["checks"]}
    assert by_id["protocol.handshake"]["status"] == "fail"
    assert by_id["tools.listing"]["status"] == "not_run"


def test_scan_url_uses_sse(capsys):
    # The SSE transport is not implemented yet, so its report stays a
    # scaffold: real shape, no claimed results.
    exit_code = main(
        ["scan", "--format", "json", "--url", "https://example.com/mcp/sse"]
    )
    assert exit_code == 0
    report = json.loads(capsys.readouterr().out)
    assert report["target"]["transport"] == "sse"
    assert report["target"]["url"] == "https://example.com/mcp/sse"
    assert report["status"] == "scaffold"
    assert report["summary"]["not_run"] == report["summary"]["total"]
