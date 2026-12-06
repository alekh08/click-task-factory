"""Render the files in factory/templates with values from factory.toml."""

from __future__ import annotations

from pathlib import Path

TEMPLATES = Path(__file__).parent / "templates"


def values(cfg) -> dict[str, str]:
    return {
        "repo_name": cfg.repo["name"],
        "repo_url": cfg.repo["url"],
        "base_commit": cfg.base_commit,
        "base_ref": cfg.repo["base_ref"],
        "base_image": cfg.env["base_image"],
        "pytest_version": cfg.env["pytest_version"],
        "agent_user": cfg.env["agent_user"],
    }


def render(name: str, cfg) -> str:
    text = (TEMPLATES / name).read_text(encoding="utf-8")
    for key, val in values(cfg).items():
        text = text.replace("{" + key + "}", val)
    return text
