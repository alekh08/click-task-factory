"""In-task grader (runs inside the separate verifier container).

1. Copies the hidden feature tests into the repository's tests/ directory.
2. Runs the repository's own pytest suite plus the feature tests, recording
   per-node outcomes with the ctf_collector plugin.
3. Computes the reward with the hackathon rules:
     * any pass_to_pass (regression) test not passing -> 0.0
     * otherwise -> share of fail_to_pass (feature) tests that pass
     (all feature tests pass -> 1.0)
4. Writes /logs/verifier/reward.txt and a detailed grading.json.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

TESTS = Path("/tests")
APP = Path("/app")
LOGS = Path("/logs/verifier")
RESULTS = LOGS / "pytest_results.json"


def main() -> int:
    LOGS.mkdir(parents=True, exist_ok=True)
    f2p = json.loads((TESTS / "fail_to_pass.json").read_text())
    p2p = json.loads((TESTS / "pass_to_pass.json").read_text())

    # Hidden feature tests go next to the repo's own tests so they share conftest.py.
    for src in sorted((TESTS / "feature").glob("test_*.py")):
        shutil.copy2(src, APP / "tests" / src.name)
    for pyc in APP.rglob("__pycache__"):
        shutil.rmtree(pyc, ignore_errors=True)

    env = dict(os.environ, PYTHONPATH=str(TESTS), CTF_RESULTS=str(RESULTS), PYTHONDONTWRITEBYTECODE="1")
    cmd = [
        sys.executable, "-m", "pytest",
        "-p", "ctf_collector",
        "-p", "no:cacheprovider",
        "--continue-on-collection-errors",
        "-q", "-rfE", "--tb=short",
        "tests",
    ]
    print("$", " ".join(cmd), flush=True)
    proc = subprocess.run(cmd, cwd=APP, env=env, timeout=1500)
    print(f"pytest exit code: {proc.returncode}", flush=True)

    outcomes = json.loads(RESULTS.read_text())["tests"] if RESULTS.exists() else {}
    p2p_failed = [t for t in p2p if outcomes.get(t) != "passed"]
    f2p_passed = [t for t in f2p if outcomes.get(t) == "passed"]
    f2p_failed = [t for t in f2p if outcomes.get(t) != "passed"]

    if p2p_failed:
        reward = 0.0
    elif f2p:
        reward = len(f2p_passed) / len(f2p)
    else:
        reward = 0.0
    reward = round(reward, 4)

    report = {
        "reward": reward,
        "fail_to_pass": {"total": len(f2p), "passed": len(f2p_passed), "failed": f2p_failed},
        "pass_to_pass": {"total": len(p2p), "failed": p2p_failed[:200], "failed_count": len(p2p_failed)},
        "pytest_exit_code": proc.returncode,
    }
    (LOGS / "grading.json").write_text(json.dumps(report, indent=2))
    (LOGS / "reward.txt").write_text(f"{reward}\n")
    print(json.dumps({k: v for k, v in report.items() if k != "pass_to_pass"} |
                     {"pass_to_pass_failed": len(p2p_failed)}, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # never leave the verifier without a reward
        print(f"grader error: {exc!r}", flush=True)
        LOGS.mkdir(parents=True, exist_ok=True)
        (LOGS / "reward.txt").write_text("0\n")
        sys.exit(0)
