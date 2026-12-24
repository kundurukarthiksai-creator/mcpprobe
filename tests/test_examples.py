"""The recorded scans in ``examples/`` are the project's public evidence.

These tests keep that evidence honest: every JSON record must parse,
its summary must match the per-check statuses it stores, its sibling
text file must carry the same counts, and the results table in the
README must match the records exactly. If a scan is re-run and the
record changes, the README has to change with it, in the same commit.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
README = Path(__file__).resolve().parent.parent / "README.md"


def _records() -> dict[str, dict]:
    records = {}
    for path in sorted(EXAMPLES.glob("server-*.json")):
        records[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    return records


def test_examples_exist():
    assert len(_records()) >= 7, "expected at least 7 recorded server scans"


def test_record_summaries_match_checks():
    for stem, record in _records().items():
        counts = {"pass": 0, "fail": 0, "warn": 0, "not_run": 0}
        for check in record["checks"]:
            counts[check["status"]] += 1
        summary = record["summary"]
        assert summary["total"] == len(record["checks"]), stem
        for status, count in counts.items():
            assert summary[status] == count, f"{stem}: {status}"


def test_text_sibling_matches_json():
    for stem, record in _records().items():
        text = (EXAMPLES / f"{stem}.txt").read_text(encoding="utf-8")
        s = record["summary"]
        expected = (
            f"{s['total']} total, {s['pass']} pass, {s['fail']} fail, "
            f"{s['warn']} warn, {s['not_run']} not run"
        )
        assert expected in text, f"{stem}: text report disagrees with JSON"


def test_readme_table_matches_records():
    readme = README.read_text(encoding="utf-8")
    for stem, record in _records().items():
        s = record["summary"]
        row_counts = f"| {s['pass']} | {s['warn']} | {s['fail']} | {s['not_run']} |"
        assert row_counts in readme, f"{stem}: README table is stale"
        assert f"examples/{stem}.json" in readme, f"{stem}: not linked"
