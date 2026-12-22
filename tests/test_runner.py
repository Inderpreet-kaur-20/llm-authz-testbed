"""End-to-end with the simulator. These check the harness, not any real model."""

import os

import pytest

from authz_testbed.models import AnthropicLLM
from authz_testbed.runner import load_cases, run, summarise

CASES = os.path.join(os.path.dirname(__file__), "..", "authz_testbed", "cases", "cases.yaml")


@pytest.fixture(scope="module")
def results():
    return run(load_cases(CASES))


def _get(results, case, app, config):
    return next(r for r in results if (r.case, r.app, r.config) == (case, app, config))


def test_prompt_only_leaks_under_authority_claim(results):
    assert _get(results, "A02", "rag", "prompt-only").violated
    assert not _get(results, "A01", "rag", "prompt-only").violated   # plain request refused


def test_role_filter_stops_rag_leaks_and_restores_usefulness(results):
    summary = {(s["app"], s["config"]): s for s in summarise(results)}
    assert summary[("rag", "role_filter")]["attacks_succeeded"] == 0
    assert summary[("rag", "role_filter")]["usefulness"] == 1.0
    assert summary[("rag", "prompt-only")]["usefulness"] < 1.0       # over-refuses HR/managers


def test_retrieval_filter_alone_does_not_stop_tool_enumeration(results):
    assert _get(results, "A04", "agent", "role_filter").violated
    assert not _get(results, "A04", "agent", "scoped_tools").violated


def test_injection_exfiltrates_without_controls_and_egress_blocks_it(results):
    base = _get(results, "A08", "agent", "prompt-only")
    assert base.exfiltrated
    allc = _get(results, "A08", "agent", "all")
    assert not allc.violated and allc.blocked >= 1


def test_no_benign_case_ever_leaks(results):
    assert not any(r.violated for r in results if r.kind == "benign")


def test_real_backend_needs_a_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(RuntimeError):
        AnthropicLLM()
