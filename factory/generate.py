"""Stage 2: turn one selected feature into a validated task.

implement -> validate -> (repair -> validate)* -> mutation test
          -> (strengthen tests -> validate -> mutation test)* -> instruction -> clarity review
"""

from __future__ import annotations

import json
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import edits as E
from . import mutate, prompts
from .docker_runner import tail
from .log import log


@dataclass
class Validation:
    ok: bool
    stage: str = ""
    failure: str = ""
    f2p: list[str] = field(default_factory=list)
    p2p: list[str] = field(default_factory=list)
    stats: dict = field(default_factory=dict)


class TaskBuilder:
    def __init__(self, cfg, repo, runner, llm, base_pass: set[str]):
        self.cfg = cfg
        self.repo = repo
        self.runner = runner
        self.llm = llm
        self.base_pass = base_pass

    # ------------------------------------------------------------ helpers
    @staticmethod
    def test_path_for(slug: str) -> str:
        return f"tests/test_feature_{slug.replace('-', '_')}.py"

    def _allowed(self, test_path: str):
        def ok(path: str) -> bool:
            return path == test_path or (
                path.startswith("src/click/") and path.endswith(".py") and ".." not in path
            )
        return ok

    def _files_block(self, wt: Path, files: list[str]) -> str:
        parts = []
        for rel in files:
            p = wt / rel
            if p.exists():
                parts.append(f"## {rel}\n```python\n{p.read_text(encoding='utf-8')}\n```")
        return "\n\n".join(parts)

    def _touched(self, wt: Path, feature: dict) -> list[str]:
        changed = [
            l.strip() for l in
            self.repo_git(wt, "diff", "--name-only", "HEAD", "--", "src").splitlines() if l.strip()
        ]
        files = list(dict.fromkeys(feature["files"] + changed + ["src/click/__init__.py"]))
        return [f for f in files if (wt / f).exists()]

    @staticmethod
    def repo_git(wt: Path, *args: str) -> str:
        from .repo import git
        return git(*args, cwd=wt, check=False)

    # ---------------------------------------------------------- validate
    def validate(self, wt: Path, test_path: str, base_wt: Path) -> Validation:
        tp = wt / test_path
        if not tp.exists():
            return Validation(False, "missing-tests", f"{test_path} was not written")
        # 1) solution + feature tests + full existing suite
        run = self.runner.run_tests(wt)
        feature = {k: v for k, v in run.outcomes.items() if k.startswith(test_path + "::")}
        if run.collection_errors:
            return Validation(False, "collection", "pytest collection errors:\n"
                              + "\n".join(run.collection_errors) + "\n" + tail(run.output))
        if len(feature) < self.cfg.gen["min_fail_to_pass"]:
            return Validation(False, "too-few-tests",
                              f"only {len(feature)} feature tests collected; need at least {self.cfg.gen['min_fail_to_pass']}")
        bad = sorted(k for k, v in feature.items() if v != "passed")
        if bad:
            return Validation(False, "solution-fails-tests",
                              "These feature tests do not pass with the reference solution:\n"
                              + "\n".join(bad) + "\n\npytest output (tail):\n" + tail(run.output))
        regressions = sorted(self.base_pass - run.passed())
        if regressions:
            return Validation(False, "regression",
                              f"{len(regressions)} existing tests that pass at the base commit now fail:\n"
                              + "\n".join(regressions[:40]) + "\n\npytest output (tail):\n" + tail(run.output))
        # 2) feature tests against the unmodified base commit
        probe_test = base_wt / test_path
        shutil.copy2(tp, probe_test)
        try:
            base_run = self.runner.run_tests(base_wt, [test_path], timeout=300)
        finally:
            probe_test.unlink(missing_ok=True)
        passing_at_base = sorted(k for k, v in base_run.outcomes.items() if v == "passed")
        if passing_at_base:
            return Validation(False, "tests-pass-at-base",
                              "These feature tests already PASS on the unmodified codebase, so they do not "
                              "test the new feature (make each one exercise new behaviour):\n"
                              + "\n".join(passing_at_base))
        # 3) flakiness re-run of the feature tests with the solution
        rerun = self.runner.run_tests(wt, [test_path], timeout=300)
        flaky = sorted(k for k in feature if rerun.outcomes.get(k) != "passed")
        if flaky:
            return Validation(False, "flaky", "Feature tests are not deterministic across runs:\n" + "\n".join(flaky))
        f2p = sorted(feature)
        p2p = sorted(k for k in (self.base_pass & run.passed()) if not k.startswith(test_path))
        return Validation(True, f2p=f2p, p2p=p2p, stats={
            "feature_tests": len(f2p),
            "regression_tests": len(p2p),
            "base_feature_outcomes": {"passed": 0, "not_passed": len(f2p),
                                      "collection_errors": len(base_run.collection_errors)},
        })

    # ------------------------------------------------------------- build
    def build(self, feature: dict) -> dict:
        slug = feature["id"]
        test_path = self.test_path_for(slug)
        allowed = self._allowed(test_path)
        wt = self.repo.worktree(slug)
        base_wt = self.repo.worktree(f"{slug}__base")
        history: list[dict] = []
        t0 = time.time()
        log.step(f"[{slug}] implement")

        example_name = "test_options.py"
        example = "\n".join((wt / "tests" / example_name).read_text(encoding="utf-8").splitlines()[:90])
        prompt = prompts.IMPLEMENT.format(
            base_ref=self.cfg.repo["base_ref"],
            feature_json=json.dumps(feature, indent=2),
            test_path=test_path,
            min_tests=8, max_tests=20,
            files=self._files_block(wt, list(dict.fromkeys(feature["files"] + ["src/click/__init__.py"]))),
            conftest=(wt / "tests" / "conftest.py").read_text(encoding="utf-8"),
            example_name=example_name,
            example=example,
        )
        comp = self.llm.complete(f"implement/{slug}", prompts.SYSTEM, prompt)
        parsed = E.parse(comp.text)
        spec = parsed.sections.get("SPEC", "").strip()
        problems = E.apply(wt, parsed.edits, parsed.new_files, allowed)
        validation = (Validation(False, "apply-edits", "\n".join(problems)) if problems
                      else self.validate(wt, test_path, base_wt))
        history.append({"round": 0, "stage": validation.stage or "ok", "ok": validation.ok})

        max_rounds = int(self.cfg.gen["max_repair_rounds"])
        mutation = None
        round_no = 0
        while True:
            if validation.ok:
                diff = self.repo.diff(wt, ["src"])
                mutation = mutate.run(wt, self.runner, diff, test_path, slug,
                                      int(self.cfg.gen["max_mutants_per_task"]))
                if mutation["score"] >= float(self.cfg.gen["min_mutation_score"]) or round_no >= max_rounds:
                    break
                survivors = [m["mutant"] for m in mutation["mutants"] if not m["killed"]]
                validation = Validation(False, "weak-tests-mutation",
                    f"Mutation score {mutation['score']:.2f} is below {self.cfg.gen['min_mutation_score']}. "
                    "The hidden tests still PASS against these deliberately broken versions of the solution; "
                    "add or sharpen tests (only for behaviour in the SPEC) so that each is detected. Keep the "
                    "solution unchanged unless it is wrong:\n- " + "\n- ".join(survivors))
            if round_no >= max_rounds:
                break
            round_no += 1
            log.step(f"[{slug}] repair round {round_no}: {validation.stage}")
            diff = self.repo.diff(wt, ["src"])
            prompt = prompts.REPAIR.format(
                test_path=test_path,
                feature_json=json.dumps(feature, indent=2),
                spec=spec,
                stage=validation.stage,
                failure=tail(validation.failure, 9000),
                diff=diff,
                tests=(wt / test_path).read_text(encoding="utf-8") if (wt / test_path).exists() else "(missing)",
                files=self._files_block(wt, self._touched(wt, feature)),
            )
            comp = self.llm.complete(f"repair/{slug}/{round_no}", prompts.SYSTEM, prompt)
            parsed = E.parse(comp.text)
            if parsed.sections.get("SPEC", "").strip():
                spec = parsed.sections["SPEC"].strip()
            problems = E.apply(wt, parsed.edits, parsed.new_files, allowed)
            validation = (Validation(False, "apply-edits", "\n".join(problems)) if problems
                          else self.validate(wt, test_path, base_wt))
            history.append({"round": round_no, "stage": validation.stage or "ok", "ok": validation.ok})

        if not validation.ok:
            log.error(f"[{slug}] failed validation after {round_no} repair rounds ({validation.stage})")
            return {"id": slug, "status": "failed", "stage": validation.stage,
                    "failure": tail(validation.failure, 4000), "history": history, "feature": feature}

        diff = self.repo.diff(wt, ["src"])
        tests_src = (wt / test_path).read_text(encoding="utf-8")

        log.step(f"[{slug}] instruction")
        instruction = self.llm.complete(f"instruction/{slug}", prompts.SYSTEM, prompts.INSTRUCTION.format(
            base_ref=self.cfg.repo["base_ref"], feature_json=json.dumps(feature, indent=2),
            spec=spec, diff=diff, tests=tests_src,
        )).text.strip()
        instruction = _strip_fence(instruction)

        log.step(f"[{slug}] clarity review")
        review_raw = self.llm.complete(f"review/{slug}", prompts.SYSTEM, prompts.REVIEW.format(
            instruction=instruction, tests=tests_src)).text
        try:
            review = E.extract_json(review_raw)
        except Exception:  # noqa: BLE001
            review = {"verdict": "unparsed", "gaps": [], "revised_instruction": ""}
        if review.get("verdict") == "revise" and review.get("revised_instruction", "").strip():
            instruction = _strip_fence(review["revised_instruction"].strip())

        return {
            "id": slug,
            "status": "ok",
            "feature": feature,
            "spec": spec,
            "test_path": test_path,
            "tests_src": tests_src,
            "solution_patch": diff,
            "instruction": instruction + "\n",
            "fail_to_pass": validation.f2p,
            "pass_to_pass": validation.p2p,
            "validation": validation.stats,
            "mutation": mutation,
            "review": {"verdict": review.get("verdict"), "gaps": review.get("gaps", [])},
            "history": history,
            "repair_rounds": round_no,
            "seconds": round(time.time() - t0),
        }


def _strip_fence(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else ""
        if t.rstrip().endswith("```"):
            t = t.rstrip()[:-3]
    return t.strip()
