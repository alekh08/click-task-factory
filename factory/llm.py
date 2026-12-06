"""LLM backends with a record/replay cache.

Every completion is stored under a *logical key* (for example
``implement/positive-count/0``) together with a hash of the exact prompt.

* live backends (``claude-cli``, ``anthropic``) reuse a cached response when the
  prompt hash matches, otherwise they call the model and record the result;
* the ``replay`` backend never calls a model. It returns the recorded response
  for the logical key, so anyone can re-run the whole pipeline with no API key
  and no subscription.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from .log import log


class LLMError(RuntimeError):
    pass


@dataclass
class Completion:
    text: str
    model: str
    cached: bool
    cost_usd: float = 0.0
    duration_s: float = 0.0


def _hash(system: str, prompt: str) -> str:
    return hashlib.sha256((system + "\x00" + prompt).encode("utf-8")).hexdigest()


class LLM:
    def __init__(self, cfg):
        self.cfg = cfg
        self.backend = cfg.llm["backend"]
        self.model = cfg.llm["model"]
        self.timeout = int(cfg.llm.get("timeout_sec", 900))
        self.cache_dir: Path = cfg.cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.stats = {"calls": 0, "cache_hits": 0, "cost_usd": 0.0, "seconds": 0.0}
        if self.backend not in {"claude-cli", "anthropic", "replay"}:
            raise LLMError(f"unknown llm backend {self.backend!r}")
        if self.backend == "claude-cli" and not shutil.which("claude"):
            raise LLMError("backend 'claude-cli' needs the `claude` CLI on PATH")
        if self.backend == "anthropic" and not os.environ.get("ANTHROPIC_API_KEY"):
            raise LLMError("backend 'anthropic' needs ANTHROPIC_API_KEY")

    # ------------------------------------------------------------------ cache
    def _path(self, key: str) -> Path:
        safe = key.replace("/", "__")
        return self.cache_dir / f"{safe}.json"

    def _load(self, key: str) -> dict | None:
        p = self._path(key)
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
        return None

    def _store(self, key: str, system: str, prompt: str, comp: Completion) -> None:
        record = {
            "key": key,
            "prompt_sha256": _hash(system, prompt),
            "model": comp.model,
            "backend": self.backend,
            "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "cost_usd": comp.cost_usd,
            "duration_s": round(comp.duration_s, 1),
            "system": system,
            "prompt": prompt,
            "response": comp.text,
        }
        self._path(key).write_text(json.dumps(record, indent=1), encoding="utf-8")

    # ------------------------------------------------------------------ main
    def complete(self, key: str, system: str, prompt: str) -> Completion:
        self.stats["calls"] += 1
        rec = self._load(key)
        h = _hash(system, prompt)
        if rec is not None and (self.backend == "replay" or rec["prompt_sha256"] == h):
            if rec["prompt_sha256"] != h:
                log.warn(f"replay: prompt for {key} drifted from the recording; using recording")
            self.stats["cache_hits"] += 1
            return Completion(rec["response"], rec["model"], cached=True)
        if self.backend == "replay":
            raise LLMError(f"replay: no recorded response for {key!r}")

        log.info(f"llm[{self.backend}:{self.model}] {key} ({len(prompt) // 1000}k chars)")
        t0 = time.time()
        for attempt in range(3):
            try:
                comp = (
                    self._claude_cli(system, prompt)
                    if self.backend == "claude-cli"
                    else self._anthropic(system, prompt)
                )
                break
            except LLMError as exc:
                if attempt == 2:
                    raise
                log.warn(f"llm call failed ({exc}); retrying")
                time.sleep(5 * (attempt + 1))
        comp.duration_s = time.time() - t0
        self.stats["cost_usd"] += comp.cost_usd
        self.stats["seconds"] += comp.duration_s
        self._store(key, system, prompt, comp)
        return comp

    # -------------------------------------------------------------- backends
    def _claude_cli(self, system: str, prompt: str) -> Completion:
        cmd = [
            shutil.which("claude"),
            "-p",
            "--output-format", "json",
            "--model", self.model,
            "--tools", "",
            "--no-session-persistence",
            "--system-prompt", system,
        ]
        try:
            proc = subprocess.run(
                cmd,
                input=prompt,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=self.timeout,
                cwd=str(self.cfg.work_dir) if self.cfg.work_dir.exists() else None,
            )
        except subprocess.TimeoutExpired as exc:
            raise LLMError("claude CLI timed out") from exc
        if proc.returncode != 0:
            raise LLMError(f"claude CLI exit {proc.returncode}: {proc.stderr[-500:] or proc.stdout[-500:]}")
        try:
            data = json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            raise LLMError(f"claude CLI returned non-JSON: {proc.stdout[:300]}") from exc
        if data.get("is_error"):
            raise LLMError(f"claude CLI error: {data.get('result')}")
        model = next(iter(data.get("modelUsage", {}) or {self.model: 0}))
        return Completion(
            text=data.get("result", ""),
            model=model,
            cached=False,
            cost_usd=float(data.get("total_cost_usd") or 0.0),
        )

    def _anthropic(self, system: str, prompt: str) -> Completion:
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover
            raise LLMError("pip install anthropic to use the anthropic backend") from exc
        client = anthropic.Anthropic()
        model = self.cfg.llm.get("anthropic_model", "claude-opus-5-5")
        try:
            # Streaming avoids HTTP timeouts on long generations; server-side
            # fallbacks re-run a policy-declined request on a fallback model.
            with client.beta.messages.stream(
                model=model,
                max_tokens=64000,
                thinking={"type": "adaptive"},
                output_config={"effort": "high"},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                system=system,
                messages=[{"role": "user", "content": prompt}],
            ) as stream:
                message = stream.get_final_message()
        except anthropic.APIStatusError as exc:
            raise LLMError(f"anthropic API {exc.status_code}: {exc.message}") from exc
        except anthropic.APIConnectionError as exc:
            raise LLMError(f"anthropic connection error: {exc}") from exc
        if message.stop_reason == "refusal":
            raise LLMError("anthropic: request refused")
        if message.stop_reason == "max_tokens":
            raise LLMError("anthropic: response truncated at max_tokens")
        text = "".join(b.text for b in message.content if b.type == "text")
        return Completion(text=text, model=message.model, cached=False)
