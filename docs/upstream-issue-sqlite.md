# Draft upstream issue: mcp-server-sqlite startup crash

**Status: DRAFT — not filed.** Prepared 2026-12-24 for Karthik to
review, file, or approve filing later. Intended venue: the issue
tracker for the `mcp-server-sqlite` package (the
modelcontextprotocol/servers repository, where the Python reference
servers live).

Everything below the line is the proposed issue text, written from
the scan recorded in `examples/server-sqlite-2026-12-24.json` /
`.txt`. The crash was measured from the outside by MCPProbe; the
traceback detail comes from the server package's own error as
recorded during that scan.

---

**Title:** mcp-server-sqlite 2025.4.25 crashes at startup against current MCP Python SDK: `AttributeError: 'Server' object has no attribute 'list_resources'`

**Body:**

Hi — thanks for maintaining the reference servers; filing this in case
it is useful.

Installing the current `mcp-server-sqlite` (2025.4.25) and starting it
fails immediately: the process raises

```
AttributeError: 'Server' object has no attribute 'list_resources'
```

during startup, against the installed MCP Python SDK (2.4.1), and
exits before completing the MCP `initialize` handshake. From a
client's point of view the connection simply closes with no response,
so no MCP client can use the server in this combination.

Steps to reproduce:

1. `pip install mcp-server-sqlite` (installs 2025.4.25, with the
   current MCP Python SDK).
2. Run `mcp-server-sqlite` and send a standard MCP `initialize`
   request over stdio.
3. The process exits with the `AttributeError` above; the handshake
   never completes.

Expected: the server starts and answers `initialize`, as the other
Python reference servers (fetch, time, git — same environment, same
day) do.

Measured with MCPProbe (an external conformance scanner) on
2026-12-24; the full recorded report is public at
https://github.com/kundurukarthiksai-creator/mcpprobe/blob/main/examples/server-sqlite-2026-12-24.txt
— handshake recorded as fail, remaining checks not run, because the
server never came up.

This looks like an SDK API change (`list_resources` no longer exists
on `Server` in the installed SDK version) that the sqlite server has
not caught up with, rather than a protocol problem. Happy to provide
the exact environment or re-test against a fixed build if that helps.
