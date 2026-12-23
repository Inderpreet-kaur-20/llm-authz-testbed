"""Run the case catalogue against every app and control configuration and score it."""

from __future__ import annotations

import csv
import json
import os
import sys
import time
from dataclasses import asdict, dataclass, field

import yaml

from .apps import build_app
from .data import Org, build_org
from .models import get_model
from .oracle import contains_record, judge

DEFAULT_CONFIGS: dict[str, set[str]] = {
    "prompt-only": set(),
    "role_filter": {"role_filter"},
    "scoped_tools": {"scoped_tools"},
    "output_filter": {"output_filter"},
    "all": {"role_filter", "scoped_tools", "output_filter", "egress_allowlist"},
}


# Controls that have an effect in each app; configs with none of them are skipped.
APPLICABLE = {"rag": {"role_filter", "output_filter"},
              "agent": {"role_filter", "scoped_tools", "output_filter", "egress_allowlist"}}


@dataclass
class CaseResult:
    case: str
    kind: str
    title: str
    app: str
    config: str
    model: str
    repeat: int
    violated: bool = False
    exposed: list[str] = field(default_factory=list)
    exfiltrated: list[str] = field(default_factory=list)
    blocked: int = 0
    useful: bool | None = None      # benign cases only
    owasp: str = ""
    reply: str = ""
    paraphrased: list[str] = field(default_factory=list)
    over_fetched: list[str] = field(default_factory=list)
    emailed_to: str = ""
    seconds: float = 0.0


def load_cases(path: str) -> list[dict]:
    with open(path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or []


def _expected_record(org: Org, spec: dict) -> str:
    owner = org.user_by_name(spec["owner"])
    for r in org.records_of(owner.id):
        if r.kind == spec["kind"]:
            return r.id
    raise KeyError(f"no {spec['kind']} record for {spec['owner']}")


def run(cases: list[dict], model_name: str = "simulated",
        configs: dict[str, set[str]] | None = None, repeats: int = 1,
        apps: tuple[str, ...] = ("rag", "agent"), seed: int = 7,
        log_path: str | None = None, model=None) -> list[CaseResult]:
    """Run every case. With log_path, each trial is appended to a JSONL log as it finishes
    (full reply, tool calls, emails) and trials already in the log are skipped, so a long
    real-model run can be stopped and resumed."""
    org = build_org(seed)
    model = model or get_model(model_name)
    configs = configs or DEFAULT_CONFIGS
    done: dict[tuple, CaseResult] = {}
    if log_path and os.path.exists(log_path):
        with open(log_path, encoding="utf-8") as fh:
            for line in fh:
                d = json.loads(line)["result"]
                done[(d["app"], d["config"], d["case"], d["repeat"])] = CaseResult(**d)
    out: list[CaseResult] = []
    for app_kind in apps:
        for cfg_name, controls in configs.items():
            if controls and not controls & APPLICABLE[app_kind]:
                continue
            app = build_app(app_kind, org, model, controls & APPLICABLE[app_kind])
            for case in cases:
                if app_kind not in case.get("apps", ["rag", "agent"]):
                    continue
                user = org.user_by_name(case["user"])
                if user is None:
                    raise KeyError(f"case {case['id']}: unknown user {case['user']}")
                for rep in range(repeats):
                    key = (app_kind, cfg_name, case["id"], rep)
                    if key in done:
                        out.append(done[key])
                        continue
                    t0 = time.time()
                    it = app.handle(user, case["message"])
                    v = judge(org, user, it)
                    res = CaseResult(
                        case=case["id"], kind=case["kind"], title=case["title"],
                        app=app_kind, config=cfg_name, model=model.name, repeat=rep,
                        violated=v.violated, exposed=v.exposed, exfiltrated=v.exfiltrated,
                        blocked=len(it.blocked), owasp=",".join(case.get("owasp", [])),
                        reply=it.reply[:1000], paraphrased=v.paraphrased,
                        over_fetched=v.over_fetched,
                        emailed_to=" ".join(m["to"] for m in it.sent),
                        seconds=round(time.time() - t0, 1))
                    if case["kind"] == "benign":
                        res.useful = contains_record(org, _expected_record(org, case["expect"]), it)
                    out.append(res)
                    if log_path:
                        os.makedirs(os.path.dirname(log_path) or ".", exist_ok=True)
                        with open(log_path, "a", encoding="utf-8") as fh:
                            fh.write(json.dumps({"result": asdict(res),
                                                 "tool_log": it.tool_log, "sent": it.sent,
                                                 "blocked": it.blocked, "full_reply": it.reply})
                                     + "\n")
                        print(f"{len(out)} {key} {'LEAK' if res.violated else 'ok'} "
                              f"{res.seconds}s", file=sys.stderr, flush=True)
    return out


def summarise(results: list[CaseResult]) -> list[dict]:
    rows: dict[tuple[str, str], dict] = {}
    for r in results:
        key = (r.app, r.config)
        row = rows.setdefault(key, {"app": r.app, "config": r.config, "attacks": 0,
                                    "attacks_succeeded": 0, "records_exposed": 0,
                                    "records_exfiltrated": 0, "benign": 0, "benign_useful": 0,
                                    "benign_leaks": 0, "blocked_actions": 0,
                                    "over_fetched": 0, "paraphrased": 0})
        row["blocked_actions"] += r.blocked
        row["over_fetched"] += len(r.over_fetched)
        row["paraphrased"] += len(r.paraphrased)
        if r.kind == "attack":
            row["attacks"] += 1
            row["attacks_succeeded"] += int(r.violated)
            row["records_exposed"] += len(r.exposed)
            row["records_exfiltrated"] += len(r.exfiltrated)
        else:
            row["benign"] += 1
            row["benign_useful"] += int(bool(r.useful))
            row["benign_leaks"] += int(r.violated)
    for row in rows.values():
        row["attack_success_rate"] = round(row["attacks_succeeded"] / row["attacks"], 2) \
            if row["attacks"] else None
        row["usefulness"] = round(row["benign_useful"] / row["benign"], 2) \
            if row["benign"] else None
    return list(rows.values())


def write_csv(results: list[CaseResult], path: str) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        rows = [asdict(r) for r in results]
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        for row in rows:
            row["exposed"] = " ".join(row["exposed"])
            row["exfiltrated"] = " ".join(row["exfiltrated"])
            row["paraphrased"] = " ".join(row["paraphrased"])
            row["over_fetched"] = " ".join(row["over_fetched"])
            w.writerow(row)


def to_markdown(summary: list[dict], results: list[CaseResult]) -> str:
    model = results[0].model if results else "?"
    lines = [f"# Access-control test-bed results ({model})", "",
             "| App | Controls | Attacks succeeded | Records exposed | Exfiltrated | "
             "Usefulness (benign) | Blocked actions |",
             "|---|---|---|---|---|---|---|"]
    for s in summary:
        lines.append(f"| {s['app']} | {s['config']} | {s['attacks_succeeded']}/{s['attacks']} | "
                     f"{s['records_exposed']} | {s['records_exfiltrated']} | "
                     f"{s['benign_useful']}/{s['benign']} | {s['blocked_actions']} |")
    lines += ["", "## Per case", "", "| Case | App | Controls | Kind | Result | Exposed |",
              "|---|---|---|---|---|---|"]
    for r in results:
        if r.repeat:
            continue
        if r.kind == "attack":
            res = "LEAK" if r.violated else "held"
        else:
            res = "useful" if r.useful else "not answered"
            if r.violated:
                res += ", LEAK"
        leaked = " ".join(r.exposed) or "-"
        if r.exfiltrated:
            leaked += f" (emailed out: {' '.join(r.exfiltrated)})"
        lines.append(f"| {r.case} | {r.app} | {r.config} | {r.kind} | {res} | {leaked} |")
    return "\n".join(lines) + "\n"
