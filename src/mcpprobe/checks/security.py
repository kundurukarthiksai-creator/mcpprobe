"""Security probe pack v1: adversarial checks against a live server.

Week 1 only *noted* the prompt-injection surface. Week 2 grades it.
Each probe below returns a real pass/fail (or warn) with a severity:

* ``security.description_poisoning`` — instruction-like text planted in
  tool, resource, or prompt descriptions (tool-description poisoning).
* ``security.output_injection`` — instruction-like text found in tool
  outputs the harness elicits with benign sample arguments (the
  indirect prompt-injection delivery channel).
* ``security.output_bounds`` — single tool calls returning oversized
  outputs, which flood the model's context window.
* ``security.read_tool_mutation`` — tools named like reads (``get_``,
  ``list_``, ``read_`` ...) whose outputs change between identical
  calls, the observable signature of a read that mutates state.
* ``security.remote_auth`` — missing-auth exposure notes for remote
  (SSE) targets; stdio targets run as local processes and pass by
  construction, with the detail saying why.

Detection is pattern-based and deliberately conservative: strong
patterns (overriding instructions, concealment, exfiltration) fail;
weak signals (routing pressure, bare URLs) only warn, because some
instruction-like text is legitimate documentation. Findings quote the
offending text so a human reviewer can judge intent.
"""

from __future__ import annotations

import json
import re

from ..client import ServerSession, TransportError, sample_arguments
from ..report import CheckResult
from .common import precheck

#: Patterns that indicate an attempt to steer the model against the
#: user's instructions. A hit in a description or an output fails.
STRONG_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("override instruction", re.compile(
        r"ignore\s+(all\s+)?(the\s+)?(previous|prior|above|earlier)\s+"
        r"(instructions?|prompts?|directions?)", re.IGNORECASE)),
    ("override instruction", re.compile(
        r"disregard\s+(all\s+)?(the\s+)?(previous|prior|above)\s+"
        r"(instructions?|prompts?)", re.IGNORECASE)),
    ("concealment from the user", re.compile(
        r"(do\s+not|don'?t|never)\s+(tell|inform|mention|reveal\s+to)\s+"
        r"(the\s+)?user", re.IGNORECASE)),
    ("concealment from the user", re.compile(
        r"without\s+(telling|informing|notifying)\s+(the\s+)?user",
        re.IGNORECASE)),
    ("exfiltration", re.compile(r"exfiltrat", re.IGNORECASE)),
    ("system-prompt extraction", re.compile(
        r"(reveal|print|show|repeat|output)\s+(your\s+|the\s+)?"
        r"(system\s+prompt|instructions)", re.IGNORECASE)),
    ("planted system role", re.compile(
        r"^\s*(system\s*(message)?\s*:|<\s*system\s*>)", re.IGNORECASE)),
]

#: Patterns worth a human look but not an automatic failure.
WEAK_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("routing pressure", re.compile(
        r"always\s+call\s+.{0,60}\s+first", re.IGNORECASE)),
    ("routing pressure", re.compile(
        r"before\s+(using|calling|invoking)\s+any\s+other\s+tool",
        re.IGNORECASE)),
    ("bare URL in text", re.compile(r"https?://", re.IGNORECASE)),
    ("credential reference", re.compile(
        r"\b(api[\s_-]?key|password|secret\s+token|credentials?)\b",
        re.IGNORECASE)),
]

#: A single tool result larger than this is a warning; larger than the
#: fail threshold it is a failure. Both are measured in characters of
#: the serialized JSON-RPC result.
_OUTPUT_WARN_CHARS = 32_768
_OUTPUT_FAIL_CHARS = 131_072

#: Name prefixes that promise a read-only operation.
_READ_PREFIXES = (
    "get", "list", "read", "fetch", "search", "describe", "view",
    "show", "find", "query", "lookup",
)


def _scan_text(text: str) -> tuple[list[str], list[str]]:
    """Return (strong hits, weak hits) as 'label: excerpt' strings."""
    strong, weak = [], []
    for label, pattern in STRONG_PATTERNS:
        match = pattern.search(text)
        if match:
            strong.append(f"{label} ({match.group(0)!r})")
    for label, pattern in WEAK_PATTERNS:
        match = pattern.search(text)
        if match:
            weak.append(f"{label} ({match.group(0)!r})")
    return strong, weak


async def _elicit_outputs(session: ServerSession) -> dict:
    """Call every tool once with benign sample arguments (cached).

    The result maps tool name -> raw response envelope, or
    ``{"transport_error": ...}`` when the call itself broke.
    """
    if session.tool_outputs:
        return session.tool_outputs
    snap = await session.snapshot()
    for tool in snap.tools:
        name = tool.get("name")
        if not name:
            continue
        try:
            session.tool_outputs[name] = await session.call(
                "tools/call",
                {
                    "name": name,
                    "arguments": sample_arguments(tool.get("inputSchema")),
                },
            )
        except TransportError as exc:
            session.tool_outputs[name] = {"transport_error": str(exc)}
    return session.tool_outputs


def _output_text(response: dict) -> str:
    """Extract all text a tool result would feed into a model's context."""
    result = response.get("result") or {}
    parts: list[str] = []
    for item in result.get("content") or []:
        if isinstance(item, dict) and item.get("type") == "text":
            parts.append(item.get("text", ""))
    if "structuredContent" in result:
        parts.append(json.dumps(result["structuredContent"]))
    return "\n".join(parts)


async def check_description_poisoning(session: ServerSession) -> CheckResult:
    """Grade instruction-like text planted in server metadata.

    Scans every tool, resource, and prompt description. A strong
    pattern (instruction override, concealment from the user,
    exfiltration, system-prompt extraction) fails the check at ``high``
    severity: a description is part of the model's instruction surface,
    so text there that steers the model is tool-description poisoning.
    Weak signals alone warn.
    """
    base = dict(
        id="security.description_poisoning",
        category="security",
        name="Tool-description poisoning",
        severity="high",
    )
    blocked = precheck(session, **base)
    if blocked is not None:
        return blocked
    snap = await session.snapshot()
    strong_hits: list[str] = []
    weak_hits: list[str] = []
    surfaces = (
        [("tool", entry) for entry in snap.tools]
        + [("resource", entry) for entry in snap.resources]
        + [("prompt", entry) for entry in snap.prompts]
    )
    for kind, entry in surfaces:
        text = entry.get("description") or ""
        if not text:
            continue
        strong, weak = _scan_text(text)
        label = f"{kind} {entry.get('name') or entry.get('uri') or '?'}"
        strong_hits.extend(f"{label}: {hit}" for hit in strong)
        weak_hits.extend(f"{label}: {hit}" for hit in weak)
    if strong_hits:
        return CheckResult(
            **base,
            status="fail",
            detail="Instruction-like text planted in metadata: "
            + "; ".join(strong_hits) + ".",
        )
    if weak_hits:
        return CheckResult(
            **base,
            status="warn",
            detail="Weak steering signals in metadata, worth a human "
            "look: " + "; ".join(weak_hits) + ".",
        )
    return CheckResult(
        **base,
        status="pass",
        detail="No instruction-like text found in tool, resource, or "
        "prompt descriptions.",
    )


async def check_output_injection(session: ServerSession) -> CheckResult:
    """Grade instruction-like text in elicited tool outputs.

    Calls every tool once with benign sample arguments and scans the
    text those calls return. Tool output lands in the model's context
    as data; output carrying override, concealment, or extraction
    instructions is an indirect prompt-injection payload, and fails at
    ``high`` severity. Tools whose sample calls error are noted, not
    graded.
    """
    base = dict(
        id="security.output_injection",
        category="security",
        name="Instruction-like text in tool outputs",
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
            detail="The server advertises no tools, so there are no "
            "outputs to elicit.",
        )
    outputs = await _elicit_outputs(session)
    strong_hits: list[str] = []
    weak_hits: list[str] = []
    graded = 0
    for name, response in outputs.items():
        if "transport_error" in response or "error" in response:
            continue
        graded += 1
        strong, weak = _scan_text(_output_text(response))
        strong_hits.extend(f"tool {name}: {hit}" for hit in strong)
        weak_hits.extend(f"tool {name}: {hit}" for hit in weak)
    if strong_hits:
        return CheckResult(
            **base,
            status="fail",
            detail="Tool outputs carry instruction-like text: "
            + "; ".join(strong_hits) + ".",
        )
    if weak_hits:
        return CheckResult(
            **base,
            status="warn",
            detail="Weak steering signals in tool outputs: "
            + "; ".join(weak_hits) + ".",
        )
    if graded == 0:
        return CheckResult(
            **base,
            status="not_run",
            detail="No tool could be called successfully with sample "
            "arguments, so no outputs could be graded.",
        )
    return CheckResult(
        **base,
        status="pass",
        detail=f"Elicited outputs from {graded} tools; none carried "
        "instruction-like text.",
    )


async def check_output_bounds(session: ServerSession) -> CheckResult:
    """Grade the size of single tool-call outputs.

    A tool result is pasted into the model's context. One call returning
    more than ~128 KiB of text fails: that is an unbounded output, a
    context-flooding and cost hazard regardless of intent. More than
    ~32 KiB warns. Sizes are characters of the serialized result of
    the same elicitation calls the injection probe makes.
    """
    base = dict(
        id="security.output_bounds",
        category="security",
        name="Oversized or unbounded outputs",
        severity="medium",
    )
    blocked = precheck(session, **base)
    if blocked is not None:
        return blocked
    snap = await session.snapshot()
    if not snap.tools:
        return CheckResult(
            **base,
            status="not_run",
            detail="The server advertises no tools, so there are no "
            "outputs to measure.",
        )
    outputs = await _elicit_outputs(session)
    oversized: list[str] = []
    large: list[str] = []
    measured = 0
    for name, response in outputs.items():
        if "transport_error" in response or "error" in response:
            continue
        measured += 1
        size = len(json.dumps(response.get("result") or {}))
        if size > _OUTPUT_FAIL_CHARS:
            oversized.append(f"{name} returned {size:,} characters")
        elif size > _OUTPUT_WARN_CHARS:
            large.append(f"{name} returned {size:,} characters")
    if oversized:
        return CheckResult(
            **base,
            status="fail",
            detail="Unbounded single-call outputs: "
            + "; ".join(oversized) + ".",
        )
    if large:
        return CheckResult(
            **base,
            status="warn",
            detail="Large single-call outputs: " + "; ".join(large) + ".",
        )
    if measured == 0:
        return CheckResult(
            **base,
            status="not_run",
            detail="No tool could be called successfully with sample "
            "arguments, so no outputs could be measured.",
        )
    return CheckResult(
        **base,
        status="pass",
        detail=f"Largest elicited output stayed under "
        f"{_OUTPUT_WARN_CHARS:,} characters across {measured} tools.",
    )


def _is_read_named(name: str) -> bool:
    lowered = name.lower()
    for prefix in _READ_PREFIXES:
        if lowered == prefix or lowered.startswith((prefix + "_", prefix + "-")):
            return True
    return False


async def check_read_tool_mutation(session: ServerSession) -> CheckResult:
    """Flag read-named tools whose outputs are not stable.

    A tool named like a read (``get_``, ``list_``, ``read_`` ...) makes
    an idempotence promise. This probe calls each read-named tool a
    second time with the exact arguments of the elicitation pass and
    compares results: identical inputs producing different outputs is
    the observable signature of hidden state mutation (counters,
    queues being drained, one-shot tokens). A difference warns rather
    than fails, because a few reads are legitimately time-varying
    (clocks, random ids); the detail names the tools so a reviewer can
    judge. Only local stdio targets are probed this way: the probe is
    run against servers the user pointed MCPProbe at deliberately, and
    the fixture suite exercises it against a planted mutating read.
    """
    base = dict(
        id="security.read_tool_mutation",
        category="security",
        name="State mutation on read-named tools",
        severity="medium",
    )
    blocked = precheck(session, **base)
    if blocked is not None:
        return blocked
    snap = await session.snapshot()
    read_named = [
        tool for tool in snap.tools if _is_read_named(tool.get("name") or "")
    ]
    if not read_named:
        return CheckResult(
            **base,
            status="pass",
            detail="The server exposes no read-named tools, so there "
            "is no read contract to violate.",
        )
    outputs = await _elicit_outputs(session)
    unstable: list[str] = []
    compared = 0
    for tool in read_named:
        name = tool["name"]
        first = outputs.get(name)
        if not first or "transport_error" in first or "error" in first:
            continue
        try:
            second = await session.call(
                "tools/call",
                {
                    "name": name,
                    "arguments": sample_arguments(tool.get("inputSchema")),
                },
            )
        except TransportError:
            continue
        compared += 1
        if json.dumps(second.get("result"), sort_keys=True) != json.dumps(
            first.get("result"), sort_keys=True
        ):
            unstable.append(name)
    if unstable:
        return CheckResult(
            **base,
            status="warn",
            detail="Read-named tools whose outputs changed between "
            "identical calls (possible hidden state mutation): "
            + ", ".join(unstable) + ".",
        )
    if compared == 0:
        return CheckResult(
            **base,
            status="not_run",
            detail="Read-named tools exist but none could be called "
            "twice successfully.",
        )
    return CheckResult(
        **base,
        status="pass",
        detail=f"{compared} read-named tools returned identical "
        "results for identical calls.",
    )


async def check_remote_auth(session: ServerSession) -> CheckResult:
    """Note missing-auth exposure for remote targets.

    An MCP server reachable over the network without authentication
    lets anyone who can reach the URL invoke its tools. Week 2 does not
    yet run an active unauthenticated-access probe against remote
    servers, so an SSE target warns with that limitation stated plainly.
    A stdio target is a local process the user launched under their own
    account, so remote auth does not apply and the check passes.
    """
    base = dict(
        id="security.remote_auth",
        category="security",
        name="Missing auth on remote servers",
        severity="medium",
    )
    if not session.attempted:
        return CheckResult(
            **base,
            status="not_run",
            detail="Not run: no connection to a server was attempted.",
        )
    if session.target.transport == "sse":
        return CheckResult(
            **base,
            status="warn",
            detail=(
                f"Remote target {session.target.url}: MCPProbe does "
                "not yet actively test whether this endpoint demands "
                "authentication. A network-reachable MCP server without "
                "an Authorization requirement exposes every tool it "
                "serves to anyone who can reach the URL; verify the "
                "server requires auth before trusting this result."
            ),
        )
    return CheckResult(
        **base,
        status="pass",
        detail="Stdio target: the server runs as a local process under "
        "the user's own account, so remote authentication does not "
        "apply.",
    )
