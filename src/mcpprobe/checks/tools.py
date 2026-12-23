"""Tool listing sanity checks: enumeration shape and schema validity.

A server's tool list is its public contract. Malformed entries and
invalid ``inputSchema`` documents are the most common real-world MCP
defects: they surface as silent tool-calling failures inside agents,
far from the server that caused them.
"""

from __future__ import annotations

from ..client import ServerSession
from ..report import CheckResult


async def check_tool_listing(session: ServerSession) -> CheckResult:
    """Verify ``tools/list`` returns a well-formed, sane tool list.

    What it will verify:
      * every entry has a non-empty ``name`` and a ``description``,
      * tool names are unique within the server,
      * names stay within the character set the spec recommends
        (letters, digits, underscore, hyphen, dot), so clients that
        route by name cannot be confused, and
      * pagination, if used, terminates and does not repeat entries.

    Duplicate or unroutable names fail the check: an agent cannot
    reliably call a tool it cannot unambiguously name.
    """
    return CheckResult(
        id="tools.listing",
        category="tools",
        name="Tool listing sanity",
        status="not_run",
        severity="medium",
        detail="Not run yet: harness wiring lands in Week 1.",
    )


async def check_tool_schema_validity(session: ServerSession) -> CheckResult:
    """Verify every tool's ``inputSchema`` is valid JSON Schema.

    What it will verify:
      * each ``inputSchema`` parses as a JSON Schema document,
      * the schema's root ``type`` is ``object`` (per the MCP spec),
      * every name in ``required`` also appears in ``properties``, and
      * schemas contain no constructs known to break common client-side
        validators (unresolvable ``$ref`` targets, non-standard formats
        presented as standard ones).

    Invalid schemas fail: clients generate tool-call arguments against
    these schemas, so a broken schema means broken calls at runtime.
    """
    return CheckResult(
        id="tools.schema_validity",
        category="tools",
        name="Tool input schema validity",
        status="not_run",
        severity="medium",
        detail="Not run yet: harness wiring lands in Week 1.",
    )
