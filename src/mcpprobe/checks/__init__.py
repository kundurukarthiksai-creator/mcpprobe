"""The MCPProbe check registry.

A *check* is an async function that takes a connected
:class:`~mcpprobe.client.ServerSession` and returns a
:class:`~mcpprobe.report.CheckResult`. Checks are grouped by category:

* ``protocol``  — handshake and capability negotiation
  (:mod:`mcpprobe.checks.protocol`)
* ``tools``     — tool listing sanity and schema validity
  (:mod:`mcpprobe.checks.tools`)
* ``errors``    — behaviour when the client sends malformed requests
  (:mod:`mcpprobe.checks.errors`)
* ``security``  — prompt-injection surface notes and, from Week 2, the
  adversarial probe pack (:mod:`mcpprobe.checks.security`)

Week 1 state: every check is registered with full documentation of what
it will verify, but returns ``not_run`` — the registry exists so the
report schema, CLI, and tests are real from day one, and so each check
can be implemented independently without touching the runner.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from ..client import ServerSession
from ..report import CheckResult
from . import errors, protocol, security, tools

CheckFn = Callable[[ServerSession], Awaitable[CheckResult]]

#: All registered checks, in report order.
ALL_CHECKS: list[CheckFn] = [
    protocol.check_handshake,
    protocol.check_capability_negotiation,
    tools.check_tool_listing,
    tools.check_tool_schema_validity,
    errors.check_malformed_call,
    errors.check_unknown_tool,
    security.check_injection_surface,
]

__all__ = ["ALL_CHECKS", "CheckFn", "errors", "protocol", "security", "tools"]
