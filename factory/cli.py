"""Command-line entry point.

    python -m factory run                 # full pipeline (ideate -> build -> package -> harbor)
    python -m factory run --backend replay
    python -m factory harbor [TASK_DIR ...]
    python -m factory report
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import harbor_runner, ideate, package, report
from .config import load_config
from .docker_runner import DockerRunner
from .generate import TaskBuilder
from .llm import LLM
from .log import log
from .repo import Repo


def state_dir(cfg) -> Path:
    d = cfg.output_dir / "state"
    d.mkdir(parents=True, exist_ok=True)
    return d


def load_records(cfg, status: str | None = "ok") -> list[dict]:
    recs = []
    for p in sorted(state_dir(cfg).glob("task_*.json")):
        rec = json.loads(p.read_text(encoding="utf-8"))
        if status is None or rec.get("status") == status:
            recs.append(rec)
    return recs


def save_record(cfg, rec: dict) -> None:
    (state_dir(cfg) / f"task_{rec['id']}.json").write_text(
        json.dumps(rec, indent=1, ensure_ascii=False), encoding="utf-8")


def base_tests(cfg, repo: Repo, runner: DockerRunner) -> set[str]:
    """Run the existing suite at the base commit once; it must fully pass."""
    cache = state_dir(cfg) / "base_tests.json"
    if cache.exists():
        data = json.loads(cache.read_text(encoding="utf-8"))
        if data.get("base_commit") == cfg.base_commit and data.get("image") == cfg.env["base_image"]:
            return set(data["passed"])
    log.step("baseline: running existing test suite at the base commit")
    wt = repo.worktree("_baseline")
    run = runner.run_tests(wt)
    failed = sorted(run.failed())
    data = {
        "base_commit": cfg.base_commit,
        "image": cfg.env["base_image"],
        "passed": sorted(run.passed()),
        "failed": failed,
        "skipped": sorted(k for k, v in run.outcomes.items() if v == "skipped"),
        "summary": run.output.strip().splitlines()[-1] if run.output.strip() else "",
    }
    cache.write_text(json.dumps(data, indent=0), encoding="utf-8")
    log.info(f"baseline: {data['summary']}")
    if failed:
        raise SystemExit(f"base commit does not pass its own test suite: {failed[:10]}")
    return set(data["passed"])


def cmd_run(args) -> int:
    overrides = {}
    if args.backend:
        overrides["llm.backend"] = args.backend
    if args.model:
        overrides["llm.model"] = args.model
    if args.output:
        overrides["paths.output"] = args.output
    cfg = load_config(overrides=overrides)
    n = args.num_tasks or int(cfg.gen["num_tasks"])
    log.set_file(cfg.output_dir / "logs" / f"run-{time.strftime('%Y%m%d-%H%M%S')}.log")
    log.step(f"click-task-factory: {n} tasks, backend={cfg.llm['backend']} model={cfg.llm['model']}")

    repo = Repo(cfg)
    repo.ensure_clone()
    runner = DockerRunner(cfg)
    runner.ensure_image()
    base_pass = base_tests(cfg, repo, runner)
    llm = LLM(cfg)

    # --- stage 1: ideation + diverse selection -----------------------------------
    existing = [r["feature"] for r in load_records(cfg)] if args.continue_ else []
    if args.round is not None:
        round_no = args.round
    elif args.continue_:
        round_no = len(list(state_dir(cfg).glob("ideas_round*.json")))
    else:
        round_no = 0
    log.step(f"ideation round {round_no}")
    ideas = ideate.ideate(cfg, repo, llm, existing, round_no)
    selected, rejected = ideate.select(cfg, repo, ideas, existing, n)
    backups = [r for r in rejected if r["reject_reason"].startswith("not needed")]
    (state_dir(cfg) / f"ideas_round{round_no}.json").write_text(ideate.dump(
        {"round": round_no, "candidates": ideas, "selected": [s["id"] for s in selected],
         "rejected": [{"id": r["id"], "reason": r["reject_reason"]} for r in rejected]}), encoding="utf-8")

    # --- stage 2: build + validate each task (parallel) -----------------------
    builder = TaskBuilder(cfg, repo, runner, llm, base_pass)
    done: list[dict] = []

    def build(feature: dict) -> dict:
        prev = state_dir(cfg) / f"task_{feature['id']}.json"
        # Replay always rebuilds from scratch so the run proves reproducibility.
        if prev.exists() and not args.force and cfg.llm["backend"] != "replay":
            rec = json.loads(prev.read_text(encoding="utf-8"))
            if rec.get("status") == "ok":
                log.info(f"[{feature['id']}] already built; reusing (use --force to rebuild)")
                return rec
        try:
            rec = builder.build(feature)
        except Exception as exc:  # noqa: BLE001 - keep the factory running
            log.error(f"[{feature['id']}] crashed: {exc!r}")
            rec = {"id": feature["id"], "status": "failed", "stage": "crash", "failure": repr(exc), "feature": feature}
        save_record(cfg, rec)
        return rec

    queue = list(selected)
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = {pool.submit(build, f): f for f in queue}
        while futures:
            for fut in as_completed(list(futures)):
                futures.pop(fut)
                rec = fut.result()
                if rec["status"] == "ok":
                    done.append(rec)
                elif backups and len(done) + len(futures) < n:
                    # replace a failed candidate with the best unused one, keeping categories distinct
                    used = {r["feature"]["category"] for r in done} | {f["category"] for f in futures.values()}
                    backups.sort(key=lambda b: b["category"] in used)
                    nxt = backups.pop(0)
                    log.info(f"replacing failed {rec['id']} with backup {nxt['id']}")
                    futures[pool.submit(build, nxt)] = nxt
                break

    ok = [r for r in done if r["status"] == "ok"]
    log.step(f"built {len(ok)}/{n} tasks")

    # --- stage 3: package ------------------------------------------------------
    task_dirs = [package.write_task(cfg, r) for r in ok]
    for d in task_dirs:
        log.info(f"packaged {d.relative_to(cfg.root)}")

    # --- stage 4: Harbor validation matrix --------------------------------------
    if not args.skip_harbor:
        harbor_validate(cfg, task_dirs, args.jobs)
    report.write(cfg, llm.stats)
    return 0 if len(ok) >= n else 2


def harbor_validate(cfg, task_dirs: list[Path], jobs: int) -> list[dict]:
    out = cfg.evidence_dir / "harbor"
    out.mkdir(parents=True, exist_ok=True)
    results = []
    with ThreadPoolExecutor(max_workers=max(1, min(jobs, 3))) as pool:
        for res in pool.map(lambda d: harbor_runner.validate_task(cfg, d, cfg.output_dir / "harbor_runs"), task_dirs):
            (out / f"{res['task']}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
            results.append(res)
    return results


def cmd_harbor(args) -> int:
    cfg = load_config()
    log.set_file(cfg.output_dir / "logs" / f"harbor-{time.strftime('%Y%m%d-%H%M%S')}.log")
    dirs = [Path(p).resolve() for p in args.tasks] or sorted(
        p for p in cfg.tasks_dir.iterdir() if (p / "task.toml").exists())
    results = harbor_validate(cfg, dirs, args.jobs)
    report.write(cfg, None)
    return 0 if all(r["pass"] for r in results) else 1


def cmd_report(args) -> int:
    cfg = load_config()
    report.write(cfg, None)
    print(cfg.evidence_dir / "REPORT.md")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="factory", description="Click feature-task factory for Harbor 0.25")
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="generate, validate and package tasks")
    r.add_argument("--num-tasks", type=int)
    r.add_argument("--backend", choices=["claude-cli", "anthropic", "replay"])
    r.add_argument("--model")
    r.add_argument("--jobs", type=int, default=3)
    r.add_argument("--round", type=int, help="ideation round number (new rounds = new tasks)")
    r.add_argument("--continue", dest="continue_", action="store_true",
                   help="keep existing tasks and generate NEW ones in a fresh ideation round")
    r.add_argument("--force", action="store_true", help="rebuild tasks even if already built")
    r.add_argument("--skip-harbor", action="store_true")
    r.add_argument("--output", help="output directory (default: ./output)")
    r.set_defaults(func=cmd_run)

    h = sub.add_parser("harbor", help="run the Harbor nop/oracle validation matrix")
    h.add_argument("tasks", nargs="*")
    h.add_argument("--jobs", type=int, default=2)
    h.set_defaults(func=cmd_harbor)

    rp = sub.add_parser("report", help="rebuild output/evidence/REPORT.md")
    rp.set_defaults(func=cmd_report)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
