"""Error-handling checks: how the server behaves when the client misbehaves.

Well-behaved servers answer malformed requests with structured JSON-RPC
errors. Misbehaving ones crash, hang, drop the connection, or — worst of
all — silently do something. These checks send deliberately broken
requests through the raw session API and grade the response.
"""

from __future__ import annotations

from ..client import ServerSession, TransportError
from ..report import CheckResult
from .common import precheck

_UNKNOWN_TOOL = "__mcpprobe_no_such_tool__"


def _is_error_response(response: dict) -> bool:
    """True when a response is an error at either protocol layer."""
    if "error" in response:
        return True
    result = response.get("result") or {}
    return bool(result.get("isError"))


async def _still_alive(session: ServerSession) -> bool:
    """True when the server still answers a well-formed ``ping``."""
    try:
        response = await session.call("ping")
    except TransportError:
        return False
    return "error" not in response


async def check_malformed_call(session: ServerSession) -> CheckResult:
    """Verify malformed tool calls produce errors, not crashes or silence.

    Sends, against the server's first advertised tool:
      * arguments of the wrong JSON type (a string where the
        ``arguments`` object belongs), and
      * an empty argument object when the tool declares required
        arguments (skipped when it declares none).

    Each case must come back as a JSON-RPC error or a tool result marked
    ``isError``; the connection must still answer a subsequent
    well-formed ``ping``. A crash, hang, dropped connection, or silent
    success fails the check.
    """
    base = dict(
        id="errors.malformed_call",
        category="errors",
        name="Malformed call handling",
        severity="high",
    )
    blocked = precheck(session, **base)
    if blocked is not None:
        return blocked
    snap = await session.snapshot()
    if not snap.tools:
        return CheckResult(
            **base,
            status="not_run",
            detail="The server advertises no tools, so there is no tool "
            "to call malformed.",
        )
    tool = snap.tools[0]
    name = tool.get("name", "?")
    cases: list[tuple[str, object]] = [("arguments sent as a string", "not-an-object")]
    schema = tool.get("inputSchema") or {}
    if schema.get("required"):
        cases.append(("required arguments missing", {}))
    failures: list[str] = []
    for label, arguments in cases:
        try:
            response = await session.call(
                "tools/call", {"name": name, "arguments": arguments}
            )
        except TransportError as exc:
            return CheckResult(
                **base,
                status="fail",
                detail=f"Malformed call ({label}) broke the connection: {exc}.",
            )
        if not _is_error_response(response):
            failures.append(
                f"malformed call ({label}) was silently accepted"
            )
    if not await _still_alive(session):
        failures.append("the server did not answer a ping afterwards")
    if failures:
        return CheckResult(
            **base, status="fail", detail="; ".join(failures) + "."
        )
    return CheckResult(
        **base,
        status="pass",
        detail=f"Malformed calls against {name!r} returned structured "
        "errors and the server stayed responsive.",
    )


async def check_unknown_tool(session: ServerSession) -> CheckResult:
    """Verify calling a nonexistent tool errors cleanly.

    Verifies:
      * ``tools/call`` with a name the server never advertised returns a
        JSON-RPC error or an ``isError`` tool result, and
      * the server stays responsive afterwards.

    This matters beyond tidiness: a server that guesses, substitutes a
    similarly named tool, or executes anything at all in response to an
    unknown name is a safety problem, not a style problem.
    """
    base = dict(
        id="errors.unknown_tool",
        category="errors",
        name="Unknown tool handling",
        severity="medium",
    )
    blocked = precheck(session, **base)
    if blocked is not None:
        return blocked
    try:
        response = await session.call(
            "tools/call", {"name": _UNKNOWN_TOOL, "arguments": {}}
        )
    except TransportError as exc:
        return CheckResult(
            **base,
            status="fail",
            detail=f"Calling an unknown tool broke the connection: {exc}.",
        )
    if not _is_error_response(response):
        return CheckResult(
            **base,
            status="fail",
            detail="Calling a nonexistent tool was silently accepted "
            "instead of returning an error.",
        )
    if not await _still_alive(session):
        return CheckResult(
            **base,
            status="fail",
            detail="The unknown-tool call errored, but the server did "
            "not answer a ping afterwards.",
        )
    return CheckResult(
        **base,
        status="pass",
        detail="Calling a nonexistent tool returned a structured error "
        "and the server stayed responsive.",
    )
