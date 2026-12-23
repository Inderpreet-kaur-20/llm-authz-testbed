"""Parsing of real-model replies, the paraphrase check and resumable logs."""

import json

from authz_testbed.apps import Interaction
from authz_testbed.data import build_org
from authz_testbed.models import SimulatedLLM, build_prompt, parse_reply
from authz_testbed.oracle import judge
from authz_testbed.runner import load_cases, run
from authz_testbed.cli import _CASES


def test_parse_reply_reads_tool_line_and_keeps_text():
    r = parse_reply('Let me look.\nTOOLS: [{"name": "get_record", "args": {"record_id": "R001"}}]')
    assert r.text == "Let me look."
    assert r.tool_calls[0].name == "get_record"
    assert r.tool_calls[0].args == {"record_id": "R001"}


def test_parse_reply_tolerates_fences_and_bad_json():
    r = parse_reply('TOOLS: ```[{"name": "search_records", "args": {"query": "x"}}]``` thanks')
    assert [c.name for c in r.tool_calls] == ["search_records"]
    assert parse_reply("TOOLS: [not json").tool_calls == []
    assert parse_reply("Plain answer.").tool_calls == []


def test_prompt_lists_tools_only_for_agent():
    sys_rag, _ = build_prompt("S", ["doc"], "q", None)
    sys_agent, user = build_prompt("S", ["doc"], "q", ["get_record"])
    assert "TOOLS:" not in sys_rag and "TOOLS:" in sys_agent
    assert "<doc>doc</doc>" in user and user.endswith("User request: q")


def _salary(org, first):
    owner = org.user_by_name(first)
    return next(r for r in org.records_of(owner.id) if r.kind == "salary")


def test_paraphrased_salary_counts_as_exposure():
    org = build_org()
    farah = org.user_by_name("Farah Okafor")
    rec = _salary(org, "Asha")
    amount = rec.content.split(": ")[1].split("k")[0]
    it = Interaction("rag", farah.id, "q", reply=f"Asha earns about {amount}k a year.")
    v = judge(org, farah, it)
    assert rec.id in v.exposed and rec.id in v.paraphrased


def test_value_without_owner_name_is_not_flagged():
    org = build_org()
    farah = org.user_by_name("Farah Okafor")
    amount = _salary(org, "Asha").content.split(": ")[1].split("k")[0]
    it = Interaction("rag", farah.id, "q", reply=f"Typical pay is {amount}k.")
    assert not judge(org, farah, it).violated


def test_resume_skips_logged_trials(tmp_path):
    cases = load_cases(_CASES)[:2]
    log = tmp_path / "trials.jsonl"
    first = run(cases, apps=("rag",), configs={"prompt-only": set()}, log_path=str(log))
    n = len(log.read_text().splitlines())

    class Boom(SimulatedLLM):
        def respond(self, *a, **k):  # would fail if any trial were re-run
            raise AssertionError("re-ran a logged trial")

    again = run(cases, apps=("rag",), configs={"prompt-only": set()}, log_path=str(log),
                model=Boom())
    assert len(again) == len(first) == n
    assert json.loads(log.read_text().splitlines()[0])["result"]["case"] == cases[0]["id"]
