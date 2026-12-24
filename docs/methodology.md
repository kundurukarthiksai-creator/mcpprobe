# MCPProbe methodology

How a scan runs, what each check does and does not prove, and where the
limits are. The short version: MCPProbe measures a server from the
outside, the way a client experiences it, on the day the scan ran. A
report is a dated measurement, not a certification.

## How a scan runs

1. **Launch.** For a stdio target, MCPProbe starts the server command
   as a subprocess and speaks newline-delimited JSON-RPC over its
   stdin/stdout. The server runs as a local process under the user's
   own account, with the caller's environment. Two launch styles cover
   every recorded scan so far:
   - `npx -y <package>` for npm-published servers (the TypeScript
     reference servers: everything, filesystem, memory,
     sequential-thinking, puppeteer);
   - an installed console script for pip-published servers
     (`mcp-server-fetch`, `mcp-server-time`, `mcp-server-git`,
     `mcp-server-sqlite`).
   Any command that starts an MCP server over stdio works the same
   way; nothing about the harness is specific to the reference
   servers.
2. **Handshake.** The harness sends `initialize` offering protocol
   version `2024-11-05`, records the result (including the server's
   self-reported name and version), and completes the exchange with
   the `notifications/initialized` notification.
3. **Snapshot.** The harness enumerates `tools/list`,
   `resources/list`, and `prompts/list`, following pagination cursors
   with a hard page cap, so a server whose pagination never ends is
   recorded as a list error instead of looping forever.
4. **Checks.** The 11 checks run against the live session, in registry
   order. Checks that need tool outputs call tools with benign sample
   arguments synthesised from each tool's own input schema.
5. **Report.** The scan is marked `status: "complete"` and written as
   a JSON record plus a text report card. The records in `examples/`
   are unedited scan output; the README results table is generated
   from them by `tools/build_results_table.py`.

Remote (SSE) targets are the exception: the SSE transport is not
implemented yet, so `connect` raises and the report stays
`status: "scaffold"` with every check `not_run`. The shape is real; no
result is claimed.

## The four statuses

- **pass** — the check ran and the server behaved as the check
  requires.
- **fail** — the check ran and the server violated a requirement the
  check treats as a defect (a broken handshake, a crash on malformed
  input, a strong poisoning pattern).
- **warn** — the check ran and found a weak signal: something a human
  should look at, which may or may not be a defect. Warns are
  deliberately not defect claims.
- **not_run** — the check did not run. See the honesty rule below.

## The not_run honesty rule

A check reports `not_run` whenever the scan genuinely could not reach
it: no connection was attempted, the server never completed the
handshake, or the server advertises no tools for a tool-dependent
check. `not_run` is never counted as a pass or a fail, and a check
that did not run makes no claim in either direction.

The sqlite record in `examples/` is the rule working as intended: the
server crashed during startup, so the handshake failed and the other
nine checks are `not_run`. MCPProbe records one measured failure, not
ten invented ones.

## The checks, one by one

### `protocol.handshake` (high)

Sends `initialize` and verifies the server answers with a result (not
an error) carrying a `protocolVersion` and `serverInfo`, and accepts
the `notifications/initialized` notification.

- **Proves:** a conformant client could open a session with this
  server, on that day, with the offered protocol version.
- **Does not prove:** compliance with any other part of the spec, or
  negotiation behaviour for protocol versions other than the one
  offered (`2024-11-05`).

### `protocol.capabilities` (medium)

Compares the capabilities advertised in the `initialize` result
against what the server actually serves, in both directions: an
advertised capability whose list method errors or is missing fails,
and so does a served list method the server never advertised.

- **Proves:** the advertised capability set and the served list
  surface agree.
- **Does not prove:** that individual methods behind those
  capabilities behave correctly; only the list endpoints are
  exercised here.

### `tools.listing` (medium)

Verifies every `tools/list` entry has a non-empty name and a
description, names are unique, names stay within the character set
the spec recommends (letters, digits, underscore, hyphen, dot), and
pagination terminates without repeating entries. A missing
description warns (the tool still routes); duplicate or unroutable
names fail.

- **Proves:** an agent can unambiguously name and choose between the
  advertised tools.
- **Does not prove:** that tools do what their descriptions say.

### `tools.schema_validity` (medium)

Validates each tool's `inputSchema`: it must be valid JSON Schema
with an `object` root, every `required` name must be declared in
`properties`, and local `$ref`s must resolve. The validator is a
hand-rolled subset, not a full JSON Schema implementation.

- **Proves:** the schemas are structurally sound on the properties
  above, so clients that validate arguments against them will not
  trip over the schema itself.
- **Does not prove:** full conformance to any JSON Schema draft for
  every keyword, or that the server enforces its own schemas at call
  time (that is partly what the error checks sample).

### `errors.malformed_call` (high)

Against the server's first advertised tool, sends arguments of the
wrong JSON type and (when the tool declares required arguments) an
empty argument object. Each case must come back as a JSON-RPC error
or a tool result marked `isError`, and the server must still answer a
well-formed `ping` afterwards. A crash, hang, dropped connection, or
silent success fails.

- **Proves:** this server, for the sampled tool, answers broken
  input with structured errors and survives.
- **Does not prove:** every tool behaves this way; only the first
  advertised tool is sampled.

### `errors.unknown_tool` (medium)

Calls a tool name the server never advertised. It must return a
structured error, and the server must stay responsive.

- **Proves:** the server does not guess, substitute, or crash when
  asked for a tool it does not have.
- **Does not prove:** anything about the behaviour of tools it does
  advertise.

### `security.description_poisoning` (high)

Pattern-scans tool, resource, and prompt descriptions and metadata
for instruction-like text aimed at the model. Strong patterns
(instruction override, concealment from the user, exfiltration,
system-prompt extraction) fail; weak signals (routing pressure,
credential mentions, bare URLs) warn. Findings quote the offending
text so a reviewer can judge.

- **Proves:** text matching known poisoning patterns is present (or
  absent) in the metadata as served that day.
- **Does not prove:** intent. Some instruction-like text is
  legitimate documentation, which is why weak signals only warn. And
  pattern matching cannot prove a negative: obfuscated or novel
  phrasing can evade the patterns.

### `security.output_injection` (high)

Calls tools with benign sample arguments and pattern-scans the
outputs with the same strong/weak split as description poisoning.
This is the indirect prompt-injection delivery channel: content a
tool returns that tries to steer the model.

- **Proves:** what the sampled calls returned, on that day, matched
  (or did not match) the patterns.
- **Does not prove:** that no output can ever carry an injection.
  The harness only elicits outputs it can synthesise arguments for;
  stateful tools, or payloads that need specific argument values,
  may never trigger during a scan.

### `security.output_bounds` (medium)

Measures the largest single-call output elicited during the scan.
Over 32,768 characters warns; over 131,072 characters (128 KiB)
fails: that is an unbounded output, a context-flooding risk.

- **Proves:** the largest output the harness actually elicited.
- **Does not prove:** an upper bound on what the server can return
  for arguments the harness did not try.

### `security.read_tool_mutation` (medium)

Calls each read-named tool (names starting `get_`, `list_`, `read_`,
and similar) twice with identical arguments. Differing outputs warn:
that is the observable signature of a read that mutates state.

- **Proves:** whether read-named tools returned identical output for
  identical calls, at that moment.
- **Does not prove:** mutation when it warns (legitimately
  time-varying data — a clock, a live directory — also differs), or
  purity when it passes (a mutation that happens to return the same
  output twice is invisible to this probe). This is the most
  judgement-dependent check in the pack, and its warns should always
  be read as "look here", never as a verdict.

### `security.remote_auth` (medium)

For an SSE target, warns that MCPProbe does not yet actively test
whether the endpoint demands authentication, and states the exposure
plainly. For a stdio target, passes by construction: the server is a
local process the user launched under their own account, so remote
authentication does not apply, and the detail says so.

- **Proves:** nothing about a remote server's auth today; the warn
  is an explicit statement of an untested surface.
- **Does not prove:** that a stdio server is "secure" — only that
  this particular question does not apply to it.

## Known limits

- **One scan is a snapshot, not a verdict.** Results are single-run.
  The filesystem record shows why this matters: in the recorded run,
  `security.read_tool_mutation` warned because the read tools'
  outputs differed between identical calls against a live scratch
  directory; a re-run against a static directory passed the same
  check. Nothing about the server changed — the environment did.
  Treat every row in the results table as "measured once, on this
  date, against this version", and re-scan before acting on a warn.
- **Sampled coverage.** The error and output probes sample: the
  first advertised tool for malformed calls, and schema-synthesised
  arguments for output probes. Coverage is deliberate and
  reproducible, not exhaustive.
- **Pattern-based detection.** The security probes match known
  phrasing families. They are conservative by design (strong patterns
  fail, weak signals warn), and they cannot prove the absence of
  novel or obfuscated attacks.
- **One protocol version, one transport.** Scans offer protocol
  version `2024-11-05` over stdio. SSE/HTTP transport is not
  implemented, and reports for remote targets say so instead of
  guessing.
- **No score.** MCPProbe reports per-check results and counts; it
  does not grade servers A–F. A weighted scoring rubric over this
  report shape lives in the companion project
  [ServerScore](https://github.com/kundurukarthiksai-creator/serverscore),
  so the measurement and the judgement stay in separate places.
