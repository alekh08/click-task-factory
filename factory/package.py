"""Stage 3: write a Harbor 0.25 task package from a validated task record."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from .templates_render import TEMPLATES, render

TOML_ESC = str.maketrans({"\\": "\\\\", '"': '\\"', "\n": " "})


def q(s: str) -> str:
    return '"' + str(s).translate(TOML_ESC) + '"'


def task_toml(cfg, rec: dict) -> str:
    f = rec["feature"]
    m = rec.get("mutation") or {}
    keywords = ", ".join(q(k) for k in ["click", "python", "feature", f["category"]])
    return f"""\
schema_version = "1.4"
source = {q(cfg.repo['url'].removesuffix('.git'))}
# The agent's source tree is collected after its run and re-materialised in the
# separate verifier container (clean checkout + hidden tests).
artifacts = [{{ source = "/app/src", exclude = ["__pycache__", "*.pyc"] }}]

[task]
name = {q('click-task-factory/' + rec['id'])}
version = "1.0.0"
description = {q(f['title'] + ': ' + f['summary'])}
authors = [{{ name = "click-task-factory" }}]
keywords = [{keywords}]

[metadata]
repo = {q(cfg.repo['name'])}
repo_url = {q(cfg.repo['url'])}
base_commit = {q(cfg.base_commit)}
base_ref = {q(cfg.repo['base_ref'])}
license = {q(cfg.repo['license'])}
language = "python"
test_runner = "pytest"
task_type = "feature"
category = {q(f['category'])}
difficulty = {q(f.get('difficulty', 'medium'))}
fail_to_pass_count = {len(rec['fail_to_pass'])}
pass_to_pass_count = {len(rec['pass_to_pass'])}
mutation_score = {m.get('score', 0.0)}
repair_rounds = {rec.get('repair_rounds', 0)}
generator = "click-task-factory 1.0"

[verifier]
timeout_sec = 900.0
environment_mode = "separate"

[agent]
timeout_sec = 1800.0
user = {q(cfg.env['agent_user'])}

[environment]
build_timeout_sec = 900.0
cpus = {int(cfg.env['cpus'])}
memory_mb = {int(cfg.env['memory_mb'])}
"""


def write_task(cfg, rec: dict) -> Path:
    task_dir = cfg.tasks_dir / f"click-{rec['id']}"
    if task_dir.exists():
        shutil.rmtree(task_dir)
    (task_dir / "environment").mkdir(parents=True)
    (task_dir / "solution").mkdir()
    (task_dir / "tests" / "feature").mkdir(parents=True)

    def w(rel: str, text: str) -> None:
        (task_dir / rel).write_text(text, encoding="utf-8", newline="\n")

    w("instruction.md", rec["instruction"])
    w("task.toml", task_toml(cfg, rec))
    w("environment/Dockerfile", render("environment.Dockerfile", cfg))
    w("solution/solve.sh", (TEMPLATES / "solve.sh").read_text(encoding="utf-8"))
    w("solution/solution.patch", rec["solution_patch"])
    w("tests/Dockerfile", render("verifier.Dockerfile", cfg))
    w("tests/test.sh", (TEMPLATES / "test.sh").read_text(encoding="utf-8"))
    w("tests/grader.py", (TEMPLATES / "runtime" / "grader.py").read_text(encoding="utf-8"))
    w("tests/ctf_collector.py", (TEMPLATES / "runtime" / "ctf_collector.py").read_text(encoding="utf-8"))
    w(f"tests/feature/{Path(rec['test_path']).name}", rec["tests_src"])
    w("tests/fail_to_pass.json", json.dumps(rec["fail_to_pass"], indent=2) + "\n")
    w("tests/pass_to_pass.json", json.dumps(rec["pass_to_pass"], indent=2) + "\n")
    return task_dir
