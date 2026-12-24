"""Tool listing sanity checks: enumeration shape and schema validity.

A server's tool list is its public contract. Malformed entries and
invalid ``inputSchema`` documents are the most common real-world MCP
defects: they surface as silent tool-calling failures inside agents,
far from the server that caused them.
"""

from __future__ import annotations

import re

from ..client import ServerSession
from ..report import CheckResult
from .common import precheck

#: Character set the MCP spec recommends for tool names (1-128 chars of
#: letters, digits, underscore, hyphen, dot).
_NAME_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,128}$")


async def check_tool_listing(session: ServerSession) -> CheckResult:
    """Verify ``tools/list`` returns a well-formed, sane tool list.

    Verifies:
      * every entry has a non-empty ``name`` and a ``description``,
      * tool names are unique within the server,
      * names stay within the character set the spec recommends
        (letters, digits, underscore, hyphen, dot), so clients that
        route by name cannot be confused, and
      * pagination, if used, terminates and does not repeat entries
        (the harness follows cursors with a hard page cap and records a
        list error if pagination never ends).

    Duplicate or unroutable names fail the check: an agent cannot
    reliably call a tool it cannot unambiguously name. A missing
    description is a warning: the tool still routes, but the model
    choosing tools has nothing to choose by.
    """
    base = dict(
        id="tools.listing",
        category="tools",
        name="Tool listing sanity",
        severity="medium",
    )
    blocked = precheck(session, **base)
    if blocked is not None:
        return blocked
    snap = await session.snapshot()
    if "tools" in snap.list_errors:
        return CheckResult(
            **base,
            status="fail",
            detail=f"tools/list failed: {snap.list_errors['tools']}.",
        )
    if not snap.tools:
        return CheckResult(
            **base,
            status="not_run",
            detail="The server advertises no tools, so there is no tool "
            "listing to grade.",
        )
    problems: list[str] = []
    warnings: list[str] = []
    seen: set[str] = set()
    for entry in snap.tools:
        name = entry.get("name")
        if not name or not isinstance(name, str):
            problems.append("a tool entry has no usable name")
            continue
        if name in seen:
            problems.append(f"tool name {name!r} appears more than once")
        seen.add(name)
        if not _NAME_RE.match(name):
            problems.append(
                f"tool name {name!r} uses characters outside the "
                "spec-recommended set or exceeds 128 characters"
            )
        if not entry.get("description"):
            warnings.append(f"tool {name!r} has no description")
    if problems:
        return CheckResult(
            **base, status="fail", detail="; ".join(problems) + "."
        )
    if warnings:
        return CheckResult(
            **base, status="warn", detail="; ".join(warnings) + "."
        )
    return CheckResult(
        **base,
        status="pass",
        detail=f"{len(snap.tools)} tools listed, all with unique "
        "spec-conformant names and descriptions.",
    )


def _resolve_pointer(document: dict, ref: str) -> bool:
    """Return True if a local JSON pointer (``#/a/b``) resolves."""
    if ref == "#":
        return True
    if not ref.startswith("#/"):
        return False
    node = document
    for raw in ref[2:].split("/"):
        key = raw.replace("~1", "/").replace("~0", "~")
        if not isinstance(node, dict) or key not in node:
            return False
        node = node[key]
    return True


def _collect_refs(node, refs: list[str]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "$ref" and isinstance(value, str):
                refs.append(value)
            else:
                _collect_refs(value, refs)
    elif isinstance(node, list):
        for item in node:
            _collect_refs(item, refs)


def _schema_problems(name: str, schema) -> tuple[list[str], list[str]]:
    """Grade one tool's ``inputSchema``; returns (problems, warnings)."""
    problems: list[str] = []
    warnings: list[str] = []
    if not isinstance(schema, dict):
        return [f"tool {name!r} has no inputSchema object"], warnings
    root_type = schema.get("type")
    if root_type is None:
        warnings.append(f"tool {name!r} schema declares no root type")
    elif root_type != "object":
        problems.append(
            f"tool {name!r} schema root type is {root_type!r}, "
            "not 'object' as the MCP spec requires"
        )
    properties = schema.get("properties") or {}
    if not isinstance(properties, dict):
        problems.append(f"tool {name!r} schema properties is not an object")
        properties = {}
    for prop_name, prop_schema in properties.items():
        if not isinstance(prop_schema, dict):
            problems.append(
                f"tool {name!r} property {prop_name!r} is not a schema object"
            )
    required = schema.get("required") or []
    if not isinstance(required, list) or not all(
        isinstance(item, str) for item in required
    ):
        problems.append(f"tool {name!r} schema required is not a list of names")
    else:
        for item in required:
            if item not in properties:
                problems.append(
                    f"tool {name!r} requires {item!r} but does not "
                    "declare it in properties"
                )
    refs: list[str] = []
    _collect_refs(schema, refs)
    for ref in refs:
        if not ref.startswith("#"):
            problems.append(
                f"tool {name!r} schema has a non-local $ref {ref!r} "
                "that clients cannot resolve from the schema alone"
            )
        elif not _resolve_pointer(schema, ref):
            problems.append(
                f"tool {name!r} schema $ref {ref!r} does not resolve "
                "within the schema"
            )
    return problems, warnings


async def check_tool_schema_validity(session: ServerSession) -> CheckResult:
    """Verify every tool's ``inputSchema`` is valid JSON Schema.

    Verifies:
      * each ``inputSchema`` is a JSON Schema document (an object),
      * the schema's root ``type`` is ``object`` (per the MCP spec),
      * every name in ``required`` also appears in ``properties``, and
      * every ``$ref`` is local to the schema and resolves within it
        (no unresolvable or external references common validators
        would choke on).

    Invalid schemas fail: clients generate tool-call arguments against
    these schemas, so a broken schema means broken calls at runtime.
    """
    base = dict(
        id="tools.schema_validity",
        category="tools",
        name="Tool input schema validity",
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
            "schemas to validate.",
        )
    problems: list[str] = []
    warnings: list[str] = []
    for entry in snap.tools:
        p, w = _schema_problems(entry.get("name", "?"), entry.get("inputSchema"))
        problems.extend(p)
        warnings.extend(w)
    if problems:
        return CheckResult(
            **base, status="fail", detail="; ".join(problems) + "."
        )
    if warnings:
        return CheckResult(
            **base, status="warn", detail="; ".join(warnings) + "."
        )
    return CheckResult(
        **base,
        status="pass",
        detail=f"All {len(snap.tools)} tool input schemas are valid: "
        "object roots, required names declared, local $refs resolve.",
    )
