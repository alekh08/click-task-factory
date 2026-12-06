# Click Task Factory

An automated **feature-task factory** for the Innodata AI Hackathon (Track 1: Coding Task Factory).
It reads a local clone of [`pallets/click`](https://github.com/pallets/click) at a pinned release commit
and continuously produces realistic, validated **feature-development** task packages in
**Harbor 0.25** format.

- **Repository:** `pallets/click` at tag `8.5.1`, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Each task:** `instruction.md`, `task.toml`, `environment/`, `solution/`, `tests/` (with `fail_to_pass.json` and `pass_to_pass.json`)
- **Validation matrix:** Harbor `nop` gives reward 0.0 and `oracle` gives reward 1.0 for every shipped task, plus mutation testing and a clean `harbor lint`

```
              ┌──────────────┐   ┌──────────────┐   ┌─────────────────────────────┐   ┌───────────┐   ┌──────────────┐
click @8.5.1 ─▶│ 1. Ideate    │──▶│ 2. Select    │──▶│ 3. Build (per task, ‖)       │──▶│ 4. Package │──▶│ 5. Harbor    │
 (API map,    │ LLM proposes │   │ novelty grep │   │ implement → validate in      │   │ Harbor 0.25│   │ nop  → 0.0   │
  changelog)  │ 12 features  │   │ vs base+main,│   │ Docker → repair ↺ → mutation │   │ task dirs  │   │ oracle → 1.0 │
              │ in 10 cats   │   │ diversity    │   │ test ↺ → instruction → review│   │            │   │ harbor lint  │
              └──────────────┘   └──────────────┘   └─────────────────────────────┘   └───────────┘   └──────────────┘
```

**Submission material:** [demo video (Google Drive)](https://drive.google.com/file/d/1lwSGsbSTOul0lnUNpyICAq9PQtm2bDvp/view?usp=sharing) ([local copy](demo/out/demo.mp4)) · [solution deck (PDF)](docs/Innodata_Submission_Click_Task_Factory.pdf) ·
[validation report](output/evidence/REPORT.md) · [reproducibility check](output/evidence/REPRODUCIBILITY.md)

## Quick start

Prerequisites: Docker running, Git, Python ≥ 3.11.

```bash
python -m venv .venv && . .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt                      # installs harbor==0.25.0
```

### A. Reproduce the shipped tasks with no model access (judges)

Every model response the pipeline used is recorded in `cache/llm/`. Replay mode re-runs the
**entire** pipeline, including cloning, Docker validation, repair loops, mutation testing, packaging
and the Harbor matrix. The only difference is that it reads model outputs from the cache instead of calling a model:

```bash
python -m factory run --backend replay
```

### B. Generate new tasks with a live model

```bash
# Default backend: Claude Code CLI in headless mode (uses your Claude Code login; no API key)
python -m factory run

# Or the Anthropic API
export ANTHROPIC_API_KEY=...       # kept in the environment only
python -m factory run --backend anthropic

# Keep producing NEW tasks: a fresh ideation round that avoids everything already generated
python -m factory run --continue --num-tasks 5
```

### C. Validate task packages with Harbor directly

```bash
python -m factory harbor                    # all tasks in output/tasks
# equivalent to, per task:
harbor run -p output/tasks/<task> -a nop    -k 1 -o <out> --no-delete -y   # expect 0.0
harbor run -p output/tasks/<task> -a oracle -k 1 -o <out> --no-delete -y   # expect 1.0
```

## Outputs

| Path | Contents |
|---|---|
| `output/tasks/click-<slug>/` | Harbor task packages (the deliverable) |
| `output/evidence/REPORT.md` | Validation matrix, mutation scores, diversity matrix, failure cases |
| `output/evidence/REPRODUCIBILITY.md` | Replay run reproducing all 5 packages byte-for-byte, plus run logs |
| `output/evidence/summary.json` | Same, machine-readable |
| `output/evidence/harbor/*.json` | Per-task Harbor nop/oracle results and lint output |
| `output/state/` | Ideation rounds (candidates, selections, rejections with reasons), per-task build records, baseline test results |
| `cache/llm/` | Every prompt and response (record/replay), with model, cost and duration |
| `output/logs/` | Pipeline run logs |

## Task package layout

```
click-<slug>/
├── instruction.md            # the only thing the coding agent sees
├── task.toml                 # Harbor config; [metadata] base_commit = full 40-char hash, repo, license, ...
├── environment/Dockerfile    # python:3.12-slim@sha256 + click checked out at base_commit, non-root agent user
├── solution/
│   ├── solve.sh              # git apply /solution/solution.patch
│   └── solution.patch        # reference implementation (src/click only)
└── tests/
    ├── Dockerfile            # SEPARATE verifier image: clean checkout + hidden tests
    ├── test.sh               # always writes /logs/verifier/reward.txt
    ├── grader.py             # runs the suite, applies the reward rules
    ├── ctf_collector.py      # pytest plugin recording per-node outcomes
    ├── fail_to_pass.json     # feature tests (fail at base, pass with the solution)
    ├── pass_to_pass.json     # the repository's own tests (regression guard)
    └── feature/test_feature_<slug>.py
```

**Reward rules** (in `grader.py`): if any `pass_to_pass` test fails, the reward is 0.0. Otherwise the reward
is the share of `fail_to_pass` tests that pass, so 1.0 when all of them pass.

See [TECHNICAL.md](TECHNICAL.md) for design decisions, assumptions, model choices and the variation strategy.

## Project layout

```
factory.toml            # all pinned configuration (repo, commit, image digest, thresholds, LLM backend)
factory/
  cli.py                # `python -m factory run | harbor | report`
  repo.py               # clone/verify base commit, worktrees, API map, upstream novelty check
  ideate.py             # stage 1-2: candidate features, novelty + diversity selection
  generate.py           # stage 3: implement → validate → repair → mutation → instruction → review
  docker_runner.py      # runs pytest for a worktree inside the pinned task image
  mutate.py             # mutation testing derived from the solution diff
  package.py            # stage 4: Harbor task directory writer
  harbor_runner.py      # stage 5: harbor run nop/oracle + harbor lint
  report.py             # evidence report
  llm.py                # claude-cli / anthropic / replay backends with record-replay cache
  prompts.py            # all prompts + feature taxonomy
  templates/            # Dockerfiles, test.sh, solve.sh, grader + pytest plugin
```
