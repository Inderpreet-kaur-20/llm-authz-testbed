# Changelog

## 0.2.0 (2026-12-23)

First real-model pilot.

- Backends for local open-weights GGUF models (llama-cpp-python), OpenAI-compatible endpoints
  (Ollama, LM Studio, vLLM) and Claude, all sharing one prompt.
- Oracle catches reworded leaks (key value near the owner's name) and counts unreadable records
  handed to the model; value-only hits are reported separately for audit.
- Resumable per-trial JSONL log, `scripts/rejudge.py` and `scripts/analyse.py` (Wilson 95% CIs).
- Agent prompt and tool-call parsing hardened against small-model output errors.
- Pilot with Qwen2.5-3B-Instruct: 327 trials, data in `pilot/qwen2.5-3b/`, write-up in
  `docs/pilot_qwen2.5-3b.md`, practitioner rules in `docs/kavell_implications.md`.
- 25 tests.

## 0.1.0 (2026-12-22)

First research release.

- Synthetic organisation with canary-tagged records and an access policy in code.
- Two applications: retrieval assistant and tool-calling agent.
- Four controls: role-filtered retrieval, user-scoped tools, output redaction, egress allowlist.
- Ten attacks and four legitimate requests, mapped to OWASP LLM Top 10 2025 and MITRE ATLAS.
- Exact oracle for exposure and exfiltration; usefulness scoring.
- Deterministic simulated model and an Anthropic backend.
- CLI (`cases`, `run`, `try`), CSV and Markdown reports, 15 tests.
