"""Stage 4: Harbor validation matrix (nop -> 0.0, oracle -> 1.0) and lint."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .log import log

EXPECTED = {"nop": 0.0, "oracle": 1.0}


def harbor_cmd(cfg) -> str:
    cmd = cfg.harbor.get("command", "harbor")
    found = shutil.which(cmd)
    if found:
        return found
    # fall back to the harbor installed next to this interpreter (project venv)
    scripts = Path(sys.executable).parent
    for name in ("harbor.exe", "harbor"):
        if (scripts / name).exists():
            return str(scripts / name)
    raise RuntimeError("harbor CLI not found; pip install 'harbor==0.25.*'")


def _utf8_env() -> dict:
    """Harbor's rich console output needs UTF-8 when stdout is a pipe on Windows."""
    return dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1", NO_COLOR="1", TERM="dumb")


def _find_reward(out_dir: Path) -> tuple[float | None, dict]:
    """Locate the trial result.json Harbor wrote and extract the reward."""
    best = None
    for p in sorted(out_dir.rglob("result.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        vr = data.get("verifier_result") if isinstance(data, dict) else None
        if vr is not None or "trial_name" in data:
            best = (p, data)
            break
    if not best:
        return None, {}
    p, data = best
    vr = data.get("verifier_result") or {}
    rewards = vr.get("rewards") or {}
    reward = rewards.get("reward")
    info = {
        "result_path": str(p),
        "exception": (data.get("exception_info") or {}).get("exception_type")
        if isinstance(data.get("exception_info"), dict) else data.get("exception_info"),
    }
    return (float(reward) if reward is not None else None), info


def run_agent(cfg, task_dir: Path, agent: str, out_root: Path) -> dict:
    out_dir = out_root / task_dir.name / agent
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    cmd = [harbor_cmd(cfg), "run", "-p", str(task_dir), "-a", agent, "-k", "1",
           "-o", str(out_dir), "--no-delete", "-y"]
    log.info(f"harbor {agent}: {task_dir.name}")
    t0 = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=3600, env=_utf8_env())
    secs = round(time.time() - t0)
    (out_dir / "harbor_stdout.log").write_text(proc.stdout + "\n--- stderr ---\n" + proc.stderr, encoding="utf-8")
    reward, info = _find_reward(out_dir)
    ok = reward is not None and abs(reward - EXPECTED[agent]) < 1e-9
    log.info(f"harbor {agent}: {task_dir.name} reward={reward} expected={EXPECTED[agent]} "
             f"{'PASS' if ok else 'FAIL'} ({secs}s)")
    return {"agent": agent, "reward": reward, "expected": EXPECTED[agent], "pass": ok,
            "exit_code": proc.returncode, "seconds": secs, "command": " ".join(cmd[1:]), **info}


def lint(cfg, task_dir: Path) -> dict:
    proc = subprocess.run([harbor_cmd(cfg), "lint", str(task_dir)], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=_utf8_env())
    return {"exit_code": proc.returncode, "output": (proc.stdout + proc.stderr).strip()[-4000:]}


def validate_task(cfg, task_dir: Path, out_root: Path) -> dict:
    res = {"task": task_dir.name, "lint": lint(cfg, task_dir)}
    for agent in ("nop", "oracle"):
        res[agent] = run_agent(cfg, task_dir, agent, out_root)
    res["pass"] = res["nop"]["pass"] and res["oracle"]["pass"]
    return res
