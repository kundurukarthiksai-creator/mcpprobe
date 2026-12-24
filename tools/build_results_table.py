#!/usr/bin/env python3
"""Regenerate the README results table from the recorded scans.

The rows of the "Results so far" table in ``README.md`` are derived
from the JSON records in ``examples/`` -- never edited by hand. Run
this tool after recording a new scan (or re-running an old one) and
commit the README change in the same commit as the records::

    python3 tools/build_results_table.py            # rewrite README.md
    python3 tools/build_results_table.py --check    # exit 1 if stale

Where each column comes from:

* **Server** and **Scanned** -- the record's filename,
  ``server-<name>-<YYYY-MM-DD>.json``. The date is the day the scan
  was run (the recorder's local date), which is why it comes from the
  filename and not from the record's UTC ``generated_at`` timestamp.
* **Version** -- what the server itself reported in its ``initialize``
  result, read out of the handshake check's detail text. When the
  handshake never completed (the sqlite crash record), the fallback is
  the first version-shaped token on the ``Date:`` line of the sibling
  text report, which is where the recorder noted the installed
  package version. If neither source yields a version, the tool fails
  loudly rather than printing a guess.
* **Pass / Warn / Fail / Not run** -- the record's ``summary`` block,
  recomputed from the per-check statuses before use, so a record
  whose summary disagrees with its own checks is rejected here too.
* **Record** -- links to the JSON record and its text sibling.

Rows are sorted by scan date, then server name. The table lives
between ``<!-- results-table:start -->`` and
``<!-- results-table:end -->`` markers in the README; the tool
replaces only the lines between them.

Standard library only, like the rest of the project.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"
README = ROOT / "README.md"

START = "<!-- results-table:start -->"
END = "<!-- results-table:end -->"

_STEM_RE = re.compile(r"^server-(?P<name>.+)-(?P<date>\d{4}-\d{2}-\d{2})$")
_HANDSHAKE_VERSION_RE = re.compile(r"version '([^']+)'")
_VERSION_TOKEN_RE = re.compile(r"\b\d{4}\.\d+\.\d+\b|\b\d+\.\d+\.\d+\b")

HEADER = (
    "| Server | Version | Scanned | Pass | Warn | Fail | Not run | Record |"
)
SEPARATOR = "|---|---|---|---|---|---|---|---|"


def _version_from_handshake(record: dict) -> str | None:
    for check in record["checks"]:
        if check["id"] == "protocol.handshake" and check["status"] == "pass":
            match = _HANDSHAKE_VERSION_RE.search(check["detail"])
            if match:
                return match.group(1)
    return None


def _version_from_text_header(text_path: Path) -> str | None:
    for line in text_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("Date:"):
            match = _VERSION_TOKEN_RE.search(line)
            if match:
                return match.group(0)
    return None


def parse_record(json_path: Path) -> dict:
    """Extract one results-table row from a recorded scan."""
    match = _STEM_RE.match(json_path.stem)
    if not match:
        raise ValueError(f"unrecognised example filename: {json_path.name}")
    record = json.loads(json_path.read_text(encoding="utf-8"))

    counts = {"pass": 0, "fail": 0, "warn": 0, "not_run": 0}
    for check in record["checks"]:
        counts[check["status"]] += 1
    summary = record["summary"]
    if summary["total"] != len(record["checks"]) or any(
        summary[status] != count for status, count in counts.items()
    ):
        raise ValueError(
            f"{json_path.name}: summary disagrees with per-check statuses"
        )

    version = _version_from_handshake(record)
    if version is None:
        version = _version_from_text_header(json_path.with_suffix(".txt"))
    if version is None:
        raise ValueError(
            f"{json_path.name}: no version found in handshake detail "
            "or text-report header; refusing to guess"
        )

    return {
        "stem": json_path.stem,
        "name": match.group("name"),
        "date": match.group("date"),
        "version": version,
        **counts,
    }


def build_table(examples_dir: Path = EXAMPLES) -> str:
    """Render the full results table from the records in ``examples_dir``."""
    rows = [parse_record(path) for path in sorted(examples_dir.glob("server-*.json"))]
    rows.sort(key=lambda row: (row["date"], row["name"]))
    lines = [HEADER, SEPARATOR]
    for row in rows:
        stem = row["stem"]
        lines.append(
            f"| {row['name']} | {row['version']} | {row['date']} "
            f"| {row['pass']} | {row['warn']} | {row['fail']} | {row['not_run']} "
            f"| [JSON](examples/{stem}.json) · [text](examples/{stem}.txt) |"
        )
    return "\n".join(lines)


def render_table_into(readme_text: str, table: str) -> str:
    """Return ``readme_text`` with the marked table replaced by ``table``."""
    lines = readme_text.splitlines()
    try:
        start = lines.index(START)
        end = lines.index(END)
    except ValueError:
        raise ValueError(
            f"README is missing the {START} / {END} markers"
        ) from None
    if end <= start:
        raise ValueError("results-table markers are out of order")
    new_lines = lines[: start + 1] + table.splitlines() + lines[end:]
    return "\n".join(new_lines) + "\n"


def extract_table(readme_text: str) -> str:
    """Return the table currently between the README markers."""
    lines = readme_text.splitlines()
    start = lines.index(START)
    end = lines.index(END)
    return "\n".join(lines[start + 1 : end])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Regenerate the README results table from examples/."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit 1 without writing if the README table is stale",
    )
    parser.add_argument("--examples", type=Path, default=EXAMPLES)
    parser.add_argument("--readme", type=Path, default=README)
    args = parser.parse_args(argv)

    table = build_table(args.examples)
    readme_text = args.readme.read_text(encoding="utf-8")
    updated = render_table_into(readme_text, table)
    if updated == readme_text:
        print("results table is up to date")
        return 0
    if args.check:
        print("results table is STALE: run tools/build_results_table.py")
        return 1
    args.readme.write_text(updated, encoding="utf-8")
    print(f"results table regenerated in {args.readme}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
