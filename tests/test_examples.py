"""The recorded scans in ``examples/`` are the project's public evidence.

These tests keep that evidence honest: every JSON record must parse,
its summary must match the per-check statuses it stores, its sibling
text file must carry the same counts, and the results table in the
README must be exactly what ``tools/build_results_table.py`` generates
from the records. If a scan is re-run and a record changes, regenerate
the table (``python3 tools/build_results_table.py``) and commit the
README change with the record.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"
README = ROOT / "README.md"
GENERATOR = ROOT / "tools" / "build_results_table.py"


def _load_generator():
    spec = importlib.util.spec_from_file_location(
        "build_results_table", GENERATOR
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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


def test_readme_table_matches_generated_table():
    generator = _load_generator()
    readme = README.read_text(encoding="utf-8")
    generated = generator.build_table(EXAMPLES)
    assert generator.extract_table(readme) == generated, (
        "README results table is stale: run "
        "tools/build_results_table.py and commit the result"
    )
