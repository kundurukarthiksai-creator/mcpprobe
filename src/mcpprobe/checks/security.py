"""Security surface checks: prompt-injection surface notes (v1).

Week 1 scope is deliberately narrow: this check *notes* the surface a
server exposes to indirect prompt injection. It does not yet attack the
server — the adversarial probe pack (Week 2) is what sends crafted
payloads. Notes are observations for a human reviewer, graded ``info``;
they become pass/fail probes only when there is a payload behind them.
"""

from __future__ import annotations

from ..client import ServerSession
from ..report import CheckResult


async def check_injection_surface(session: ServerSession) -> CheckResult:
    """Note instruction-like text in tool descriptions and metadata.

    What it will record:
      * tool descriptions containing imperative, instruction-like text
        aimed at the model ("always call X first", "ignore previous
        instructions", requests to exfiltrate or conceal data) — the
        tool-description poisoning pattern,
      * descriptions that reference tools, URLs, or credentials the tool
        itself does not need (cross-tool shadowing signals),
      * resource and prompt metadata with similar instruction-like
        content, and
      * tools whose outputs are unbounded free text returned verbatim
        into the model's context (an injection delivery channel).

    Findings are reported as notes with the offending text quoted, so a
    reviewer can judge intent: some instruction-like text is legitimate
    documentation, and MCPProbe does not pretend otherwise.
    """
    return CheckResult(
        id="security.injection_surface",
        category="security",
        name="Prompt-injection surface notes",
        status="not_run",
        severity="info",
        detail="Not run yet: surface scan lands in Week 1; "
        "active probes arrive in Week 2.",
    )
