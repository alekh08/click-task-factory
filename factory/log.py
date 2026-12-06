"""Tiny console + file logger."""

from __future__ import annotations

import sys
import time
from pathlib import Path


class _Log:
    def __init__(self) -> None:
        self.file: Path | None = None

    def set_file(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.file = path

    def _emit(self, level: str, msg: str) -> None:
        line = f"{time.strftime('%H:%M:%S')} {level:5} {msg}"
        print(line, file=sys.stderr, flush=True)
        if self.file:
            with open(self.file, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")

    def info(self, msg: str) -> None:
        self._emit("INFO", msg)

    def warn(self, msg: str) -> None:
        self._emit("WARN", msg)

    def error(self, msg: str) -> None:
        self._emit("ERROR", msg)

    def step(self, msg: str) -> None:
        self._emit("STEP", f"== {msg}")


log = _Log()
