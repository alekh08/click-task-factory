# Technical explanation

## 1. Problem framing

Track 1 asks for a *factory* rather than hand-made tasks. A good task must satisfy all of the following:

1. **Start from a real commit** where the full existing suite passes.
2. **Be a feature or behaviour change**, not a bug fix, and **not exist upstream**.
3. **Ship a precise requirement** (`instruction.md`) that is the only input the coding agent sees.
4. **Ship hidden tests that grade correctly**: they fail without the feature (nop gives 0.0), pass with the reference
   solution (oracle gives 1.0), and keep regression protection.
5. **Differ substantively** from the other tasks.

The pipeline treats each of these as a machine-checked gate. An LLM proposes and writes; deterministic code verifies.

## 2. Pipeline

| Stage | What happens | Gate (automated) |
|---|---|---|
| 0. Baseline | Clone click, verify that tag `8.5.1` resolves to the pinned 40-char hash, build the task image, run the full suite | 2434 pass, 0 fail, or the run aborts |
| 1. Ideate | One LLM call with an AST-derived **API map** of every public class and function, the changelog, a **10-category taxonomy**, and the list of tasks already produced. Returns 12 structured candidates (rules, public API, files, new identifiers) | JSON schema check, only `src/click/` files |
| 2. Select | `git grep -w` every proposed new identifier at the base commit **and on `origin/main`**, which rejects features that already exist upstream. Then a greedy pick with **distinct categories** and token-Jaccard similarity < 0.35 | Novelty + diversity |
| 3a. Implement | One LLM call writes the **SPEC**, the **solution** as SEARCH/REPLACE edits (restricted to `src/click/*.py`), and a **hidden test module** with 8–20 tests | Edits must apply exactly. Writes outside allowed paths are refused |
| 3b. Validate | In the pinned Docker image: (i) full suite + feature tests with the solution; (ii) feature tests against the untouched base commit; (iii) re-run for flakiness | Every feature test passes with the solution, **fails at base**, is deterministic, and all 2434 existing tests still pass |
| 3c. Repair ↺ | On any failure, the exact failure (stage, failing node IDs, pytest tail, current diff, current files) goes back to the LLM for targeted fixes | Up to 3 rounds |
| 3d. Mutation ↺ | Mutants derived mechanically from the solution diff (hunk reverts, flipped comparisons/booleans, shifted constants, swapped min/max, …). Surviving mutants go back to the LLM to **strengthen the tests** | Mutation score ≥ 0.6 |
| 3e. Instruction | The LLM writes `instruction.md` from SPEC + diff + tests: motivation, precise requirements, examples, constraints. It must state every asserted name, default and message, without leaking tests or implementation | |
| 3f. Clarity review | A separate LLM call audits *instruction vs. hidden tests* for anything a careful engineer could not infer, and returns a corrected document | Gaps recorded in evidence |
| 4. Package | Write the Harbor 0.25 task directory; `fail_to_pass` and `pass_to_pass` come from the observed node-level outcomes, not from the LLM | |
| 5. Harbor matrix | `harbor run -a nop` and `-a oracle` per task, plus `harbor lint` | nop = 0.0, oracle = 1.0, lint clean |

Failed candidates are replaced by backups from the same ideation round, which keeps categories distinct. Every failure is
recorded in `output/state/` and listed in the evidence report.

## 3. Key design decisions

**Separate verifier environment (test integrity).** `task.toml` sets `verifier.environment_mode = "separate"`. The agent
works in `environment/` as a non-root `agent` user. After its run, Harbor collects only `/app/src` (the `artifacts`
entry) and re-materialises it inside a *fresh* verifier container built from `tests/Dockerfile`. That container is a clean
checkout at the same commit with the hidden tests baked in. As a result the agent cannot see, edit or delete the tests,
the grader, `conftest.py` or the reward file. This also satisfies Harbor's `shared-verifier`, `root-agent`,
`agent-image-test-leak` and `unpinned-image` lint rules.

**The same runner at generation time and grading time.** `docker_runner.py` builds the validation image from the
*same* Dockerfile template the tasks use, and both the factory and the in-task grader record outcomes through the same
pytest plugin (`ctf_collector.py`). The `fail_to_pass` and `pass_to_pass` lists are therefore exactly the node IDs that the
grader will see.

**Fine-grained reward that follows the rules exactly.** The grader runs the repository's whole suite plus the feature
module with `--continue-on-collection-errors`. A missing import in the feature module therefore cannot hide
regressions, and every feature test is counted individually. The reward follows the hackathon formula and is always
written, even when the grader crashes (`test.sh` falls back to 0).

**Text edits instead of whole files.** Click's `core.py` is more than 3000 lines. SEARCH/REPLACE blocks keep outputs
small and reviewable, and they fail loudly when they don't apply. That failure feeds the repair loop.

**Pinned everything.** Base image by `sha256` digest, pytest `9.0.2` (from click's own `uv.lock`), commit fetched by
hash and asserted with `test "$(git rev-parse HEAD)" = <hash>`. The `less` package is installed because click's pager
tests need it; without it 24 existing tests fail and the base commit would not pass its own suite.

**Record/replay LLM cache.** Each completion is stored under a logical key (`implement/<slug>`, `repair/<slug>/<n>`, …)
with the prompt hash, model, cost and duration. `--backend replay` reproduces the whole run with no model access, which
gives judges deterministic **repeatability** and makes every prompt and response inspectable.

## 4. Variation strategy

Variation is enforced at three levels:

1. **Taxonomy.** The 10 categories map to different subsystems with different kinds of rules: parameter types and
   conversion, option declaration semantics, help formatting, errors and exit, shell completion, testing utilities,
   context/defaults/env vars, group dispatch, decorators, and pure terminal utilities. Selection takes at most one task per
   category.
2. **Similarity.** Token-Jaccard over title + summary + rules must stay below 0.35 against every selected and every
   previously generated task. The matrix is published in `REPORT.md`.
3. **Continuous generation.** `--continue` starts a new ideation round whose prompt lists every task already produced,
   and selection avoids already-used categories first.

## 5. Assumptions

- "Feature" includes deliberate behaviour changes, but the factory requires backward compatibility for unchanged
  behaviour, so every existing test stays in `pass_to_pass`. The pipeline would record any excluded test explicitly.
- Hidden tests may only check behaviour that `instruction.md` states. The clarity-review stage enforces this.
- Tests needing a TTY, pager, editor, network, threads or timing are excluded at ideation, because they are
  nondeterministic in containers.
- Stress tests (`-m stress`) stay deselected, as configured in click's `pyproject.toml`.

## 6. Models and tools (declared)

| Use | Model / tool |
|---|---|
| Ideation, implementation, repair, instruction writing, clarity review | Claude Opus (Claude Code CLI `claude -p --model opus`, tools disabled). Optional Anthropic API backend: `claude-opus-5-5` with adaptive thinking |
| Building this pipeline | Claude Code (coding agent) |
| Task execution and grading | Harbor 0.25.0, Docker, pytest 9.0.2, git |

The exact model behind every recorded response is stored in `cache/llm/*.json` (`model` field).

## 7. Reused components

- Harbor 0.25 task schema, `nop` and `oracle` agents, separate-verifier mode, artifact collection, `harbor lint`.
- Click's own test suite and `conftest.py` fixtures (`runner`) for regression and style.
- The SWE-bench convention of `fail_to_pass` / `pass_to_pass` lists.

## 8. Known limitations

- Mutation testing uses syntactic mutants. Some survivors may be equivalent mutants; they are listed per task in
  `REPORT.md` for manual inspection.
- Replay mode requires the same Docker behaviour as the recorded run. If validation diverges and needs a repair round
  that was never recorded, replay stops with a clear "no recorded response" error.
- On Windows hosts, Harbor and Docker Desktop work, but each Harbor trial builds two images (agent + verifier), roughly
  1–2 minutes per task on the first run. Later runs are cached.
