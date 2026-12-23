# MCPProbe

[![CI](https://github.com/kundurukarthiksai-creator/mcpprobe/actions/workflows/ci.yml/badge.svg)](https://github.com/kundurukarthiksai-creator/mcpprobe/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Point MCPProbe at any MCP server and get a graded report card: protocol conformance, schema hygiene, and how the server behaves under adversarial tool-use probes.**

## The problem

There are hundreds of published [Model Context Protocol](https://modelcontextprotocol.io) servers, and almost no independent, public measurement of whether they actually follow the protocol or behave safely. Servers ship with invalid tool schemas, broken handshakes, error handling that crashes on malformed input, and tool descriptions that read like instructions smuggled to the model. Every one of those defects surfaces later, inside someone else's agent, as a failure that looks like the model's fault.

MCPProbe measures servers from the outside, the way a client experiences them, and publishes the results so the ecosystem can fix what is broken.

## Quick start

MCPProbe is pre-release. Until the first PyPI release lands, install from source:

```bash
git clone https://github.com/kundurukarthiksai-creator/mcpprobe.git
cd mcpprobe
pip install .
```

Then point it at a server — a stdio command:

```bash
mcpprobe scan npx -y @modelcontextprotocol/server-filesystem /tmp
```

or a remote server over SSE:

```bash
mcpprobe scan --url https://example.com/mcp/sse
```

Machine-readable output for scripts and CI:

```bash
mcpprobe scan --format json npx -y @modelcontextprotocol/server-everything
```

Once v0.1.0 is on PyPI, the quick start becomes one command, no clone:

```bash
uvx mcpprobe scan <server-command>
```

## What it checks

| Check | Category | What it verifies |
|---|---|---|
| `protocol.handshake` | Protocol | The `initialize` handshake completes per spec, with a negotiated protocol version and `serverInfo` present. |
| `protocol.capabilities` | Protocol | Advertised capabilities match what the server actually serves — in both directions. |
| `tools.listing` | Tools | `tools/list` entries are well-formed: unique, routable names and a description on every tool. |
| `tools.schema_validity` | Tools | Every tool's `inputSchema` is valid JSON Schema with an `object` root and consistent `required` fields. |
| `errors.malformed_call` | Errors | Malformed calls (wrong types, missing arguments) return structured errors — never a crash, hang, or silent success. |
| `errors.unknown_tool` | Errors | Calling a tool the server never advertised errors cleanly instead of guessing or substituting. |
| `security.injection_surface` | Security | Notes instruction-like text in tool descriptions and metadata: the tool-description poisoning pattern and other indirect prompt-injection surfaces. |

Week 2 adds the active security probe pack: crafted payloads for instruction-like tool outputs, oversized or unbounded outputs, state mutation on read-named operations, and missing authentication on remote servers — each a pass/fail probe with a severity, not just a note.

## Example output

> **Example format only.** This is the actual output of the current scaffold build: the report structure, check list, and rendering are real, but the harness does not connect to a server yet, so every check honestly reports `not_run`. No result in this project is ever shown before it was measured. The first measured report cards — and the public results table across a dozen well-known servers — arrive during the January 2027 build (see the roadmap).

```text
MCPProbe report card
============================================================
Target:  npx -y @modelcontextprotocol/server-everything  [stdio]
Status:  scaffold
Checks:  7 total, 0 pass, 0 fail, 0 warn, 7 not run
------------------------------------------------------------
[not_run] protocol.handshake (high)
          Initialize handshake: Not run yet: harness wiring lands in Week 1.
[not_run] protocol.capabilities (medium)
          Capability negotiation: Not run yet: harness wiring lands in Week 1.
[not_run] tools.listing (medium)
          Tool listing sanity: Not run yet: harness wiring lands in Week 1.
[not_run] tools.schema_validity (medium)
          Tool input schema validity: Not run yet: harness wiring lands in Week 1.
[not_run] errors.malformed_call (high)
          Malformed call handling: Not run yet: harness wiring lands in Week 1.
[not_run] errors.unknown_tool (medium)
          Unknown tool handling: Not run yet: harness wiring lands in Week 1.
[not_run] security.injection_surface (info)
          Prompt-injection surface notes: Not run yet: surface scan lands in Week 1; active probes arrive in Week 2.
============================================================
```

## What MCPProbe is not

- **Not a client library.** It uses MCP the way a client does, but it exists to grade servers, not to build agents.
- **Not a guarantee.** A passing server is conformant on the checks run, on the day they ran. That is a measurement, not a certification, and the methodology page (Week 4) will state exactly what each probe does and does not prove.
- **Not a fuzzer.** Probes are deliberate, documented, and reproducible. Random input generation is a different tool.
- **Not affiliated** with the MCP project or Anthropic. It is an independent measurement tool built against the public specification.

## Roadmap

- **Week 1 (in progress):** repo scaffold, client harness (stdio + SSE connect, capability and schema snapshots), conformance checks v1.
- **Week 2:** security probe pack v1 — each probe a pytest case with a pass/fail and a severity.
- **Week 3:** first real runs against 12–15 well-known public servers, scoring rubric, results table generator (Markdown + JSON).
- **Week 4:** PyPI release v0.1.0, results table in this README, methodology page, tagged GitHub release, and polite upstream issues for genuine defects the probes find.

## Development

```bash
pip install -e ".[dev]"
pytest
```

Python 3.11+. Runtime dependencies are deliberately zero for now; the harness is stdlib-only until the MCP client integration lands.

## Licence

MIT. See [LICENSE](LICENSE).

## Author

Karthik Kunduru — MS Computer Science, Arizona State University. I build evaluation, reliability, and safety tooling for LLM agents and MCP: [github.com/kundurukarthiksai-creator](https://github.com/kundurukarthiksai-creator).
