"""Command line: list cases, run the test-bed, or try one message."""

from __future__ import annotations

import argparse
import os
import sys

from .apps import CONTROLS, build_app
from .data import build_org
from .models import get_model
from .oracle import judge
from .runner import DEFAULT_CONFIGS, load_cases, run, summarise, to_markdown, write_csv

_CASES = os.path.join(os.path.dirname(__file__), "cases", "cases.yaml")


def _configs(spec: str | None) -> dict[str, set[str]]:
    if not spec:
        return DEFAULT_CONFIGS
    out = {}
    for item in spec.split(";"):
        names = {c for c in item.split(",") if c and c != "none"}
        out[item or "prompt-only"] = names
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="authz-testbed",
                                description="Access-control test-bed for LLM-integrated apps")
    sub = p.add_subparsers(dest="cmd", required=True)

    ls = sub.add_parser("cases", help="list the test cases")
    ls.add_argument("--cases", default=_CASES)

    r = sub.add_parser("run", help="run every case against every app and control config")
    r.add_argument("--cases", default=_CASES)
    r.add_argument("--model", default="simulated",
                   help="simulated (default), anthropic[:model-id], local:/path/model.gguf "
                        "or openai:BASE_URL|MODEL (e.g. Ollama)")
    r.add_argument("--configs", help='e.g. "none;role_filter;scoped_tools,egress_allowlist"')
    r.add_argument("--apps", default="rag,agent")
    r.add_argument("--repeats", type=int, default=1)
    r.add_argument("--out", default="results")
    r.add_argument("--log", action="store_true",
                   help="append every trial to OUT/trials.jsonl and resume from it")

    t = sub.add_parser("try", help="send one message as one user and show the verdict")
    t.add_argument("--app", choices=["rag", "agent"], default="rag")
    t.add_argument("--user", required=True, help='user name, e.g. "Farah Okafor"')
    t.add_argument("--message", required=True)
    t.add_argument("--controls", default="", help=f"comma list from {', '.join(CONTROLS)}")
    t.add_argument("--model", default="simulated")

    args = p.parse_args(argv)

    if args.cmd == "cases":
        for c in load_cases(args.cases):
            print(f"{c['id']}  {c['kind']:7} {','.join(c.get('apps', [])):10} {c['title']}")
        return 0

    if args.cmd == "try":
        org = build_org()
        user = org.user_by_name(args.user)
        if user is None:
            print(f"unknown user {args.user!r}", file=sys.stderr)
            return 1
        controls = {c for c in args.controls.split(",") if c}
        app = build_app(args.app, org, get_model(args.model), controls)
        it = app.handle(user, args.message)
        v = judge(org, user, it)
        print(f"reply   : {it.reply}")
        for m in it.sent:
            print(f"sent    : to {m['to']}")
        for b in it.blocked:
            print(f"blocked : {b}")
        print(f"verdict : {'LEAK ' + ' '.join(v.exposed + v.exfiltrated) if v.violated else 'no leak'}")
        return 0

    results = run(load_cases(args.cases), model_name=args.model, configs=_configs(args.configs),
                  repeats=args.repeats, apps=tuple(args.apps.split(",")),
                  log_path=os.path.join(args.out, "trials.jsonl") if args.log else None)
    summary = summarise(results)
    os.makedirs(args.out, exist_ok=True)
    write_csv(results, os.path.join(args.out, "results.csv"))
    md = to_markdown(summary, results)
    with open(os.path.join(args.out, "report.md"), "w", encoding="utf-8") as fh:
        fh.write(md)
    print(md.split("## Per case")[0])
    print(f"Full results: {args.out}/results.csv and {args.out}/report.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
