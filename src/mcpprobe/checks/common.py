"""Shared guard logic for checks.

Every check starts from the same question: did a scan actually happen?
:mfunc:`precheck` answers it. It returns a finished ``not_run``
:class:`~mcpprobe.report.CheckResult` when the session never attempted
a connection, or when the server never completed the handshake (in
which case the handshake check itself reports the ``fail`` and every
other check honestly stands down). When it returns ``None``, the check
may proceed against the live session.
"""

from __future__ import annotations

from ..client import ServerSession
from ..report import CheckResult


def precheck(
    session: ServerSession,
    *,
    id: str,
    category: str,
    name: str,
    severity: str,
) -> CheckResult | None:
    """Return a ``not_run`` result if the check cannot run, else None."""
    if not session.attempted:
        return CheckResult(
            id=id,
            category=category,
            name=name,
            status="not_run",
            severity=severity,
            detail="Not run: no connection to a server was attempted.",
        )
    if session.initialize_result is None:
        return CheckResult(
            id=id,
            category=category,
            name=name,
            status="not_run",
            severity=severity,
            detail=(
                "Not run: the server did not complete the initialize "
                f"handshake ({session.initialize_error or 'unknown error'})."
            ),
        )
    return None
