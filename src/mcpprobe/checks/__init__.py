"""The MCPProbe check registry.

A *check* is an async function that takes a
:class:`~mcpprobe.client.ServerSession` and returns a
:class:`~mcpprobe.report.CheckResult`. Checks are grouped by category:

* ``protocol``  — handshake and capability negotiation
  (:mod:`mcpprobe.checks.protocol`)
* ``tools``     — tool listing sanity and schema validity
  (:mod:`mcpprobe.checks.tools`)
* ``errors``    — behaviour when the client sends malformed requests
  (:mod:`mcpprobe.checks.errors`)
* ``security``  — the Week 2 probe pack: description poisoning,
  instruction-like tool outputs, oversized outputs, mutating reads,
  and remote-auth notes (:mod:`mcpprobe.checks.security`)

Week 2 state: every check is implemented and runs against a live
session. A check returns ``not_run`` only when the scan genuinely could
not reach that check: no connection attempted, or the server never
completed the handshake.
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
    security.check_description_poisoning,
    security.check_output_injection,
    security.check_output_bounds,
    security.check_read_tool_mutation,
    security.check_remote_auth,
]

__all__ = ["ALL_CHECKS", "CheckFn", "errors", "protocol", "security", "tools"]
