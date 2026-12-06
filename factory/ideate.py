"""Stage 1: propose candidate features, check novelty, select a diverse set."""

from __future__ import annotations

import json
import re

from . import prompts
from .edits import extract_json
from .log import log

REQUIRED = {"id", "title", "category", "summary", "behaviour_rules", "public_api", "files", "new_identifiers"}


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:48]


def _tokens(idea: dict) -> set[str]:
    text = " ".join([idea["title"], idea["summary"], *idea["behaviour_rules"]]).lower()
    stop = {"the", "a", "an", "to", "of", "and", "or", "is", "in", "be", "it", "with", "for", "when", "that", "on", "if", "as", "by", "are", "not"}
    return {w for w in re.findall(r"[a-z_]{3,}", text) if w not in stop}


def jaccard(a: dict, b: dict) -> float:
    ta, tb = _tokens(a), _tokens(b)
    return len(ta & tb) / max(1, len(ta | tb))


def ideate(cfg, repo, llm, existing: list[dict], round_no: int = 0) -> list[dict]:
    taxonomy = "\n".join(f"- `{k}`: {v}" for k, v in prompts.TAXONOMY.items())
    existing_txt = "\n".join(f"- {e['id']}: {e['title']}" for e in existing) or "(none yet)"
    prompt = prompts.IDEATE.format(
        num_candidates=cfg.gen["num_candidates"],
        base_ref=cfg.repo["base_ref"],
        base_commit=cfg.base_commit,
        taxonomy=taxonomy,
        categories=", ".join(prompts.TAXONOMY),
        existing=existing_txt,
        api_map=repo.api_map(),
        changes=repo.recent_changes(),
    )
    comp = llm.complete(f"ideate/round{round_no}", prompts.SYSTEM, prompt)
    ideas = extract_json(comp.text)
    clean = []
    for idea in ideas:
        missing = REQUIRED - idea.keys()
        if missing:
            log.warn(f"dropping malformed idea {idea.get('id')}: missing {missing}")
            continue
        idea["id"] = slugify(idea["id"])
        idea["files"] = [f for f in idea["files"] if f.startswith("src/click/") and f.endswith(".py")]
        if not idea["files"]:
            log.warn(f"dropping {idea['id']}: touches no src/click files")
            continue
        clean.append(idea)
    log.info(f"ideation produced {len(clean)} well-formed candidates")
    return clean


def select(cfg, repo, ideas: list[dict], existing: list[dict], n: int) -> tuple[list[dict], list[dict]]:
    """Greedy diverse selection with mechanical novelty and similarity checks.

    Returns (selected, rejected) where each rejected idea carries a reason.
    """
    rejected = []
    pool = []
    taken_ids = {e["id"] for e in existing}
    for idea in ideas:
        if idea["id"] in taken_ids:
            rejected.append({**idea, "reject_reason": "duplicate id of an existing task"})
            continue
        hits = repo.upstream_has(idea["new_identifiers"])
        if hits:
            rejected.append({**idea, "reject_reason": f"identifiers already exist: {hits}"})
            continue
        if idea["category"] not in prompts.TAXONOMY:
            idea["category"] = "other"
        pool.append(idea)

    selected: list[dict] = []
    used_categories = {e.get("category") for e in existing}
    # Pass 1: unseen categories only; pass 2: allow repeats if still short.
    for allow_repeat in (False, True):
        for idea in pool:
            if len(selected) >= n or idea in selected:
                continue
            if not allow_repeat and idea["category"] in used_categories:
                continue
            sims = [jaccard(idea, other) for other in selected + existing if "title" in other]
            if sims and max(sims) > 0.35:
                if allow_repeat:
                    rejected.append({**idea, "reject_reason": f"too similar to a selected task (jaccard={max(sims):.2f})"})
                continue
            selected.append(idea)
            used_categories.add(idea["category"])
    for idea in pool:
        if idea not in selected and not any(r["id"] == idea["id"] for r in rejected):
            rejected.append({**idea, "reject_reason": "not needed (quota filled) or category already covered"})
    log.info("selected: " + ", ".join(f"{i['id']} [{i['category']}]" for i in selected))
    return selected, rejected


def diversity_matrix(tasks: list[dict]) -> dict:
    ids = [t["id"] for t in tasks]
    return {
        "ids": ids,
        "categories": {t["id"]: t["category"] for t in tasks},
        "files": {t["id"]: t["files"] for t in tasks},
        "jaccard": [[round(jaccard(a, b), 3) for b in tasks] for a in tasks],
    }


def dump(obj) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False)
