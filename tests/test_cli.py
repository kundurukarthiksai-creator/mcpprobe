"""Tests for the MCPProbe command-line interface."""

import json

import pytest

from mcpprobe.cli import build_parser, main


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


def test_scan_stdio_placeholder_report(capsys):
    exit_code = main(["scan", "echo", "hello"])
    assert exit_code == 0
    out = capsys.readouterr().out
    assert "MCPProbe report card" in out
    assert "echo hello" in out
    assert "scaffold" in out


def test_scan_json_placeholder_report(capsys):
    exit_code = main(
        ["scan", "--format", "json", "npx", "-y", "some-server", "/tmp"]
    )
    assert exit_code == 0
    report = json.loads(capsys.readouterr().out)
    assert report["target"]["transport"] == "stdio"
    assert report["target"]["command"] == ["npx", "-y", "some-server", "/tmp"]
    assert report["status"] == "scaffold"
    assert report["summary"]["total"] == len(report["checks"])
    assert report["summary"]["not_run"] == report["summary"]["total"]


def test_scan_url_uses_sse(capsys):
    exit_code = main(
        ["scan", "--format", "json", "--url", "https://example.com/mcp/sse"]
    )
    assert exit_code == 0
    report = json.loads(capsys.readouterr().out)
    assert report["target"]["transport"] == "sse"
    assert report["target"]["url"] == "https://example.com/mcp/sse"
