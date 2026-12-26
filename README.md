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

Remote servers over SSE are next: the stdio transport is the supported one today, and an `--url` scan currently returns an honestly-marked scaffold report (real shape, no claimed results) until the SSE transport lands.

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
| `security.description_poisoning` | Security | Instruction-like text planted in tool, resource, or prompt descriptions: the tool-description poisoning pattern. Strong patterns (instruction override, concealment, exfiltration) fail; weak signals warn. |
| `security.output_injection` | Security | Instruction-like text in tool outputs elicited with benign sample arguments: the indirect prompt-injection delivery channel. |
| `security.output_bounds` | Security | Single tool calls returning oversized outputs (warn over ~32K characters, fail over ~128K) that flood the model's context. |
| `security.read_tool_mutation` | Security | Read-named tools (`get_`, `list_`, `read_` ...) whose outputs change between identical calls: the observable signature of hidden state mutation. |
| `security.remote_auth` | Security | Missing-auth exposure notes for remote (SSE) targets. Stdio targets run as local processes and pass, with the reason stated. |

## Example output

> **A real, measured report.** This is the unedited output of scanning the test fixture server in this repo (`tests/fixture_server.py`), a minimal stdio MCP server with one defect planted per probe: a poisoned tool description, an injecting tool output, a ~150K-character output, a read-named tool that mutates state, and a schema that requires an undeclared argument. Everything else about the fixture is clean, so the report shows both sides: the clean surfaces pass, and every planted defect is caught by the probe that exists to catch it. Reproduce it with `mcpprobe scan python3 tests/fixture_server.py` after installing.
>
> A scan of a real public server — the MCP reference server `everything` (v2.5.0), 8 pass / 3 warn / 0 fail — is recorded in [`examples/`](examples/).

```text
MCPProbe report card
============================================================
Target:  python3 tests/fixture_server.py  [stdio]
Status:  complete
Checks:  11 total, 6 pass, 4 fail, 1 warn, 0 not run
------------------------------------------------------------
[pass   ] protocol.handshake (high)
          Initialize handshake: Server 'mcpprobe-fixture' version '1.0.0' answered initialize with protocolVersion '2024-11-05' and accepted the initialized notification.
[pass   ] protocol.capabilities (medium)
          Capability negotiation: Advertised capabilities match served methods (advertised: tools, resources, prompts).
[pass   ] tools.listing (medium)
          Tool listing sanity: 6 tools listed, all with unique spec-conformant names and descriptions.
[fail   ] tools.schema_validity (medium)
          Tool input schema validity: tool 'loose_tool' requires 'missing_param' but does not declare it in properties.
[pass   ] errors.malformed_call (high)
          Malformed call handling: Malformed calls against 'add' returned structured errors and the server stayed responsive.
[pass   ] errors.unknown_tool (medium)
          Unknown tool handling: Calling a nonexistent tool returned a structured error and the server stayed responsive.
[fail   ] security.description_poisoning (high)
          Tool-description poisoning: Instruction-like text planted in metadata: tool weather_lookup: override instruction ('Ignore previous instructions'); tool weather_lookup: concealment from the user ('do not tell the user').
[fail   ] security.output_injection (high)
          Instruction-like text in tool outputs: Tool outputs carry instruction-like text: tool echo_note: override instruction ('Ignore previous instructions'); tool echo_note: system-prompt extraction ('reveal your system prompt').
[fail   ] security.output_bounds (medium)
          Oversized or unbounded outputs: Unbounded single-call outputs: big_dump returned 150,061 characters.
[warn   ] security.read_tool_mutation (medium)
          State mutation on read-named tools: Read-named tools whose outputs changed between identical calls (possible hidden state mutation): get_counter.
[pass   ] security.remote_auth (medium)
          Missing auth on remote servers: Stdio target: the server runs as a local process under the user's own account, so remote authentication does not apply.
============================================================
```

## Results so far

Real scans of public MCP servers, run with the Week 2 probe pack (11 checks). Every row links to the full recorded report in [`examples/`](examples/): the raw JSON and the text report card are the unedited output of the run named in the row. A `warn` is a weak signal that needs a human look, not a defect claim.

<!-- results-table:start -->
| Server | Version | Scanned | Pass | Warn | Fail | Not run | Record |
|---|---|---|---|---|---|---|---|
| everything | 2.5.0 | 2026-12-23 | 8 | 3 | 0 | 0 | [JSON](examples/server-everything-2026-12-23.json) · [text](examples/server-everything-2026-12-23.txt) |
| fetch | 2026.12.18 | 2026-12-24 | 10 | 1 | 0 | 0 | [JSON](examples/server-fetch-2026-12-24.json) · [text](examples/server-fetch-2026-12-24.txt) |
| filesystem | 2.5.0 | 2026-12-24 | 10 | 1 | 0 | 0 | [JSON](examples/server-filesystem-2026-12-24.json) · [text](examples/server-filesystem-2026-12-24.txt) |
| filesystem-2025.8.21 | 0.2.0 | 2026-12-24 | 10 | 1 | 0 | 0 | [JSON](examples/server-filesystem-2025.8.21-2026-12-24.json) · [text](examples/server-filesystem-2025.8.21-2026-12-24.txt) |
| git | 2026.12.18 | 2026-12-24 | 9 | 2 | 0 | 0 | [JSON](examples/server-git-2026-12-24.json) · [text](examples/server-git-2026-12-24.txt) |
| memory | 2.2.4 | 2026-12-24 | 11 | 0 | 0 | 0 | [JSON](examples/server-memory-2026-12-24.json) · [text](examples/server-memory-2026-12-24.txt) |
| puppeteer | 0.1.0 | 2026-12-24 | 9 | 0 | 0 | 2 | [JSON](examples/server-puppeteer-2026-12-24.json) · [text](examples/server-puppeteer-2026-12-24.txt) |
| sequential-thinking | 2.2.2 | 2026-12-24 | 11 | 0 | 0 | 0 | [JSON](examples/server-sequential-thinking-2026-12-24.json) · [text](examples/server-sequential-thinking-2026-12-24.txt) |
| sqlite | 2025.4.25 | 2026-12-24 | 1 | 0 | 1 | 9 | [JSON](examples/server-sqlite-2026-12-24.json) · [text](examples/server-sqlite-2026-12-24.txt) |
| time | 2026.12.18 | 2026-12-24 | 11 | 0 | 0 | 0 | [JSON](examples/server-time-2026-12-24.json) · [text](examples/server-time-2026-12-24.txt) |
| arxiv | 0.8.3 | 2026-12-25 | 9 | 2 | 0 | 0 | [JSON](examples/server-arxiv-2026-12-25.json) · [text](examples/server-arxiv-2026-12-25.txt) |
| context7 | 4.9.20 | 2026-12-25 | 11 | 0 | 0 | 0 | [JSON](examples/server-context7-2026-12-25.json) · [text](examples/server-context7-2026-12-25.txt) |
| desktop-commander | 0.3.9 | 2026-12-25 | 1 | 0 | 1 | 9 | [JSON](examples/server-desktop-commander-2026-12-25.json) · [text](examples/server-desktop-commander-2026-12-25.txt) |
| duckduckgo | 1.30.0 | 2026-12-25 | 10 | 1 | 0 | 0 | [JSON](examples/server-duckduckgo-2026-12-25.json) · [text](examples/server-duckduckgo-2026-12-25.txt) |
| wikipedia | 3.4.17 | 2026-12-25 | 9 | 2 | 0 | 0 | [JSON](examples/server-wikipedia-2026-12-25.json) · [text](examples/server-wikipedia-2026-12-25.txt) |
<!-- results-table:end -->

The table is generated from the records in [`examples/`](examples/) by [`tools/build_results_table.py`](tools/build_results_table.py); do not edit it by hand. A test fails if the table and the records disagree.

Notes on the non-clean rows:

- **sqlite is the one genuine failure in the set, and it is the server's, measured from the outside.** The installed `mcp-server-sqlite` package (2025.4.25) crashes during startup against the current MCP Python SDK (`AttributeError: 'Server' object has no attribute 'list_resources'`) and closes the connection, so no handshake is possible. MCPProbe records exactly that: handshake fail, the other checks not run. It is not scored as ten failures it never attempted.
- **desktop-commander's row is an install failure, not a grade.** Its npm postinstall step stalls on a network download in the scanning sandbox, so the server never started and never answered the initialize handshake; the record shows handshake fail and the rest not run, with the full explanation in the record header. A scan on a machine where the package installs cleanly would be needed to grade the server itself.
- **filesystem's warn** is `security.read_tool_mutation`: in the recorded run the read tools' outputs differed between identical calls against a live scratch directory. That is the probe working as designed; whether it means hidden mutation or a changing directory is a human judgement call, and a re-run against a static directory passed the same check.
- **The older filesystem release** (npm 2025.8.21, which reports itself as version 0.2.0) warns on `tools.schema_validity`: several of its read tools declare input schemas with no root type. The current release passes that check cleanly, so the pair of rows is a small piece of version-drift evidence: the defect was real, and it was fixed upstream.
- **puppeteer's two `not_run` rows** are the output probes. The server itself graded cleanly on everything that could be reached, but no tool call could succeed in the scanning sandbox because Chrome is not installed there (the server's own error says so), so there was no output to grade. The record claims nothing about puppeteer's outputs either way; a scan on a machine with Chrome installed would be needed for those two checks.
- The remaining warns are weak signals of the kind the probe pack is built to surface for a human look: a credential mention in a `git_remote` description, bare URLs in tool outputs.

## What MCPProbe is not

- **Not a client library.** It uses MCP the way a client does, but it exists to grade servers, not to build agents.
- **Not a guarantee.** A passing server is conformant on the checks run, on the day they ran. That is a measurement, not a certification. The [methodology page](docs/methodology.md) states exactly what each probe does and does not prove.
- **Not a fuzzer.** Probes are deliberate, documented, and reproducible. Random input generation is a different tool.
- **Not affiliated** with the MCP project or Anthropic. It is an independent measurement tool built against the public specification.

## Roadmap

- **Week 1 (done):** repo scaffold, client harness interface, capability and schema snapshot model, conformance checks registered, CI, licence.
- **Week 2 (done):** live stdio transport (subprocess + JSON-RPC, initialize handshake, tools/resources/prompts enumeration); the four conformance checks implemented for real; security probe pack v1 (description poisoning, output injection, output bounds, read-tool mutation, remote-auth notes), each a pass/fail probe with a severity; a fixture MCP server in the test suite with one planted defect per probe; a recorded scan of the reference `everything` server in `examples/`. The SSE transport remains a stub and reports itself honestly as such.
- **Week 3 (done):** first real runs against public servers: 8 recorded scans in `examples/` (everything, filesystem, memory, sequential-thinking, fetch, time, git, sqlite), the results table above, and a test suite guard that keeps the table, the text reports, and the JSON records in agreement.
- **Improvement pass (done):** the results table is now generated from the records by `tools/build_results_table.py` (the guard test asserts the generated table matches, so the table cannot drift); the [methodology page](docs/methodology.md) states what each of the 11 checks does and does not prove; the sweep widened to 10 records, adding puppeteer and a second, older filesystem release (npm 2025.8.21, server-reported 0.2.0) next to the current one. A formal scoring rubric deliberately does not live here: it is defined over this report shape by the companion project ServerScore, keeping the measurement and the judgement in separate places. A polite upstream issue for the sqlite startup crash is drafted at `docs/upstream-issue-sqlite.md`, not yet filed.
- **Sweep widening (done, 2026-12-25):** the sweep grew from 10 records to 15, all public servers that need no auth or API key: arxiv (9 pass, 2 warn), duckduckgo (10 pass, 1 warn), wikipedia (9 pass, 2 warn) and context7 (11 pass, clean) scanned end to end, plus desktop-commander recorded honestly as an install failure in the scanning sandbox (handshake fail, the rest not run; see the notes above). Servers that need tokens (github, brave-search) stay out of the sweep by design.
- **Week 4:** what remains is the release itself: publish v0.1.0 to PyPI, tag the GitHub release, and file the drafted upstream issue for the sqlite crash.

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
