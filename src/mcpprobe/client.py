"""Client harness: connect to an MCP server and snapshot what it exposes.

Week 1 state: this module defines the harness interface and the snapshot
data model only. The live transport implementations (stdio subprocess and
SSE/HTTP) land on top of these signatures as the Week 1 checks are wired
in; nothing here pretends to have connected to a server yet.

Design notes
------------
* One session object per target. Checks receive a connected
  :class:`ServerSession` and never manage transports themselves.
* The capability snapshot is plain JSON data, so a run can be archived and
  diffed later (schema drift between server versions is itself a signal).
* Timeouts are mandatory everywhere: a misbehaving server must produce a
  failed check, never a hung probe run.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .report import Target

#: Default per-request timeout, in seconds.
DEFAULT_TIMEOUT = 10.0


@dataclass
class CapabilitySnapshot:
    """Everything a server advertises, captured at connect time."""

    protocol_version: str | None = None
    server_name: str | None = None
    server_version: str | None = None
    capabilities: dict = field(default_factory=dict)
    tools: list[dict] = field(default_factory=list)
    resources: list[dict] = field(default_factory=list)
    prompts: list[dict] = field(default_factory=list)


class ServerSession:
    """A live connection to one MCP server (interface only in Week 1).

    Concrete sessions are created by :func:`connect_stdio` and
    :func:`connect_sse`. Checks interact with a session through
    :meth:`call` (raw JSON-RPC) and :meth:`snapshot`.
    """

    def __init__(self, target: Target, timeout: float = DEFAULT_TIMEOUT):
        self.target = target
        self.timeout = timeout

    async def call(self, method: str, params: dict | None = None) -> dict:
        """Send one raw JSON-RPC request and return the decoded response.

        Raw access (rather than a typed SDK call) is deliberate: several
        conformance checks exist precisely to send requests a well-behaved
        client library would refuse to construct, e.g. malformed params.
        """
        raise NotImplementedError("transport lands with the Week 1 harness")

    async def snapshot(self) -> CapabilitySnapshot:
        """Enumerate tools, resources, and prompts and snapshot schemas."""
        raise NotImplementedError("transport lands with the Week 1 harness")

    async def close(self) -> None:
        """Close the transport and reap any child process."""
        raise NotImplementedError("transport lands with the Week 1 harness")


async def connect_stdio(command: list[str], timeout: float = DEFAULT_TIMEOUT) -> ServerSession:
    """Launch ``command`` as a subprocess and speak MCP over its stdio."""
    raise NotImplementedError("stdio transport lands with the Week 1 harness")


async def connect_sse(url: str, timeout: float = DEFAULT_TIMEOUT) -> ServerSession:
    """Connect to a remote MCP server over SSE/HTTP at ``url``."""
    raise NotImplementedError("SSE transport lands with the Week 1 harness")
