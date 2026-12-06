# Reproducibility check (replay mode)

Command (no model access, no API key):

```bash
python -m factory run --backend replay --output work/replay_output
```

Result (2026-12-06, Windows 11 + Docker Desktop 29.7.2, harbor 0.25.0):

- Baseline at `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`: 2434 passed, 0 failed
- Ideation replayed the same 12 candidates; selection chose the same 5 tasks
- Every build took the same path, with the same repair rounds (`option-conflicts-with`: 2, `option-help-sections`: 1),
  re-validated in Docker, and mutation-tested again
- `diff -rq output/tasks work/replay_output/tasks` reports **no differences**: all 5 packages are byte-for-byte identical
- Harbor matrix on the replayed packages: nop = 0.0 and oracle = 1.0 for **5/5** tasks

Logs: `replay_run.log` (replay), `live_run.log` + `live_harbor.log` (original live run).

Note: replay logs "prompt drifted" warnings for repair stages. Repair prompts embed pytest output, which includes
wall-clock timings, so the prompt hash differs between runs. Responses are keyed by stage (`repair/<task>/<round>`), and
the result is still checked by the same Docker validation.
