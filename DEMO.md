# Walkthrough demo (about 5 minutes)

## Automated recording (recommended)

```powershell
powershell -ExecutionPolicy Bypass -File demo/record_demo.ps1            # replay mode, ~12-15 min real time
powershell -ExecutionPolicy Bypass -File demo/record_demo.ps1 -Mode live # live Claude Opus run, new task
```

`record_demo.ps1` opens a console window titled `CTF-DEMO` and runs `demo/run_demo.ps1` in it (environment →
factory run → task inspection → Harbor nop/oracle → evidence and reproducibility check). ffmpeg records **only
that window**. `demo/make_video.py` then speeds up the long waits (labelled on screen), adds the title, process-flow,
architecture and results slides, and writes `demo/out/demo.mp4`. Keep the window uncovered while it records.
You can add a voice-over afterwards in any editor (for example Clipchamp).

## Manual recording order

A suggested recording order for the required end-to-end demo video.

1. **Setup (30 s)**: show `factory.toml` (repo, tag `8.5.1`, full commit hash, pinned image digest, thresholds,
   LLM backend). Run `docker info` and `harbor --version` (0.25.0).
2. **Run the factory (2 min, sped up)**:
   ```bash
   python -m factory run --num-tasks 5          # live model, or: --backend replay
   ```
   Point out in the log: baseline 2434 passed → ideation (12 candidates) → novelty/diversity selection →
   per-task implement / validate / repair / mutation / instruction / review → packaging → Harbor nop/oracle.
3. **Inspect one task package (1 min)**: `output/tasks/click-<slug>/`: `instruction.md`, `task.toml`
   (`[metadata] base_commit`), `environment/Dockerfile`, `solution/solution.patch`, `tests/fail_to_pass.json`,
   `tests/feature/test_feature_*.py`.
4. **Validation matrix live (1 min)**:
   ```bash
   harbor run -p output/tasks/click-<slug> -a nop    -k 1 -o /tmp/h --no-delete -y   # 0.0
   harbor run -p output/tasks/click-<slug> -a oracle -k 1 -o /tmp/h --no-delete -y   # 1.0
   ```
5. **Evidence (30 s)**: open `output/evidence/REPORT.md` for the matrix, mutation scores, diversity matrix and
   rejected candidates with reasons.
6. **Repeatability (15 s)**: `python -m factory run --backend replay --output /tmp/replay` reproduces everything
   from `cache/llm/` without any model access.
