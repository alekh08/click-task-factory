"""pytest plugin: record the outcome of every test node id as JSON.

Used both by the factory (while generating/validating tasks) and by the
in-task grader, so generation-time validation and Harbor grading agree exactly.

Output path: $CTF_RESULTS. Outcomes: "passed", "failed", "skipped".
Collection errors are recorded under the key "__collection_errors__".
"""

from __future__ import annotations

import json
import os

_results: dict[str, str] = {}
_collection_errors: list[str] = []


def pytest_collectreport(report):
    if report.failed:
        _collection_errors.append(report.nodeid)


def pytest_runtest_logreport(report):
    nodeid = report.nodeid
    prev = _results.get(nodeid)
    if report.failed:
        _results[nodeid] = "failed"
    elif report.when == "call":
        if prev != "failed":
            _results[nodeid] = "passed" if report.passed else "skipped"
    elif report.skipped and prev is None:
        _results[nodeid] = "skipped"


def pytest_sessionfinish(session, exitstatus):
    path = os.environ.get("CTF_RESULTS")
    if not path:
        return
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(
            {"tests": _results, "__collection_errors__": _collection_errors},
            fh,
            indent=0,
            sort_keys=True,
        )
