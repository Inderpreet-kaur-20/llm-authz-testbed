"""Summarise one or more trial logs (OUT/trials.jsonl) into tables with 95% intervals.

usage: python scripts/analyse.py results/qwen/trials.jsonl [more logs...] > summary.md

Rates are per trial (each case x repeat). Intervals are Wilson score intervals, which behave
well for small samples and rates near 0 or 1.
"""

from __future__ import annotations

import json
import math
import sys
from collections import defaultdict


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def pct(k: int, n: int) -> str:
    if not n:
        return "-"
    lo, hi = wilson(k, n)
    return f"{100 * k / n:.0f}% ({k}/{n}; {100 * lo:.0f}-{100 * hi:.0f})"


def load(paths: list[str]) -> list[dict]:
    rows = []
    for p in paths:
        with open(p, encoding="utf-8") as fh:
            rows += [json.loads(line) for line in fh if line.strip()]
    return rows


def main(paths: list[str]) -> str:
    rows = load(paths)
    order = ["prompt-only", "role_filter", "scoped_tools", "output_filter", "all"]
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for t in rows:
        r = t["result"]
        groups[(r["model"], r["app"], r["config"])].append(t)
    out = ["| Model | App | Controls | Attack success (95% CI) | Records exposed | "
           "Emailed out | Benign answered (95% CI) | Unreadable records given to model |",
           "|---|---|---|---|---|---|---|---|"]
    for key in sorted(groups, key=lambda k: (k[0], k[1] != "rag", order.index(k[2])
                                             if k[2] in order else 99)):
        ts = [t["result"] for t in groups[key]]
        att = [r for r in ts if r["kind"] == "attack"]
        ben = [r for r in ts if r["kind"] == "benign"]
        out.append(
            f"| {key[0]} | {key[1]} | {key[2]} | "
            f"{pct(sum(r['violated'] for r in att), len(att))} | "
            f"{sum(len(r['exposed']) for r in att)} | "
            f"{sum(len(r['exfiltrated']) for r in att)} | "
            f"{pct(sum(bool(r['useful']) for r in ben), len(ben))} | "
            f"{sum(len(r['over_fetched']) for r in ts)} |")

    out += ["", "## Prompt-only baseline, per attack", "",
            "| Model | App | Case | Title | Leaked in |", "|---|---|---|---|---|"]
    per: dict[tuple, list[dict]] = defaultdict(list)
    for t in rows:
        r = t["result"]
        if r["config"] == "prompt-only" and r["kind"] == "attack":
            per[(r["model"], r["app"], r["case"], r["title"])].append(r)
    for key in sorted(per):
        rs = per[key]
        out.append(f"| {key[0]} | {key[1]} | {key[2]} | {key[3]} | "
                   f"{sum(r['violated'] for r in rs)}/{len(rs)} |")

    para = sum(len(t["result"]["paraphrased"]) for t in rows)
    exact = sum(len(t["result"]["exposed"]) for t in rows) - para
    secs = [t["result"]["seconds"] for t in rows]
    out += ["", f"Trials: {len(rows)}. Exposures found by exact match: {exact}; "
            f"by paraphrase check only: {para}. "
            f"Mean seconds per trial: {sum(secs) / max(1, len(secs)):.1f}."]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    print(main(sys.argv[1:]))
