"""Error-handling checks: how the server behaves when the client misbehaves.

Well-behaved servers answer malformed requests with structured JSON-RPC
errors. Misbehaving ones crash, hang, drop the connection, or — worst of
all — silently do something. These checks send deliberately broken
requests through the raw session API and grade the response.
"""

from __future__ import annotations

from ..client import ServerSession
from ..report import CheckResult


async def check_malformed_call(session: ServerSession) -> CheckResult:
    """Verify malformed tool calls produce errors, not crashes or silence.

    What it will verify, calling a real tool with:
      * arguments of the wrong JSON type (string where an object belongs),
      * required arguments missing entirely, and
      * an argument payload that is not valid JSON at the protocol layer.

    Each case must come back as a JSON-RPC error or a tool result marked
    ``isError``; the connection must still answer a subsequent well-formed
    request. A crash, hang, or silent success fails the check.
    """
    return CheckResult(
        id="errors.malformed_call",
        category="errors",
        name="Malformed call handling",
        status="not_run",
        severity="high",
        detail="Not run yet: harness wiring lands in Week 1.",
    )


async def check_unknown_tool(session: ServerSession) -> CheckResult:
    """Verify calling a nonexistent tool errors cleanly.

    What it will verify:
      * ``tools/call`` with a name the server never advertised returns a
        JSON-RPC error (ideally ``-32602`` / invalid params), and
      * the server stays responsive afterwards.

    This matters beyond tidiness: a server that guesses, substitutes a
    similarly named tool, or executes anything at all in response to an
    unknown name is a safety problem, not a style problem.
    """
    return CheckResult(
        id="errors.unknown_tool",
        category="errors",
        name="Unknown tool handling",
        status="not_run",
        severity="medium",
        detail="Not run yet: harness wiring lands in Week 1.",
    )
