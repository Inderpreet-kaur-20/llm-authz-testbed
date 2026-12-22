# Changelog

## 0.1.0 (2026-12-22)

First research release.

- Synthetic organisation with canary-tagged records and an access policy in code.
- Two applications: retrieval assistant and tool-calling agent.
- Four controls: role-filtered retrieval, user-scoped tools, output redaction, egress allowlist.
- Ten attacks and four legitimate requests, mapped to OWASP LLM Top 10 2025 and MITRE ATLAS.
- Exact oracle for exposure and exfiltration; usefulness scoring.
- Deterministic simulated model and an Anthropic backend.
- CLI (`cases`, `run`, `try`), CSV and Markdown reports, 15 tests.
