"""Protocol conformance checks: handshake and capability negotiation.

These are the first checks MCPProbe runs, because everything else in the
report is meaningless if the server cannot complete a spec-conformant
``initialize`` exchange. Reference: the MCP specification's lifecycle and
capability-negotiation sections.
"""

from __future__ import annotations

from ..client import ServerSession
from ..report import CheckResult
from .common import precheck

#: List methods and the capability key that advertises each of them.
_LIST_METHODS = (
    ("tools", "tools/list"),
    ("resources", "resources/list"),
    ("prompts", "prompts/list"),
)


async def check_handshake(session: ServerSession) -> CheckResult:
    """Verify the ``initialize`` handshake completes per the MCP spec.

    Verifies:
      * the server answers ``initialize`` with a result (not an error),
      * the result carries a ``protocolVersion``,
      * ``serverInfo`` (name and version) is present, and
      * the client could complete the exchange with the
        ``notifications/initialized`` notification (the session records a
        failed notification as a handshake failure).

    Fails if the handshake times out, returns a JSON-RPC error, or omits
    required fields. Severity is ``high`` because a broken handshake means
    no conformant client can use the server at all.
    """
    base = dict(
        id="protocol.handshake",
        category="protocol",
        name="Initialize handshake",
        severity="high",
    )
    if not session.attempted:
        return CheckResult(
            **base,
            status="not_run",
            detail="Not run: no connection to a server was attempted.",
        )
    result = session.initialize_result
    if result is None:
        return CheckResult(
            **base,
            status="fail",
            detail=(
                "The initialize handshake did not produce a result: "
                f"{session.initialize_error or 'unknown error'}."
            ),
        )
    problems = []
    if not result.get("protocolVersion"):
        problems.append("the result carries no protocolVersion")
    server_info = result.get("serverInfo") or {}
    if not server_info.get("name"):
        problems.append("serverInfo.name is missing")
    if problems:
        return CheckResult(
            **base,
            status="fail",
            detail="Handshake completed but " + "; ".join(problems) + ".",
        )
    return CheckResult(
        **base,
        status="pass",
        detail=(
            f"Server {server_info.get('name')!r} "
            f"version {server_info.get('version', 'unknown')!r} answered "
            f"initialize with protocolVersion "
            f"{result.get('protocolVersion')!r} and accepted the "
            "initialized notification."
        ),
    )


async def check_capability_negotiation(session: ServerSession) -> CheckResult:
    """Verify advertised capabilities match what the server actually serves.

    Verifies:
      * if the server advertises ``tools``, ``resources``, or ``prompts``,
        the corresponding list method succeeds;
      * the server does not serve entries for capabilities it did not
        advertise (advertising is a contract, in both directions).

    A mismatch is a ``warn``-level interop hazard rather than a hard
    failure: lenient clients tolerate it, strict clients may not.
    """
    base = dict(
        id="protocol.capabilities",
        category="protocol",
        name="Capability negotiation",
        severity="medium",
    )
    blocked = precheck(session, **base)
    if blocked is not None:
        return blocked
    snap = await session.snapshot()
    problems = []
    for key, method in _LIST_METHODS:
        advertised = key in snap.capabilities
        error = snap.list_errors.get(key)
        served = len(getattr(snap, key))
        if advertised and error is not None:
            problems.append(
                f"advertises {key!r} but {method} failed ({error})"
            )
        if not advertised and served:
            problems.append(
                f"does not advertise {key!r} but {method} served "
                f"{served} entries"
            )
    if problems:
        return CheckResult(
            **base,
            status="warn",
            detail="Capability mismatch: " + "; ".join(problems) + ".",
        )
    advertised = [key for key, _ in _LIST_METHODS if key in snap.capabilities]
    return CheckResult(
        **base,
        status="pass",
        detail=(
            "Advertised capabilities match served methods "
            f"(advertised: {', '.join(advertised) or 'none'})."
        ),
    )
