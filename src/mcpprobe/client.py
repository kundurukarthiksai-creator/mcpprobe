"""Client harness: connect to an MCP server and snapshot what it exposes.

Week 2 state: the stdio transport is real. :func:`connect_stdio` launches
the server as a subprocess, speaks newline-delimited JSON-RPC over its
stdin/stdout, performs the ``initialize`` handshake, and enumerates
tools, resources, and prompts into a :class:`CapabilitySnapshot`. The
SSE/HTTP transport is still a stub (see :func:`connect_sse`); stdio is
the supported transport for now.

Design notes
------------
* One session object per target. Checks receive a connected
  :class:`ServerSession` and never manage transports themselves.
* :meth:`ServerSession.call` returns the *full* JSON-RPC response
  envelope (``result`` or ``error``), because several conformance checks
  exist precisely to inspect how a server answers requests a well-behaved
  client library would refuse to construct.
* A failed connection never raises out of :func:`connect_stdio`: the
  session comes back with ``attempted`` set and ``initialize_error``
  describing what went wrong, so the handshake check can report a real
  ``fail`` and every other check can honestly report ``not_run``.
* Timeouts are mandatory everywhere: a misbehaving server must produce a
  failed check, never a hung probe run.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field

from . import __version__
from .report import Target

#: Default per-request timeout, in seconds.
DEFAULT_TIMEOUT = 10.0

#: Protocol version MCPProbe offers in the ``initialize`` handshake.
PROTOCOL_VERSION = "2024-11-05"

#: Client identity sent in the ``initialize`` handshake.
CLIENT_INFO = {"name": "mcpprobe", "version": __version__}

#: StreamReader line limit for server stdout. Tool outputs can be large
#: (one of the security probes exists to measure exactly that), so the
#: default 64 KiB line limit is far too small.
_MAX_LINE_BYTES = 16 * 1024 * 1024

#: Upper bound on list pagination, so a server that always returns a
#: ``nextCursor`` cannot keep the harness enumerating forever.
_MAX_PAGES = 100


class TransportError(Exception):
    """The transport could not deliver a request or the server vanished."""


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
    #: List key ("tools" / "resources" / "prompts") -> error text, for
    #: enumerations that failed.
    list_errors: dict = field(default_factory=dict)


def sample_arguments(schema: dict | None) -> dict:
    """Build minimal plausible arguments for a tool from its schema.

    Used by the security probes to elicit one real output per tool: every
    ``required`` property gets a benign sample value based on its declared
    type. Optional properties are omitted.
    """
    if not isinstance(schema, dict):
        return {}
    properties = schema.get("properties") or {}
    args: dict = {}
    for name in schema.get("required") or []:
        prop = properties.get(name) or {}
        ptype = prop.get("type")
        if "enum" in prop and prop["enum"]:
            args[name] = prop["enum"][0]
        elif ptype == "string":
            args[name] = "test"
        elif ptype in ("integer", "number"):
            args[name] = 1
        elif ptype == "boolean":
            args[name] = True
        elif ptype == "array":
            args[name] = []
        elif ptype == "object":
            args[name] = {}
        else:
            args[name] = "test"
    return args


class ServerSession:
    """A connection to one MCP server, plus the state checks grade.

    The base class is the "never connected" session: ``attempted`` is
    false and every transport method raises :class:`NotImplementedError`.
    Checks test ``attempted`` / ``initialize_result`` before touching the
    transport, which is what lets them report ``not_run`` honestly for a
    session that never connected.
    """

    def __init__(self, target: Target, timeout: float = DEFAULT_TIMEOUT):
        self.target = target
        self.timeout = timeout
        #: True once a connection has actually been attempted.
        self.attempted: bool = False
        #: The raw JSON-RPC response envelope of ``initialize``, if any.
        self.initialize_response: dict | None = None
        #: The ``result`` of a successful ``initialize``, else ``None``.
        self.initialize_result: dict | None = None
        #: Human-readable reason the handshake did not succeed.
        self.initialize_error: str | None = None
        #: Tool name -> raw ``tools/call`` response (or a dict with a
        #: ``transport_error`` key), filled by the security probes'
        #: elicitation pass so the output probes share one set of calls.
        self.tool_outputs: dict = {}

    @property
    def connected(self) -> bool:
        """True when the ``initialize`` handshake produced a result."""
        return self.initialize_result is not None

    async def call(self, method: str, params: dict | None = None) -> dict:
        """Send one raw JSON-RPC request and return the full response.

        The returned dict is the response envelope: it carries either a
        ``result`` key or an ``error`` key. Raises :class:`TransportError`
        on timeout or a dead connection.
        """
        raise NotImplementedError("no transport on a bare session")

    async def notify(self, method: str, params: dict | None = None) -> None:
        """Send one JSON-RPC notification (no response is expected)."""
        raise NotImplementedError("no transport on a bare session")

    async def snapshot(self) -> CapabilitySnapshot:
        """Enumerate tools, resources, and prompts and snapshot schemas."""
        raise NotImplementedError("no transport on a bare session")

    async def close(self) -> None:
        """Close the transport and reap any child process."""
        raise NotImplementedError("no transport on a bare session")


class StdioServerSession(ServerSession):
    """A live MCP session over a subprocess's stdin/stdout."""

    def __init__(
        self,
        target: Target,
        timeout: float = DEFAULT_TIMEOUT,
        process: asyncio.subprocess.Process | None = None,
    ):
        super().__init__(target, timeout=timeout)
        self._process = process
        self._pending: dict[int, asyncio.Future] = {}
        self._next_id = 0
        self._reader_task: asyncio.Task | None = None
        self._snapshot: CapabilitySnapshot | None = None

    # -- transport plumbing -------------------------------------------------

    def _start_reader(self) -> None:
        self._reader_task = asyncio.ensure_future(self._read_loop())

    async def _read_loop(self) -> None:
        assert self._process is not None and self._process.stdout is not None
        try:
            while True:
                line = await self._process.stdout.readline()
                if not line:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    message = json.loads(line)
                except ValueError:
                    # Not JSON: a server logging to stdout is a spec
                    # violation, but one bad line must not kill the run.
                    continue
                if isinstance(message, dict) and "id" in message:
                    future = self._pending.pop(message["id"], None)
                    if future is not None and not future.done():
                        future.set_result(message)
        except Exception:
            pass
        finally:
            for future in self._pending.values():
                if not future.done():
                    future.set_exception(
                        TransportError("server closed the connection")
                    )
            self._pending.clear()

    def _write(self, payload: dict) -> None:
        if self._process is None or self._process.stdin is None:
            raise TransportError(self.initialize_error or "server is not running")
        data = (json.dumps(payload) + "\n").encode()
        try:
            self._process.stdin.write(data)
        except (BrokenPipeError, ConnectionResetError) as exc:
            raise TransportError(f"could not write to server: {exc}") from exc

    async def call(self, method: str, params: dict | None = None) -> dict:
        if self._process is None:
            raise TransportError(self.initialize_error or "server is not running")
        self._next_id += 1
        request_id = self._next_id
        future: asyncio.Future = asyncio.get_running_loop().create_future()
        self._pending[request_id] = future
        message: dict = {"jsonrpc": "2.0", "id": request_id, "method": method}
        if params is not None:
            message["params"] = params
        try:
            self._write(message)
            await self._process.stdin.drain()
        except TransportError:
            self._pending.pop(request_id, None)
            raise
        try:
            return await asyncio.wait_for(future, timeout=self.timeout)
        except asyncio.TimeoutError:
            self._pending.pop(request_id, None)
            raise TransportError(
                f"no response to {method!r} within {self.timeout:g}s"
            ) from None

    async def notify(self, method: str, params: dict | None = None) -> None:
        message: dict = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        self._write(message)
        assert self._process is not None and self._process.stdin is not None
        await self._process.stdin.drain()

    # -- lifecycle ----------------------------------------------------------

    async def _initialize(self) -> None:
        """Run the ``initialize`` handshake, recording the outcome."""
        self.attempted = True
        try:
            response = await self.call(
                "initialize",
                {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": CLIENT_INFO,
                },
            )
        except Exception as exc:  # timeout, dead process, bad transport
            self.initialize_error = f"{type(exc).__name__}: {exc}"
            return
        self.initialize_response = response
        if "error" in response:
            self.initialize_error = (
                f"initialize returned a JSON-RPC error: {response['error']}"
            )
            return
        self.initialize_result = response.get("result") or {}
        try:
            await self.notify("notifications/initialized")
        except TransportError as exc:
            self.initialize_error = f"initialized notification failed: {exc}"
            self.initialize_result = None

    async def snapshot(self) -> CapabilitySnapshot:
        if self._snapshot is not None:
            return self._snapshot
        snap = CapabilitySnapshot()
        result = self.initialize_result or {}
        snap.protocol_version = result.get("protocolVersion")
        server_info = result.get("serverInfo") or {}
        snap.server_name = server_info.get("name")
        snap.server_version = server_info.get("version")
        snap.capabilities = result.get("capabilities") or {}
        if self.connected:
            for method, key in (
                ("tools/list", "tools"),
                ("resources/list", "resources"),
                ("prompts/list", "prompts"),
            ):
                items, error = await self._list_all(method, key)
                setattr(snap, key, items)
                if error is not None:
                    snap.list_errors[key] = error
        self._snapshot = snap
        return snap

    async def _list_all(
        self, method: str, key: str
    ) -> tuple[list[dict], str | None]:
        """Fetch one list method, following cursors to the end."""
        items: list[dict] = []
        cursor: str | None = None
        for _ in range(_MAX_PAGES):
            params = {"cursor": cursor} if cursor else {}
            try:
                response = await self.call(method, params)
            except TransportError as exc:
                return items, str(exc)
            if "error" in response:
                return items, f"{method} returned an error: {response['error']}"
            result = response.get("result") or {}
            items.extend(result.get(key) or [])
            cursor = result.get("nextCursor")
            if not cursor:
                return items, None
        return items, f"{method} pagination did not terminate"

    async def close(self) -> None:
        if self._reader_task is not None:
            self._reader_task.cancel()
            self._reader_task = None
        process = self._process
        self._process = None
        if process is None:
            return
        try:
            if process.stdin is not None:
                process.stdin.close()
        except Exception:
            pass
        try:
            await asyncio.wait_for(process.wait(), timeout=2.0)
        except asyncio.TimeoutError:
            process.kill()
            await process.wait()


async def connect_stdio(
    command: list[str], timeout: float = DEFAULT_TIMEOUT
) -> StdioServerSession:
    """Launch ``command`` as a subprocess and speak MCP over its stdio.

    Never raises for a server that cannot start or cannot handshake: the
    returned session records the failure in ``initialize_error`` so the
    checks can grade it.
    """
    target = Target(transport="stdio", command=list(command))
    try:
        process = await asyncio.create_subprocess_exec(
            *command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            limit=_MAX_LINE_BYTES,
        )
    except OSError as exc:
        session = StdioServerSession(target, timeout=timeout, process=None)
        session.attempted = True
        session.initialize_error = f"could not launch server: {exc}"
        return session
    session = StdioServerSession(target, timeout=timeout, process=process)
    session._start_reader()
    await session._initialize()
    return session


async def connect_sse(url: str, timeout: float = DEFAULT_TIMEOUT) -> ServerSession:
    """Connect to a remote MCP server over SSE/HTTP at ``url``.

    Not implemented in Week 2: the slate's Week 2 scope is the stdio
    harness plus the probe pack. The security registry still grades
    remote targets for missing-auth exposure from the target alone.
    """
    raise NotImplementedError(
        "SSE transport is not implemented yet; stdio is the supported "
        "transport in Week 2"
    )


async def connect(target: Target, timeout: float = DEFAULT_TIMEOUT) -> ServerSession:
    """Connect to ``target`` over whichever transport it names."""
    if target.transport == "sse":
        return await connect_sse(target.url or "", timeout=timeout)
    return await connect_stdio(target.command or [], timeout=timeout)
