"""Parse and apply the SEARCH/REPLACE edit format produced by the LLM."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

FILE_RE = re.compile(r"^### (NEW FILE|FILE):\s*(\S+)\s*$")


@dataclass
class Edit:
    path: str
    search: str
    replace: str


@dataclass
class NewFile:
    path: str
    content: str


@dataclass
class Parsed:
    sections: dict[str, str] = field(default_factory=dict)
    edits: list[Edit] = field(default_factory=list)
    new_files: list[NewFile] = field(default_factory=list)


def split_sections(text: str) -> dict[str, str]:
    """Split on top-level '## NAME' headings (SPEC / SOLUTION / TESTS)."""
    sections: dict[str, list[str]] = {}
    current = None
    for line in text.splitlines():
        m = re.match(r"^## (SPEC|SOLUTION|TESTS)\b", line.strip())
        if m:
            current = m.group(1)
            sections[current] = []
            continue
        if current:
            sections[current].append(line)
    return {k: "\n".join(v).strip("\n") for k, v in sections.items()}


def parse_blocks(text: str) -> tuple[list[Edit], list[NewFile]]:
    edits: list[Edit] = []
    new_files: list[NewFile] = []
    lines = text.splitlines()
    i = 0
    path = None
    kind = None
    while i < len(lines):
        line = lines[i]
        m = FILE_RE.match(line.strip())
        if m:
            kind, path = m.group(1), m.group(2).strip("`")
            i += 1
            continue
        stripped = line.strip()
        if stripped.startswith("<<<<<<< SEARCH") and path:
            search, i = _collect(lines, i + 1, "=======")
            replace, i = _collect(lines, i, ">>>>>>> REPLACE")
            edits.append(Edit(path, search, replace))
            continue
        if stripped.startswith("<<<<<<< CONTENT") and path:
            content, i = _collect(lines, i + 1, ">>>>>>> END")
            new_files.append(NewFile(path, content + "\n"))
            continue
        i += 1
    return edits, new_files


def _collect(lines: list[str], i: int, terminator: str) -> tuple[str, int]:
    buf = []
    while i < len(lines) and lines[i].strip() != terminator:
        buf.append(lines[i])
        i += 1
    if i >= len(lines):
        raise EditError(f"unterminated block: expected {terminator!r}")
    return "\n".join(buf), i + 1


def parse(text: str) -> Parsed:
    sections = split_sections(text)
    body = "\n".join(sections.get(k, "") for k in ("SOLUTION", "TESTS")) or text
    edits, new_files = parse_blocks(body)
    return Parsed(sections, edits, new_files)


class EditError(ValueError):
    pass


def apply(root: Path, edits: list[Edit], new_files: list[NewFile], allowed) -> list[str]:
    """Apply edits; return a list of human-readable problems (empty = success)."""
    problems: list[str] = []
    for nf in new_files:
        if not allowed(nf.path):
            problems.append(f"refused to write {nf.path}: path not allowed")
            continue
        p = root / nf.path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(nf.content, encoding="utf-8", newline="\n")
    for e in edits:
        if not allowed(e.path):
            problems.append(f"refused to edit {e.path}: path not allowed")
            continue
        p = root / e.path
        if not p.exists():
            if e.search.strip() == "":
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(e.replace + "\n", encoding="utf-8", newline="\n")
                continue
            problems.append(f"{e.path}: file does not exist")
            continue
        text = p.read_text(encoding="utf-8")
        new = _replace_once(text, e.search, e.replace)
        if new is None:
            snippet = e.search.strip().splitlines()[0][:100] if e.search.strip() else "<empty>"
            count = text.count(e.search)
            why = "matches multiple places" if count > 1 else "not found"
            problems.append(f"{e.path}: SEARCH block {why} (first line: {snippet!r})")
            continue
        p.write_text(new, encoding="utf-8", newline="\n")
    return problems


def _replace_once(text: str, search: str, replace: str) -> str | None:
    if search and text.count(search) == 1:
        return text.replace(search, replace, 1)
    # Fallback: tolerate trailing-whitespace differences, line by line.
    t_lines = text.split("\n")
    s_lines = search.split("\n")
    while s_lines and not s_lines[-1].strip():
        s_lines.pop()
    while s_lines and not s_lines[0].strip():
        s_lines.pop(0)
    if not s_lines:
        return None
    norm = [l.rstrip() for l in s_lines]
    hits = [
        i for i in range(len(t_lines) - len(norm) + 1)
        if [l.rstrip() for l in t_lines[i:i + len(norm)]] == norm
    ]
    if len(hits) != 1:
        return None
    i = hits[0]
    return "\n".join(t_lines[:i] + replace.split("\n") + t_lines[i + len(norm):])


def extract_json(text: str):
    m = re.search(r"```json\s*(.*?)```", text, re.S)
    raw = m.group(1) if m else text
    raw = raw.strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # last resort: first [...] or {...} span
        for open_, close in (("[", "]"), ("{", "}")):
            a, b = raw.find(open_), raw.rfind(close)
            if a != -1 and b > a:
                try:
                    return json.loads(raw[a:b + 1])
                except json.JSONDecodeError:
                    continue
        raise
