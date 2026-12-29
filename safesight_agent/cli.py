"""Command-line interface for safesight-agent (run, eval, share, tasks)."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

from .backends import get_backend
from .config import (
    HF_BENCH_COMMUNITY_URL,
    __version__,
    default_cache_dir,
    default_cve_fix_tasks_path,
)
from .envs.cve_fix.harness import evaluate_predictions, load_cve_fix_tasks
from .envs.research.datastore import DataStore
from .envs.research.grader import grade_predictions_file
from .runner import run_cve_fix_task, run_research_task
from .schema import read_trajectories_jsonl, write_trajectories_jsonl
from .sharing.bundler import create_share_bundle


def _load_jsonl(path: Path | str) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with Path(path).open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def _cmd_run(args: argparse.Namespace) -> int:
    backend = get_backend(
        provider=args.provider,
        model=args.model,
        base_url=args.base_url,
        api_key_env=args.api_key_env,
        timeout=args.timeout,
        mock_mode=args.mock_mode,
    )

    records = []
    if args.env == "research":
        if not args.tasks:
            raise SystemExit("For --env research, provide --tasks <path-to-tasks.jsonl>.")
        sec_path = args.sec_path or os.environ.get("SAFESIGHT_SEC_PATH")
        cve_path = args.cve_path or os.environ.get("SAFESIGHT_CVE_PATH")
        if args.snapshot_dir:
            sec_path = str(Path(args.snapshot_dir) / "sec_filings_bench.parquet")
            cve_path = str(Path(args.snapshot_dir) / "cve_vulnerabilities_bench.parquet")
        if not sec_path or not cve_path:
            raise SystemExit(
                "Provide --snapshot-dir <dir> (or --sec-path and --cve-path, or SAFESIGHT_SEC_PATH/SAFESIGHT_CVE_PATH)."
            )
        store = DataStore(sec_path=sec_path, cve_path=cve_path)
        tasks = _load_jsonl(args.tasks)
        if args.task_ids:
            want = {x.strip() for x in args.task_ids.split(",") if x.strip()}
            tasks = [t for t in tasks if t["task_id"] in want]
        if args.limit:
            tasks = tasks[: args.limit]

        for t in tasks:
            rec = run_research_task(backend=backend, store=store, task=t, max_steps=args.max_steps)
            records.append(rec)
            print(
                f"[research] {rec.task_id}: status={rec.status} score={rec.score.score:.2f} "
                f"steps={len(rec.steps)} ({rec.timing.duration_sec:.2f}s)",
                flush=True,
            )
    else:
        tasks_path = Path(args.tasks) if args.tasks else default_cve_fix_tasks_path()
        tasks_map = load_cve_fix_tasks(tasks_path)
        selected = list(tasks_map.values())
        if args.task_ids:
            want = [x.strip() for x in args.task_ids.split(",") if x.strip()]
            selected = [tasks_map[i] for i in want if i in tasks_map]
        if args.limit:
            selected = selected[: args.limit]

        cache_dir = Path(args.cache_dir) if args.cache_dir else (default_cache_dir() / "repos")
        for t in selected:
            rec = run_cve_fix_task(
                backend=backend,
                task=t,
                cache_dir=cache_dir,
                max_steps=args.max_steps,
                run_eval=args.eval,
                eval_timeout=args.eval_timeout,
                keep_workdir=args.keep_workdirs,
            )
            records.append(rec)
            print(
                f"[cve-fix] {rec.task_id}: status={rec.status} patch_bytes={len((rec.final_output or '').encode('utf-8'))} "
                f"resolved={rec.score.passed} steps={len(rec.steps)} ({rec.timing.duration_sec:.2f}s)",
                flush=True,
            )

    n = write_trajectories_jsonl(args.output, records)
    passed = sum(1 for r in records if r.score.passed is True)
    scored = sum(1 for r in records if r.score.passed is not None)
    print(f"Wrote {n} trajectories to {args.output} (passed={passed}/{scored} scored).")

    if args.share:
        _run_share_flow(
            input_path=args.output,
            out_dir=args.share_out_dir,
            yes_share=args.yes_share,
            endpoint=args.share_endpoint,
            contributor=args.contributor,
        )
    return 0


def _cmd_eval(args: argparse.Namespace) -> int:
    if args.env == "research":
        if not args.tasks:
            raise SystemExit("Provide --tasks <dev.jsonl> for research evaluation.")
        # Accept either trajectory JSONL or predictions JSONL
        rows = read_trajectories_jsonl(args.input)
        tmp_preds = Path(args.report).with_suffix(".preds.jsonl")
        tmp_preds.parent.mkdir(parents=True, exist_ok=True)
        with tmp_preds.open("w", encoding="utf-8") as f:
            for r in rows:
                pred = r["prediction"] if "prediction" in r else r.get("final_output")
                f.write(json.dumps({"task_id": r["task_id"], "prediction": pred}, ensure_ascii=False) + "\n")
        report = grade_predictions_file(args.tasks, str(tmp_preds))
        tmp_preds.unlink(missing_ok=True)
        Path(args.report).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(
            f"[research eval] passed={report.get('passed', 0)}/{report.get('total_graded', 0)} "
            f"avg_score={report.get('avg_score', 0.0):.4f} -> {args.report}"
        )
        return 0

    tasks_path = Path(args.tasks) if args.tasks else default_cve_fix_tasks_path()
    tasks_map = load_cve_fix_tasks(tasks_path)
    rows = read_trajectories_jsonl(args.input)
    preds: Dict[str, str] = {}
    for r in rows:
        iid = r.get("instance_id") or r.get("task_id")
        patch = r["model_patch"] if "model_patch" in r else (r.get("final_output") or "")
        if iid:
            preds[str(iid)] = str(patch)
    cache_dir = Path(args.cache_dir) if args.cache_dir else (default_cache_dir() / "repos")
    report = evaluate_predictions(
        tasks=tasks_map,
        predictions=preds,
        cache_dir=cache_dir,
        workers=args.workers,
        timeout=args.timeout,
        keep_workdirs=args.keep_workdirs,
    )
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    Path(args.report).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        f"[cve-fix eval] resolved={report['resolved']}/{report['tasks_evaluated']} "
        f"({report['resolved_rate']:.1%}) -> {args.report}"
    )
    return 0


def _run_share_flow(
    input_path: str,
    out_dir: str,
    yes_share: bool,
    endpoint: str | None,
    contributor: str,
) -> int:
    def prompt_confirm(preview: str) -> bool:
        print(preview)
        ans = input("Create scrubbed share bundle with the above contents? [y/N]: ").strip().lower()
        return ans in ("y", "yes")

    token = os.environ.get("SAFESIGHT_SHARE_TOKEN")
    res = create_share_bundle(
        input_path=input_path,
        output_dir=out_dir,
        consent=yes_share,
        confirm_fn=None if yes_share else prompt_confirm,
        endpoint=endpoint,
        endpoint_token=token,
        contributor=contributor,
    )
    if not res.get("shared"):
        print("Sharing cancelled. Nothing was written or uploaded.")
        return 0
    if yes_share:
        print(res["preview"])
    print(f"Share bundle created: {res['bundle_path']}")
    print(f"Records: {res['record_count']} | SHA-256: {res['sha256'][:16]}...")
    if res.get("upload"):
        print(f"Uploaded to {res['upload']['endpoint']} (HTTP {res['upload']['status_code']}).")
    else:
        print(f"Submit at Hugging Face Community tab: {HF_BENCH_COMMUNITY_URL}")
    return 0


def _cmd_share(args: argparse.Namespace) -> int:
    return _run_share_flow(
        input_path=args.input,
        out_dir=args.output_dir,
        yes_share=args.yes_share,
        endpoint=args.endpoint,
        contributor=args.contributor,
    )


def _cmd_tasks(args: argparse.Namespace) -> int:
    tasks_path = Path(args.tasks) if args.tasks else default_cve_fix_tasks_path()
    rows = _load_jsonl(tasks_path)
    print(f"Tasks in {tasks_path}: {len(rows)}")
    for r in rows[: args.limit]:
        tid = r.get("instance_id") or r.get("task_id")
        meta = r.get("language") or r.get("task_family") or ""
        print(f"  - {tid} ({meta})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="safesight",
        description="SafeSight Agent: open-source agent runtime, evaluation harness, and opt-in trajectory sharing.",
    )
    ap.add_argument("--version", action="version", version=f"safesight-agent {__version__}")
    sub = ap.add_subparsers(dest="command", required=True)

    # safesight run
    p_run = sub.add_parser("run", help="Run an agent on research or cve-fix tasks and record JSONL trajectories.")
    p_run.add_argument("--env", required=True, choices=["research", "cve-fix"])
    p_run.add_argument("--provider", default="mock", choices=["mock", "openai", "groq", "openai-compat", "anthropic", "gemini"])
    p_run.add_argument("--model", default=None)
    p_run.add_argument("--base-url", default=None, help="Base URL for openai-compat or custom endpoints")
    p_run.add_argument("--api-key-env", default=None, help="Override API key environment variable")
    p_run.add_argument("--mock-mode", default="scripted", choices=["scripted", "gold"])
    p_run.add_argument("--tasks", default=None, help="Path to tasks JSONL (defaults to bundled cve_fix_sample.jsonl for cve-fix)")
    p_run.add_argument("--task-ids", default=None, help="Comma-separated subset of task IDs")
    p_run.add_argument("--limit", type=int, default=None, help="Limit number of tasks")
    p_run.add_argument("--snapshot-dir", default=None, help="Directory containing sec_filings_bench.parquet and cve_vulnerabilities_bench.parquet")
    p_run.add_argument("--sec-path", default=None)
    p_run.add_argument("--cve-path", default=None)
    p_run.add_argument("--cache-dir", default=None, help="Bare git repo cache directory for cve-fix")
    p_run.add_argument("--max-steps", type=int, default=12)
    p_run.add_argument("--timeout", type=int, default=120)
    p_run.add_argument("--eval", action="store_true", help="Run local test harness immediately after each cve-fix task")
    p_run.add_argument("--eval-timeout", type=int, default=300)
    p_run.add_argument("--keep-workdirs", action="store_true")
    p_run.add_argument("--output", required=True, help="Output trajectories JSONL path")
    # Opt-in sharing flags (OFF by default)
    p_run.add_argument("--share", action="store_true", help="Opt-in: prepare a scrubbed share bundle after the run (off by default)")
    p_run.add_argument("--yes-share", action="store_true", help="Explicit non-interactive consent for --share")
    p_run.add_argument("--share-out-dir", default="./share_bundles")
    p_run.add_argument("--share-endpoint", default=None, help="Optional HTTP endpoint to upload the scrubbed bundle")
    p_run.add_argument("--contributor", default="anonymous")
    p_run.set_defaults(func=_cmd_run)

    # safesight eval
    p_eval = sub.add_parser("eval", help="Score a trajectories or predictions JSONL file.")
    p_eval.add_argument("--env", required=True, choices=["research", "cve-fix"])
    p_eval.add_argument("--input", required=True, help="Trajectories or predictions JSONL")
    p_eval.add_argument("--tasks", default=None, help="Tasks JSONL path")
    p_eval.add_argument("--report", required=True, help="Output JSON report path")
    p_eval.add_argument("--cache-dir", default=None)
    p_eval.add_argument("--workers", type=int, default=2)
    p_eval.add_argument("--timeout", type=int, default=300)
    p_eval.add_argument("--keep-workdirs", action="store_true")
    p_eval.set_defaults(func=_cmd_eval)

    # safesight share
    p_share = sub.add_parser("share", help="Opt-in: scrub a trajectory JSONL file and build a shareable bundle.")
    p_share.add_argument("--input", required=True, help="Input trajectories JSONL")
    p_share.add_argument("--output-dir", default="./share_bundles", help="Directory to write the scrubbed .tar.gz bundle")
    p_share.add_argument("--yes-share", action="store_true", help="Explicit non-interactive consent after preview")
    p_share.add_argument("--endpoint", default=None, help="Optional HTTP POST endpoint (default: local bundle only)")
    p_share.add_argument("--contributor", default="anonymous")
    p_share.set_defaults(func=_cmd_share)

    # safesight tasks
    p_tasks = sub.add_parser("tasks", help="List tasks in a tasks JSONL file (defaults to bundled CVE-Fix free sample).")
    p_tasks.add_argument("--tasks", default=None)
    p_tasks.add_argument("--limit", type=int, default=50)
    p_tasks.set_defaults(func=_cmd_tasks)

    return ap


def main(argv: List[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
