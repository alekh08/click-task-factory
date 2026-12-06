"""Git operations on the local click clone, plus a compact API map for prompts."""

from __future__ import annotations

import ast
import re
import shutil
import subprocess
import threading
from pathlib import Path

from .log import log

_GIT_LOCK = threading.Lock()  # worktree add/remove/diff touch the shared .git dir


def git(*args: str, cwd: Path | None = None, check: bool = True) -> str:
    proc = subprocess.run(
        ["git", "-c", "core.autocrlf=false", "-c", "core.safecrlf=false", *args],
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if check and proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout


class Repo:
    def __init__(self, cfg):
        self.cfg = cfg
        self.path: Path = cfg.clone_dir

    # ------------------------------------------------------------- set-up
    def ensure_clone(self) -> None:
        url = self.cfg.repo["url"]
        if not (self.path / ".git").exists():
            log.info(f"cloning {url} -> {self.path}")
            self.path.parent.mkdir(parents=True, exist_ok=True)
            git("clone", "--quiet", "-c", "core.autocrlf=false", url, str(self.path))
        git("config", "core.autocrlf", "false", cwd=self.path)
        git("fetch", "--quiet", "--tags", "origin", cwd=self.path, check=False)
        resolved = git("rev-parse", f"{self.cfg.repo['base_ref']}^{{commit}}", cwd=self.path).strip()
        if resolved != self.cfg.base_commit:
            raise RuntimeError(
                f"base_ref {self.cfg.repo['base_ref']} resolves to {resolved}, "
                f"expected base_commit {self.cfg.base_commit}"
            )
        git("checkout", "--quiet", "--force", self.cfg.base_commit, cwd=self.path)
        git("clean", "-fdxq", cwd=self.path)
        log.info(f"base commit {self.cfg.base_commit} ({self.cfg.repo['base_ref']}) checked out")

    # ---------------------------------------------------------- worktrees
    def worktree(self, name: str) -> Path:
        """Fresh worktree at the base commit for one candidate."""
        with _GIT_LOCK:
            return self._worktree(name)

    def _worktree(self, name: str) -> Path:
        wt = self.cfg.work_dir / "wt" / name
        if wt.exists():
            git("worktree", "remove", "--force", str(wt), cwd=self.path, check=False)
            shutil.rmtree(wt, ignore_errors=True)
        git("worktree", "prune", cwd=self.path, check=False)
        wt.parent.mkdir(parents=True, exist_ok=True)
        git("worktree", "add", "--quiet", "--detach", str(wt), self.cfg.base_commit, cwd=self.path)
        return wt

    @staticmethod
    def reset(wt: Path) -> None:
        git("checkout", "--quiet", "--force", "HEAD", "--", ".", cwd=wt)
        git("clean", "-fdq", "-e", ".ctf", cwd=wt)

    @staticmethod
    def diff(wt: Path, paths: list[str]) -> str:
        with _GIT_LOCK:
            git("add", "-N", "--", *paths, cwd=wt, check=False)  # include new files
            return git("diff", "--no-color", "--no-ext-diff", "HEAD", "--", *paths, cwd=wt)

    # ---------------------------------------------------------- context
    def read(self, rel: str) -> str:
        return (self.path / rel).read_text(encoding="utf-8")

    def source_files(self) -> list[str]:
        return sorted(
            p.relative_to(self.path).as_posix()
            for p in (self.path / "src" / "click").glob("*.py")
        )

    def api_map(self) -> str:
        """Signatures + first docstring line of every public class/function."""
        out: list[str] = []
        for rel in self.source_files():
            tree = ast.parse(self.read(rel))
            lines = [f"## {rel}"]
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and not node.name.startswith("_"):
                    lines.append(_sig(node, ""))
                    if isinstance(node, ast.ClassDef):
                        for sub in node.body:
                            if isinstance(sub, ast.FunctionDef) and (
                                not sub.name.startswith("_") or sub.name == "__init__"
                            ):
                                lines.append(_sig(sub, "    "))
            if len(lines) > 1:
                out.append("\n".join(lines))
        return "\n\n".join(out)

    def recent_changes(self, max_chars: int = 6000) -> str:
        p = self.path / "CHANGES.md"
        return p.read_text(encoding="utf-8")[:max_chars] if p.exists() else ""

    # ---------------------------------------------------------- novelty
    def upstream_has(self, identifiers: list[str]) -> list[str]:
        """Identifiers that already exist at base or on upstream main (src/ only)."""
        branch = self.cfg.repo.get("upstream_branch", "main")
        git("fetch", "--quiet", "origin", branch, cwd=self.path, check=False)
        refs = [self.cfg.base_commit]
        if git("rev-parse", "--verify", "--quiet", f"origin/{branch}", cwd=self.path, check=False).strip():
            refs.append(f"origin/{branch}")
        hits = []
        for ident in identifiers:
            ident = ident.strip()
            if len(ident) < 4:
                continue
            for ref in refs:
                out = git("grep", "-w", "-F", "-l", "-e", ident, ref, "--", "src", cwd=self.path, check=False)
                if out.strip():
                    hits.append(f"{ident} ({ref[:12]})")
                    break
        return hits


def _sig(node, indent: str) -> str:
    kind = "class" if isinstance(node, ast.ClassDef) else "def"
    if isinstance(node, ast.ClassDef):
        bases = ", ".join(ast.unparse(b) for b in node.bases)
        head = f"{indent}class {node.name}({bases})" if bases else f"{indent}class {node.name}"
    else:
        args = ast.unparse(node.args)
        args = re.sub(r"\s+", " ", args)
        if len(args) > 220:
            args = args[:220] + " ..."
        head = f"{indent}{kind} {node.name}({args})"
    doc = ast.get_docstring(node)
    if doc:
        head += f"  # {doc.strip().splitlines()[0][:110]}"
    return head
