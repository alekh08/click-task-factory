"""Collect validation evidence into output/evidence/{summary.json,REPORT.md}."""

from __future__ import annotations

import json
import time
from pathlib import Path

from .ideate import diversity_matrix


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def cache_usage(cfg) -> dict:
    """Aggregate model usage from the record/replay cache (survives interrupted runs)."""
    calls, cost, secs, models = 0, 0.0, 0.0, {}
    for p in sorted(cfg.cache_dir.glob("*.json")):
        rec = json.loads(p.read_text(encoding="utf-8"))
        calls += 1
        cost += float(rec.get("cost_usd") or 0)
        secs += float(rec.get("duration_s") or 0)
        models[rec.get("model", "?")] = models.get(rec.get("model", "?"), 0) + 1
    return {"recorded_calls": calls, "cost_usd": round(cost, 2), "model_seconds": round(secs), "models": models}


def write(cfg, llm_stats: dict | None) -> Path:
    state = cfg.output_dir / "state"
    ev = cfg.evidence_dir
    ev.mkdir(parents=True, exist_ok=True)
    recs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(state.glob("task_*.json"))]
    ok = [r for r in recs if r.get("status") == "ok"]
    failed = [r for r in recs if r.get("status") != "ok"]
    harbor = {p.stem: _load(p) for p in sorted((ev / "harbor").glob("*.json"))} if (ev / "harbor").exists() else {}
    base = _load(state / "base_tests.json") or {}
    ideas = [_load(p) for p in sorted(state.glob("ideas_round*.json"))]

    rows = []
    for r in ok:
        name = f"click-{r['id']}"
        h = harbor.get(name) or {}
        m = r.get("mutation") or {}
        rows.append({
            "task": name,
            "category": r["feature"]["category"],
            "title": r["feature"]["title"],
            "f2p": len(r["fail_to_pass"]),
            "p2p": len(r["pass_to_pass"]),
            "mutation": f"{m.get('killed', 0)}/{m.get('total', 0)}",
            "mutation_score": m.get("score"),
            "repairs": r.get("repair_rounds", 0),
            "review": (r.get("review") or {}).get("verdict"),
            "review_gaps_fixed": len((r.get("review") or {}).get("gaps", [])),
            "nop": (h.get("nop") or {}).get("reward"),
            "oracle": (h.get("oracle") or {}).get("reward"),
            "harbor_pass": h.get("pass"),
            "lint_clean": (h.get("lint") or {}).get("exit_code") == 0 and not (h.get("lint") or {}).get("output"),
            "patch_lines": sum(1 for l in r["solution_patch"].splitlines() if l.startswith(("+", "-")) and not l.startswith(("+++", "---"))),
        })

    summary = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "repo": cfg.repo["name"],
        "base_commit": cfg.base_commit,
        "base_ref": cfg.repo["base_ref"],
        "baseline": {"passed": len(base.get("passed", [])), "failed": len(base.get("failed", [])),
                     "summary": base.get("summary")},
        "tasks": rows,
        "failed_candidates": [{"id": r["id"], "stage": r.get("stage"), "failure": (r.get("failure") or "")[:600]}
                              for r in failed],
        "ideation": [{"round": i["round"], "candidates": len(i["candidates"]), "selected": i["selected"],
                      "rejected": i["rejected"]} for i in ideas if i],
        "diversity": diversity_matrix([r["feature"] for r in ok]) if ok else {},
        "llm": {"this_run": llm_stats, "recorded": cache_usage(cfg)},
    }
    (ev / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")

    L = []
    L.append("# Validation evidence: click-task-factory\n")
    L.append(f"- Repository: `{cfg.repo['name']}` at `{cfg.base_commit}` (tag `{cfg.repo['base_ref']}`)")
    L.append(f"- Baseline at base commit (pinned Docker image): {summary['baseline']['summary']}")
    L.append(f"- Report generated: {summary['generated']}\n")
    L.append("## Validation matrix\n")
    L.append("| Task | Category | F2P | P2P | Mutants killed | Repairs | nop | oracle | Harbor | lint |")
    L.append("|---|---|---:|---:|---:|---:|---:|---:|---|---|")
    for x in rows:
        L.append(f"| `{x['task']}` | {x['category']} | {x['f2p']} | {x['p2p']} | {x['mutation']} | {x['repairs']} | "
                 f"{x['nop']} | {x['oracle']} | {'PASS' if x['harbor_pass'] else ('-' if x['harbor_pass'] is None else 'FAIL')} | "
                 f"{'clean' if x['lint_clean'] else '-'} |")
    L.append("\nExpected: nop = 0.0 (feature tests fail, regressions pass), oracle = 1.0.\n")
    L.append("## Tasks\n")
    for r in ok:
        f = r["feature"]
        L.append(f"### click-{r['id']}: {f['title']}\n")
        L.append(f"*{f['category']}*. {f['summary']}\n")
        L.append("Rules: " + "; ".join(f["behaviour_rules"][:6]) + "\n")
        m = r.get("mutation") or {}
        surv = [x["mutant"] for x in m.get("mutants", []) if not x["killed"]]
        if surv:
            L.append("Surviving mutants (possibly equivalent): " + "; ".join(f"`{s}`" for s in surv[:5]) + "\n")
        gaps = (r.get("review") or {}).get("gaps") or []
        if gaps:
            L.append("Clarity review fixed: " + "; ".join(gaps[:5]) + "\n")
        L.append("Build history: " + " → ".join(h["stage"] for h in r.get("history", [])) + "\n")
    if ok:
        L.append("## Diversity (token Jaccard similarity between feature specs)\n")
        ids = [r["id"] for r in ok]
        L.append("| | " + " | ".join(ids) + " |")
        L.append("|---|" + "---:|" * len(ids))
        for i, row in enumerate(summary["diversity"]["jaccard"]):
            L.append(f"| {ids[i]} | " + " | ".join(f"{v:.2f}" for v in row) + " |")
        L.append("")
    if failed:
        L.append("## Failure cases (candidates the factory rejected)\n")
        for r in failed:
            L.append(f"- `{r['id']}` failed at **{r.get('stage')}**: {(r.get('failure') or '')[:300].strip()}")
        L.append("")
    for i in ideas:
        if not i:
            continue
        L.append(f"## Ideation round {i['round']}: {len(i['candidates'])} candidates\n")
        for rj in i["rejected"]:
            L.append(f"- rejected `{rj['id']}`: {rj['reason']}")
        L.append("")
    u = summary["llm"]["recorded"]
    L.append("## Model usage (all recorded calls)\n")
    L.append(f"- Calls: {u['recorded_calls']}; models: {u['models']}")
    L.append(f"- Model time: {u['model_seconds']} s; reported cost: ${u['cost_usd']}")
    if llm_stats:
        L.append(f"- This run: {json.dumps(llm_stats)}")
    L.append("")
    path = ev / "REPORT.md"
    path.write_text("\n".join(L), encoding="utf-8")
    return path
