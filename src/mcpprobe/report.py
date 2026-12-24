"""The MCPProbe report card: data model, JSON schema, and text rendering.

A report is a plain JSON-serialisable dict with this shape::

    {
        "tool":        {"name": "mcpprobe", "version": "0.1.0"},
        "target":      {"transport": "stdio" | "sse",
                        "command": ["npx", "..."] | null,
                        "url": "https://..." | null},
        "generated_at": "2026-01-05T12:00:00Z",          # ISO 8601, UTC
        "status":      "scaffold" | "complete",
        "summary":     {"total": int, "pass": int, "fail": int,
                        "warn": int, "not_run": int},
        "checks": [
            {"id": "protocol.handshake", "category": "protocol",
             "name": "Initialize handshake",
             "status": "pass" | "fail" | "warn" | "not_run",
             "severity": "info" | "low" | "medium" | "high",
             "detail": "human-readable explanation"},
            ...
        ],
    }

``status: "scaffold"`` means the harness did not actually connect to the
server (for example an SSE target, whose transport is not implemented
yet): every check is reported as ``not_run`` so the report shape is real
but no result is claimed. A report only earns ``status: "complete"`` once
the client harness in :mod:`mcpprobe.client` has run the checks for
real, which the stdio transport does as of Week 2.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

from . import __version__

#: Every value a check's ``status`` field may take.
CHECK_STATUSES = ("pass", "fail", "warn", "not_run")

#: Every value a check's ``severity`` field may take.
SEVERITIES = ("info", "low", "medium", "high")


@dataclass
class CheckResult:
    """One row of the report card."""

    id: str
    category: str
    name: str
    status: str = "not_run"
    severity: str = "info"
    detail: str = ""

    def __post_init__(self) -> None:
        if self.status not in CHECK_STATUSES:
            raise ValueError(f"invalid check status: {self.status!r}")
        if self.severity not in SEVERITIES:
            raise ValueError(f"invalid severity: {self.severity!r}")


@dataclass
class Target:
    """How to reach the server under test."""

    transport: str = "stdio"  # "stdio" | "sse"
    command: list[str] | None = None
    url: str | None = None


@dataclass
class Report:
    """A full report card for one target."""

    target: Target
    checks: list[CheckResult] = field(default_factory=list)
    status: str = "scaffold"
    generated_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc)
        .strftime("%Y-%m-%dT%H:%M:%SZ")
    )

    def summary(self) -> dict[str, int]:
        counts = {status: 0 for status in CHECK_STATUSES}
        for check in self.checks:
            counts[check.status] += 1
        return {"total": len(self.checks), **counts}

    def to_dict(self) -> dict:
        return {
            "tool": {"name": "mcpprobe", "version": __version__},
            "target": asdict(self.target),
            "generated_at": self.generated_at,
            "status": self.status,
            "summary": self.summary(),
            "checks": [asdict(check) for check in self.checks],
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

    def to_text(self) -> str:
        """Render the report card as plain text for a terminal."""
        target = self.target
        if target.transport == "sse":
            target_line = target.url or "(no url)"
        else:
            target_line = " ".join(target.command or []) or "(no command)"
        summary = self.summary()
        lines = [
            "MCPProbe report card",
            "=" * 60,
            f"Target:  {target_line}  [{target.transport}]",
            f"Status:  {self.status}",
            f"Checks:  {summary['total']} total, {summary['pass']} pass, "
            f"{summary['fail']} fail, {summary['warn']} warn, "
            f"{summary['not_run']} not run",
            "-" * 60,
        ]
        for check in self.checks:
            lines.append(
                f"[{check.status:<7}] {check.id} ({check.severity})"
            )
            lines.append(f"          {check.name}: {check.detail}")
        lines.append("=" * 60)
        return "\n".join(lines)
