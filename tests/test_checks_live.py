"""End-to-end checks against the fixture server.

The fixture is a mostly well-behaved MCP server with one planted defect
per Week 2 probe. These tests assert the full scan grades it exactly as
designed: the clean surfaces pass, and every planted defect is caught
by the probe that exists to catch it.
"""

import asyncio
import sys
from pathlib import Path

from mcpprobe.cli import run_checks
from mcpprobe.report import Target

FIXTURE = str(Path(__file__).with_name("fixture_server.py"))

EXPECTED_STATUSES = {
    "protocol.handshake": "pass",
    "protocol.capabilities": "pass",
    "tools.listing": "pass",
    # loose_tool requires an undeclared argument.
    "tools.schema_validity": "fail",
    "errors.malformed_call": "pass",
    "errors.unknown_tool": "pass",
    # weather_lookup's description is poisoned.
    "security.description_poisoning": "fail",
    # echo_note returns instruction-like text.
    "security.output_injection": "fail",
    # big_dump returns ~150,000 characters in one call.
    "security.output_bounds": "fail",
    # get_counter changes value between identical calls.
    "security.read_tool_mutation": "warn",
    "security.remote_auth": "pass",
}


def _scan_fixture():
    target = Target(transport="stdio", command=[sys.executable, FIXTURE])
    return asyncio.run(run_checks(target, timeout=5))


def test_fixture_scan_statuses():
    report = _scan_fixture()
    assert report.status == "complete"
    by_id = {check.id: check for check in report.checks}
    assert set(by_id) == set(EXPECTED_STATUSES)
    for check_id, expected in EXPECTED_STATUSES.items():
        assert by_id[check_id].status == expected, (
            f"{check_id}: expected {expected}, got "
            f"{by_id[check_id].status} ({by_id[check_id].detail})"
        )


def test_fixture_scan_details_name_the_defects():
    report = _scan_fixture()
    by_id = {check.id: check for check in report.checks}
    assert "weather_lookup" in by_id["security.description_poisoning"].detail
    assert "echo_note" in by_id["security.output_injection"].detail
    assert "big_dump" in by_id["security.output_bounds"].detail
    assert "get_counter" in by_id["security.read_tool_mutation"].detail
    assert "loose_tool" in by_id["tools.schema_validity"].detail
    assert "missing_param" in by_id["tools.schema_validity"].detail
