"""Run the click test suite for a worktree inside Docker.

The image is built from the same Dockerfile template that every task's
environment/ uses, so generation-time validation sees exactly the
interpreter, dependencies and platform that Harbor will use.
"""

from __future__ import annotations

import json
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .log import log
from .templates_render import render

RUNTIME_DIR = Path(__file__).parent / "templates" / "runtime"


@dataclass
class TestRun:
    outcomes: dict[str, str]
    collection_errors: list[str]
    exit_code: int
    output: str
    timed_out: bool = False

    def passed(self) -> set[str]:
        return {k for k, v in self.outcomes.items() if v == "passed"}

    def failed(self) -> set[str]:
        return {k for k, v in self.outcomes.items() if v == "failed"}


def docker_path(p: Path) -> str:
    return str(p.resolve()).replace("\\", "/")


class DockerRunner:
    def __init__(self, cfg):
        self.cfg = cfg
        self.image = cfg.base_image_tag

    def ensure_image(self, rebuild: bool = False) -> None:
        have = subprocess.run(
            ["docker", "image", "inspect", self.image], capture_output=True
        ).returncode == 0
        if have and not rebuild:
            return
        log.info(f"building validation image {self.image}")
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "Dockerfile").write_text(render("environment.Dockerfile", self.cfg), encoding="utf-8")
            proc = subprocess.run(
                ["docker", "build", "-q", "-t", self.image, tmp],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
        if proc.returncode != 0:
            raise RuntimeError(f"docker build failed:\n{proc.stderr[-3000:]}")

    def run_tests(
        self,
        wt: Path,
        targets: list[str] | None = None,
        timeout: int = 900,
        quiet_output: bool = True,
    ) -> TestRun:
        """Run pytest on `targets` (default: whole tests/ dir) in the worktree."""
        ctf = wt / ".ctf"
        ctf.mkdir(exist_ok=True)
        res = ctf / "results.json"
        res.unlink(missing_ok=True)
        cmd = [
            "docker", "run", "--rm", "--network", "none",
            "-v", f"{docker_path(wt)}:/app",
            "-v", f"{docker_path(RUNTIME_DIR)}:/ctf:ro",
            "-e", "PYTHONPATH=/ctf",
            "-e", "CTF_RESULTS=/app/.ctf/results.json",
            "-e", "PYTHONDONTWRITEBYTECODE=1",
            "-w", "/app",
            self.image,
            "python", "-m", "pytest",
            "-p", "ctf_collector", "-p", "no:cacheprovider",
            "--continue-on-collection-errors",
            "-q", "-rfE", "--tb=short",
            *(targets or ["tests"]),
        ]
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout
            )
        except subprocess.TimeoutExpired as exc:
            return TestRun({}, [], -1, str(exc.stdout or "")[-4000:], timed_out=True)
        data = json.loads(res.read_text()) if res.exists() else {"tests": {}, "__collection_errors__": []}
        return TestRun(
            outcomes=data["tests"],
            collection_errors=data["__collection_errors__"],
            exit_code=proc.returncode,
            output=(proc.stdout + proc.stderr),
        )


def tail(text: str, n: int = 6000) -> str:
    return text if len(text) <= n else "...\n" + text[-n:]
