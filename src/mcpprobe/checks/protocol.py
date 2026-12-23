"""Protocol conformance checks: handshake and capability negotiation.

These are the first checks MCPProbe runs, because everything else in the
report is meaningless if the server cannot complete a spec-conformant
``initialize`` exchange. Reference: the MCP specification's lifecycle and
capability-negotiation sections.
"""

from __future__ import annotations

from ..client import ServerSession
from ..report import CheckResult


async def check_handshake(session: ServerSession) -> CheckResult:
    """Verify the ``initialize`` handshake completes per the MCP spec.

    What it will verify:
      * the server answers ``initialize`` with a result (not an error),
      * the result carries a ``protocolVersion`` the client offered or a
        version the spec defines as compatible,
      * ``serverInfo`` (name and version) is present, and
      * the client can complete the exchange with the
        ``notifications/initialized`` notification without the server
        erroring or dropping the connection.

    Fails if the handshake times out, returns a JSON-RPC error, or omits
    required fields. Severity is ``high`` because a broken handshake means
    no conformant client can use the server at all.
    """
    return CheckResult(
        id="protocol.handshake",
        category="protocol",
        name="Initialize handshake",
        status="not_run",
        severity="high",
        detail="Not run yet: harness wiring lands in Week 1.",
    )


async def check_capability_negotiation(session: ServerSession) -> CheckResult:
    """Verify advertised capabilities match what the server actually serves.

    What it will verify:
      * if the server advertises ``tools``, ``tools/list`` succeeds;
      * if it advertises ``resources`` / ``prompts``, the corresponding
        list methods succeed;
      * the server does not serve methods for capabilities it did not
        advertise (advertising is a contract, in both directions).

    A mismatch is a ``warn``-level interop hazard rather than a hard
    failure: lenient clients tolerate it, strict clients may not.
    """
    return CheckResult(
        id="protocol.capabilities",
        category="protocol",
        name="Capability negotiation",
        status="not_run",
        severity="medium",
        detail="Not run yet: harness wiring lands in Week 1.",
    )
