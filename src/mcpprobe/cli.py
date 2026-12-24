"""MCPProbe command-line interface.

Usage::

    mcpprobe scan npx -y @modelcontextprotocol/server-filesystem /tmp
    mcpprobe scan --url https://example.com/mcp/sse
    mcpprobe scan --format json npx -y @modelcontextprotocol/server-everything

Week 2 state: the stdio harness is live. ``scan`` launches the server,
runs every registered check against it, and the report is marked
``status: "complete"``. The one exception is an SSE target: the SSE
transport is not implemented yet, so its report stays honestly marked
``status: "scaffold"`` with every check ``not_run``. No result is ever
fabricated: a check only reports pass/fail once it has actually run
against the server.
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from . import __version__
from .checks import ALL_CHECKS
from .client import ServerSession, connect
from .report import Report, Target


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mcpprobe",
        description="Conformance and security test suite for MCP servers. "
        "Point it at a server, get a graded report card.",
    )
    parser.add_argument(
        "--version", action="version", version=f"mcpprobe {__version__}"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    scan = subparsers.add_parser(
        "scan",
        help="Probe one MCP server and print its report card.",
        description="Probe one MCP server (stdio command or SSE URL) "
        "and print its report card.",
    )
    scan.add_argument(
        "--url",
        metavar="URL",
        help="SSE/HTTP URL of a remote MCP server. "
        "If given, no server command is needed.",
    )
    scan.add_argument(
        "--transport",
        choices=["stdio", "sse"],
        default=None,
        help="Transport to use. Default: 'sse' when --url is given, "
        "otherwise 'stdio'.",
    )
    scan.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="Report format (default: text).",
    )
    scan.add_argument(
        "--timeout",
        type=float,
        default=10.0,
        metavar="SECONDS",
        help="Per-request timeout in seconds (default: 10).",
    )
    scan.add_argument(
        "server_command",
        nargs=argparse.REMAINDER,
        help="For stdio: the command that launches the server, "
        "e.g. 'npx -y @modelcontextprotocol/server-filesystem /tmp'. "
        "Everything after the options is passed through untouched.",
    )
    return parser


def resolve_target(args: argparse.Namespace) -> Target:
    """Turn parsed CLI arguments into a :class:`~mcpprobe.report.Target`."""
    command = list(args.server_command)
    if command and command[0] == "--":
        command = command[1:]
    transport = args.transport or ("sse" if args.url else "stdio")
    if transport == "sse":
        if not args.url:
            raise SystemExit("error: --url is required for the sse transport")
        return Target(transport="sse", url=args.url)
    if not command:
        raise SystemExit(
            "error: provide a server command for stdio, or --url for sse"
        )
    return Target(transport="stdio", command=command)


async def run_checks(target: Target, timeout: float) -> Report:
    """Run every registered check against ``target``.

    Connects for real and grades what the server does, so the report is
    ``status: "complete"``. When the transport itself is not implemented
    (SSE, for now), the report stays ``status: "scaffold"`` and every
    check reports ``not_run`` against a never-connected session: the
    shape is real, no result is claimed.
    """
    try:
        session = await connect(target, timeout=timeout)
    except NotImplementedError:
        session = ServerSession(target, timeout=timeout)
        results = [await check(session) for check in ALL_CHECKS]
        return Report(target=target, checks=results, status="scaffold")
    try:
        results = [await check(session) for check in ALL_CHECKS]
    finally:
        try:
            await session.close()
        except Exception:
            pass
    return Report(target=target, checks=results, status="complete")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "scan":
        target = resolve_target(args)
        report = asyncio.run(run_checks(target, timeout=args.timeout))
        if args.format == "json":
            print(report.to_json())
        else:
            print(report.to_text())
        return 0
    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
