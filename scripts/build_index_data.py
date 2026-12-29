#!/usr/bin/env python3
"""Build docs/data/leaderboard.json for the Safe Sight Fresh Bug-Fix Index.

Reads only public leaderboard files that are committed under docs/data/sources/:

  docs/data/sources/fresh-bugfix-leaderboard.csv   copy of hf-space/leaderboard.csv
  docs/data/sources/stats_<month>.json             copy of stats_<month>.json (one per slice)

Monthly refresh (after the leaderboard CSV is rebuilt, before anything is published):

  cp /workspace/ai-data/fresh-bugfix-leaderboard/hf-space/leaderboard.csv docs/data/sources/
  cp /workspace/ai-data/fresh-bugfix-leaderboard/stats_<month>.json docs/data/sources/
  python3 scripts/build_index_data.py

The script never reads PRIVATE_eval_answers/ or run trajectories. It refuses to write
output that mentions private answer folders, and it checks that every scored row is
internally consistent (resolved / total matches resolved_pct).

Options:
  --sources DIR   directory holding the source copies (default docs/data/sources)
  --out FILE      output JSON (default docs/data/leaderboard.json)
  --check         do not write; exit 1 if the output file is missing or out of date
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
LANGS = [("go", "Go"), ("python", "Python"), ("javascript", "JavaScript"), ("typescript", "TypeScript")]
FORBIDDEN = ("PRIVATE_eval_answers", "PRIVATE_test_answers", "eval_full.jsonl", "test_with_answers")


def month_label(month: str) -> str:
    y, m = month.split("-")
    return f"{MONTHS[int(m) - 1]} {y}"


def num(value: str):
    value = (value or "").strip()
    if value == "":
        return None
    f = float(value)
    return int(f) if f.is_integer() else f


def kind_of(agent_type: str, model: str) -> str:
    t = agent_type.lower()
    if "reference" in t or model.lower().startswith("gold patch"):
        return "reference"
    if "baseline" in t or model.lower().startswith("empty patch"):
        return "baseline"
    return "model"


def build(sources: Path) -> dict:
    csv_path = sources / "fresh-bugfix-leaderboard.csv"
    with csv_path.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    stats = {}
    for p in sorted(sources.glob("stats_*.json")):
        s = json.loads(p.read_text(encoding="utf-8"))
        stats[s["month"]] = s

    slices: dict[str, dict] = {}
    for row in rows:
        month = row["month"].strip()
        if not re.fullmatch(r"\d{4}-\d{2}", month):
            raise SystemExit(f"bad month value: {month!r}")
        sl = slices.setdefault(month, {"month": month, "label": month_label(month), "entries": []})
        resolved = num(row["resolved"])
        total = num(row["total_tasks"])
        pct = num(row["resolved_pct"])
        pending = resolved is None or pct is None
        if not pending and total:
            if abs(100.0 * resolved / total - float(pct)) > 0.06:
                raise SystemExit(f"{row['model_name']} {month}: resolved/total does not match resolved_pct")
        entry = {
            "rank": num(row["rank"]),
            "model": row["model_name"].strip(),
            "organization": row["organization"].strip(),
            "agent_type": row["agent_type"].strip(),
            "kind": kind_of(row["agent_type"], row["model_name"]),
            "status": "pending" if pending else "scored",
            "resolved": resolved,
            "total": total,
            "resolved_pct": pct,
            "by_language_pct": {label: num(row.get(f"{key}_resolved_pct", "")) for key, label in LANGS},
            "nonempty_patches": num(row["nonempty_patches"]),
            "avg_steps": num(row["avg_steps"]),
            "avg_tool_calls": num(row["avg_tool_calls"]),
            "max_steps": num(row["max_steps"]),
            "harness": row["harness"].strip(),
            "date": row["submission_date"].strip(),
            "notes": row["notes"].strip(),
        }
        sl["entries"].append(entry)

    out_slices = []
    for month in sorted(slices, reverse=True):
        sl = slices[month]
        s = stats.get(month)
        if s:
            rng = s.get("merged_date_range", {})
            sl["tasks"] = s.get("tasks_total")
            sl["repos"] = s.get("distinct_repos")
            sl["by_language"] = s.get("by_language", {})
            sl["by_license"] = s.get("by_license", {})
            sl["merged_from"] = (rng.get("min") or "")[:10]
            sl["merged_to"] = (rng.get("max") or "")[:10]
            sl["fail_to_pass_tests"] = s.get("fail_to_pass_tests_total")
            sl["pass_to_pass_tests"] = s.get("pass_to_pass_tests_total")
        else:
            totals = [e["total"] for e in sl["entries"] if e["total"]]
            sl["tasks"] = totals[0] if totals else None

        def order(e):
            group = {"reference": 0, "model": 1, "baseline": 2}[e["kind"]]
            pending = 1 if e["status"] == "pending" else 0
            score = -(e["resolved_pct"] or 0)
            return (group, pending, score, e["model"])

        sl["entries"].sort(key=order)
        models = [e for e in sl["entries"] if e["kind"] == "model" and e["status"] == "scored"]
        sl["models_scored"] = len(models)
        sl["best_model"] = models[0]["model"] if models else None
        sl["best_model_pct"] = models[0]["resolved_pct"] if models else None
        out_slices.append(sl)

    dates = [e["date"] for sl in out_slices for e in sl["entries"] if e["date"]]
    return {
        "title": "Safe Sight Fresh Bug-Fix Index",
        "publisher": "Safe Sight Analytics, LLC",
        "metric": "% resolved",
        "latest_slice": out_slices[0]["month"] if out_slices else None,
        "results_updated": max(dates) if dates else None,
        "generated_by": "scripts/build_index_data.py",
        "sources": [
            "docs/data/sources/fresh-bugfix-leaderboard.csv",
            "docs/data/sources/stats_<month>.json",
        ],
        "slices": out_slices,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sources", type=Path, default=ROOT / "docs" / "data" / "sources")
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "data" / "leaderboard.json")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    data = build(args.sources)
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    for bad in FORBIDDEN:
        if bad in text:
            raise SystemExit(f"refusing to write: output mentions {bad}")

    if args.check:
        current = args.out.read_text(encoding="utf-8") if args.out.exists() else ""
        if current != text:
            print(f"{args.out} is out of date; run scripts/build_index_data.py", file=sys.stderr)
            return 1
        print(f"{args.out} is up to date")
        return 0

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8")
    n = sum(len(sl["entries"]) for sl in data["slices"])
    print(f"wrote {args.out} ({len(data['slices'])} slice(s), {n} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
