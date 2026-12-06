"""Mutation testing of a task's hidden tests.

Mutants are derived mechanically from the reference solution:
  * hunk reverts: undo one hunk of the solution diff (feature partially missing);
  * operator mutants on lines the solution added: flipped comparisons, swapped
    boolean operators/constants, removed negations, shifted integer constants.
A mutant is *killed* when at least one feature test fails against it.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass
from pathlib import Path

from .log import log

HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")

OPERATORS = [
    (r" == ", " != "), (r" != ", " == "),
    (r" <= ", " < "), (r" >= ", " > "),
    (r" < ", " <= "), (r" > ", " >= "),
    (r" and ", " or "), (r" or ", " and "),
    (r"\bTrue\b", "False"), (r"\bFalse\b", "True"),
    (r"\bnot ", ""), (r" is not ", " is "), (r" is None", " is not None"),
    (r"(?<![\w.])1(?![\w.])", "2"), (r"(?<![\w.])0(?![\w.])", "1"),
    (r" \+ ", " - "), (r" - ", " + "),
    (r"\.lower\(\)", ".upper()"), (r"\.startswith\(", ".endswith("),
    (r"\bmin\(", "max("), (r"\bmax\(", "min("),
    (r"\bcontinue\b", "break"), (r"\bbreak\b", "continue"),
]


@dataclass
class Mutant:
    path: str
    content: str
    description: str


def parse_diff(diff: str) -> dict[str, list[dict]]:
    """file -> hunks with old/new line lists and new-side start line."""
    files: dict[str, list[dict]] = {}
    current = None
    hunk = None
    for line in diff.splitlines():
        if line.startswith("+++ "):
            path = line[4:].strip()
            current = path[2:] if path.startswith("b/") else None
            if current:
                files.setdefault(current, [])
            continue
        if line.startswith("--- ") or line.startswith("diff --git") or line.startswith("index "):
            continue
        m = HUNK_RE.match(line)
        if m and current:
            hunk = {"new_start": int(m.group(3)), "old": [], "new": [], "added": []}
            files[current].append(hunk)
            continue
        if hunk is None or current is None:
            continue
        if line.startswith("+"):
            hunk["added"].append(len(hunk["new"]))
            hunk["new"].append(line[1:])
        elif line.startswith("-"):
            hunk["old"].append(line[1:])
        elif line.startswith(" ") or line == "":
            hunk["old"].append(line[1:] if line else "")
            hunk["new"].append(line[1:] if line else "")
    return files


def _is_code(line: str) -> bool:
    """Skip blank lines, comments, docstrings/strings, decorators and class headers."""
    s = line.strip()
    return bool(s) and not s.startswith(("#", '"', "'", "@", "class "))


def generate(wt: Path, diff: str, seed: str, limit: int) -> list[Mutant]:
    files = parse_diff(diff)
    hunk_mutants: list[Mutant] = []
    op_mutants: list[Mutant] = []
    for path, hunks in files.items():
        if not path.startswith("src/") or not path.endswith(".py"):
            continue
        original = (wt / path).read_text(encoding="utf-8")
        lines = original.split("\n")
        for hi, h in enumerate(hunks):
            if not h["added"]:
                continue
            start = h["new_start"] - 1
            reverted = lines[:start] + h["old"] + lines[start + len(h["new"]):]
            hunk_mutants.append(Mutant(path, "\n".join(reverted), f"revert hunk #{hi + 1} of {path} (line {h['new_start']})"))
            for idx in h["added"]:
                ln = start + idx
                src = lines[ln]
                if not _is_code(src):
                    continue
                code, _, comment = src.partition("  #")
                for pat, rep in OPERATORS:
                    if re.search(pat, code):
                        mutated = re.sub(pat, rep, code, count=1)
                        if mutated == code:
                            continue
                        new_lines = list(lines)
                        new_lines[ln] = mutated + (("  #" + comment) if comment else "")
                        op_mutants.append(Mutant(
                            path, "\n".join(new_lines),
                            f"{path}:{ln + 1}: `{code.strip()[:70]}` -> `{mutated.strip()[:70]}`",
                        ))
    rng = random.Random(seed)
    rng.shuffle(hunk_mutants)
    rng.shuffle(op_mutants)
    chosen = hunk_mutants[: max(2, limit // 3)]
    chosen += op_mutants[: limit - len(chosen)]
    # Keep only mutants that still compile (syntax errors are not interesting).
    valid = []
    for m in chosen:
        try:
            compile(m.content, m.path, "exec")
            valid.append(m)
        except SyntaxError:
            continue
    return valid


def run(wt: Path, runner, diff: str, test_path: str, seed: str, limit: int) -> dict:
    mutants = generate(wt, diff, seed, limit)
    results = []
    originals: dict[str, str] = {}
    try:
        for m in mutants:
            p = wt / m.path
            originals.setdefault(m.path, p.read_text(encoding="utf-8"))
            p.write_text(m.content, encoding="utf-8", newline="\n")
            r = runner.run_tests(wt, [test_path], timeout=300)
            p.write_text(originals[m.path], encoding="utf-8", newline="\n")
            feature = {k: v for k, v in r.outcomes.items() if k.startswith(test_path)}
            failing = sorted(k for k, v in feature.items() if v != "passed")
            killed = r.timed_out or r.exit_code != 0 or bool(failing) or not feature
            results.append({
                "mutant": m.description,
                "killed": killed,
                "killed_by": failing[:3],
                "timed_out": r.timed_out,
            })
    finally:
        for path, text in originals.items():
            (wt / path).write_text(text, encoding="utf-8", newline="\n")
    total = len(results)
    killed = sum(r["killed"] for r in results)
    score = killed / total if total else 0.0
    log.info(f"mutation: {killed}/{total} killed (score {score:.2f})")
    return {"total": total, "killed": killed, "score": round(score, 3), "mutants": results}
