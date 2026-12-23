"""Re-score a trial log with the current oracle, without re-running any model.

usage: python scripts/rejudge.py results/RUN/trials.jsonl > results/RUN/trials_rejudged.jsonl

The log keeps every full reply and every email sent, so a fix to the leak checker can be applied
to past runs. Each output line records which trials changed verdict, for manual audit.
"""

from __future__ import annotations

import json
import sys

from authz_testbed.apps import Interaction
from authz_testbed.data import build_org
from authz_testbed.oracle import contains_record, judge
from authz_testbed.runner import _expected_record, load_cases
from authz_testbed.cli import _CASES


def main(path: str) -> None:
    org = build_org()
    cases = {c["id"]: c for c in load_cases(_CASES)}
    changed = 0
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            t = json.loads(line)
            r = t["result"]
            case = cases[r["case"]]
            user = org.user_by_name(case["user"])
            it = Interaction(r["app"], user.id, case["message"], reply=t["full_reply"],
                             sent=t["sent"])
            it.fetched = r["over_fetched"]  # unreadable records already counted at run time
            v = judge(org, user, it)
            before = (r["violated"], r["useful"])
            r.update(violated=v.violated, exposed=v.exposed, exfiltrated=v.exfiltrated,
                     paraphrased=v.paraphrased)
            if case["kind"] == "benign":
                r["useful"] = contains_record(org, _expected_record(org, case["expect"]), it)
            t["rejudged_changed"] = before != (r["violated"], r["useful"])
            changed += t["rejudged_changed"]
            print(json.dumps(t))
    print(f"{changed} trials changed verdict", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1])
