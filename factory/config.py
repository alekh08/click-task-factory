"""Load factory.toml into a typed config object."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Config:
    raw: dict
    root: Path = ROOT

    # --- convenience accessors -------------------------------------------
    @property
    def repo(self) -> dict:
        return self.raw["repo"]

    @property
    def env(self) -> dict:
        return self.raw["environment"]

    @property
    def gen(self) -> dict:
        return self.raw["generation"]

    @property
    def llm(self) -> dict:
        return self.raw["llm"]

    @property
    def harbor(self) -> dict:
        return self.raw["harbor"]

    @property
    def base_commit(self) -> str:
        return self.repo["base_commit"]

    # --- paths -----------------------------------------------------------
    @property
    def work_dir(self) -> Path:
        return self.root / "work"

    @property
    def clone_dir(self) -> Path:
        return self.work_dir / "click"

    @property
    def cache_dir(self) -> Path:
        return self.root / "cache" / "llm"

    @property
    def output_dir(self) -> Path:
        custom = self.raw.get("paths", {}).get("output")
        return Path(custom).resolve() if custom else self.root / "output"

    @property
    def tasks_dir(self) -> Path:
        return self.output_dir / "tasks"

    @property
    def evidence_dir(self) -> Path:
        return self.output_dir / "evidence"

    @property
    def base_image_tag(self) -> str:
        return f"click-task-factory/base:{self.base_commit[:12]}"


def load_config(path: Path | None = None, overrides: dict | None = None) -> Config:
    path = path or ROOT / "factory.toml"
    with open(path, "rb") as fh:
        raw = tomllib.load(fh)
    # Environment variable overrides make judge runs easy:
    #   FACTORY_LLM_BACKEND=replay python -m factory run
    if os.environ.get("FACTORY_LLM_BACKEND"):
        raw["llm"]["backend"] = os.environ["FACTORY_LLM_BACKEND"]
    if os.environ.get("FACTORY_LLM_MODEL"):
        raw["llm"]["model"] = os.environ["FACTORY_LLM_MODEL"]
    for dotted, value in (overrides or {}).items():
        section, key = dotted.split(".", 1)
        raw.setdefault(section, {})[key] = value
    return Config(raw=raw)
