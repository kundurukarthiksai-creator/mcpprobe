"""Tests for the report schema and the check registry."""

import asyncio

import pytest

from mcpprobe.checks import ALL_CHECKS
from mcpprobe.client import ServerSession
from mcpprobe.report import (
    CHECK_STATUSES,
    SEVERITIES,
    CheckResult,
    Report,
    Target,
)

EXPECTED_CHECK_IDS = {
    "protocol.handshake",
    "protocol.capabilities",
    "tools.listing",
    "tools.schema_validity",
    "errors.malformed_call",
    "errors.unknown_tool",
    "security.description_poisoning",
    "security.output_injection",
    "security.output_bounds",
    "security.read_tool_mutation",
    "security.remote_auth",
}

EXPECTED_CATEGORIES = {"protocol", "tools", "errors", "security"}


def run_all_checks() -> list[CheckResult]:
    session = ServerSession(Target(transport="stdio", command=["true"]))

    async def collect():
        return [await check(session) for check in ALL_CHECKS]

    return asyncio.run(collect())


def test_registry_covers_expected_checks():
    results = run_all_checks()
    assert {result.id for result in results} == EXPECTED_CHECK_IDS
    assert {result.category for result in results} == EXPECTED_CATEGORIES


def test_registry_results_are_well_formed():
    for result in run_all_checks():
        assert result.status in CHECK_STATUSES
        assert result.severity in SEVERITIES
        assert result.name
        assert result.detail
        # Honesty rule: against a session that never connected, nothing
        # claims a result it did not earn.
        assert result.status == "not_run"


def test_check_result_rejects_invalid_status():
    with pytest.raises(ValueError):
        CheckResult(id="x.y", category="x", name="X", status="passed")


def test_check_result_rejects_invalid_severity():
    with pytest.raises(ValueError):
        CheckResult(id="x.y", category="x", name="X", severity="critical")


def test_report_schema_shape():
    report = Report(
        target=Target(transport="stdio", command=["echo", "hi"]),
        checks=run_all_checks(),
    )
    data = report.to_dict()
    assert set(data) == {
        "tool",
        "target",
        "generated_at",
        "status",
        "summary",
        "checks",
    }
    assert data["tool"] == {"name": "mcpprobe", "version": "0.1.0"}
    assert data["target"] == {
        "transport": "stdio",
        "command": ["echo", "hi"],
        "url": None,
    }
    assert data["status"] == "scaffold"
    for check in data["checks"]:
        assert set(check) == {
            "id",
            "category",
            "name",
            "status",
            "severity",
            "detail",
        }


def test_report_summary_counts_match_checks():
    checks = run_all_checks()
    report = Report(target=Target(), checks=checks)
    summary = report.summary()
    assert summary["total"] == len(checks)
    assert (
        summary["pass"] + summary["fail"] + summary["warn"] + summary["not_run"]
        == summary["total"]
    )


def test_report_json_round_trip():
    import json

    report = Report(target=Target(), checks=run_all_checks())
    parsed = json.loads(report.to_json())
    assert parsed == report.to_dict()
