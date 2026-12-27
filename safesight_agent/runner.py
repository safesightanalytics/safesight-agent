"""Unified tool-using agent runner for SEC/CVE research and CVE-Fix coding environments."""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from .backends.base import LLMBackend
from .envs.cve_fix.harness import evaluate_patch
from .envs.cve_fix.sandbox import CVEFixSandbox
from .envs.cve_fix.tools import (
    CVE_FIX_SCHEMAS_ANTHROPIC,
    CVE_FIX_SCHEMAS_GEMINI,
    CVE_FIX_SCHEMAS_OPENAI,
)
from .envs.research.datastore import DataStore
from .envs.research.env import AgentEnvironment
from .envs.research.tools import (
    TOOL_SCHEMAS_ANTHROPIC,
    TOOL_SCHEMAS_GEMINI,
    TOOL_SCHEMAS_OPENAI,
)
from .schema import (
    ScoreRecord,
    StepRecord,
    TimingRecord,
    ToolCallRecord,
    TrajectoryRecord,
    utc_now_iso,
)

RESEARCH_SYSTEM_PROMPT = (
    "You are an analytical research agent with access to deterministic tools over "
    "SEC EDGAR 10-K/8-K filings and NVD/CISA KEV vulnerability records, plus calculator "
    "and date_diff utilities. Use the tools to gather exact facts, verify arithmetic with "
    "calculator or date_diff, and respond with ONLY a clean JSON object matching the "
    "requested keys as your final answer."
)

CVE_FIX_SYSTEM_PROMPT = (
    "You are a security-engineering coding agent working inside a checked-out repository "
    "at a vulnerable commit. Inspect the repository with list_files, search_code, and read_file, "
    "implement a minimal, clean security fix with edit_file, verify with run_shell and git_diff "
    "when possible, and finish by calling submit_patch."
)


def parse_json_from_text(text: str) -> Any:
    """Extract a JSON object from model text (handles markdown code fences)."""
    if not isinstance(text, str):
        return text
    s = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", s, re.DOTALL)
    if fence:
        s = fence.group(1).strip()
    try:
        return json.loads(s)
    except Exception:
        pass
    m = re.search(r"\{[\s\S]*\}", s)
    if m:
        try:
            return json.loads(m.group(0))
        except Exception:
            pass
    return text


def _merge_usage(acc: Dict[str, Any], turn_usage: Dict[str, Any]) -> None:
    for k, v in turn_usage.items():
        if isinstance(v, (int, float)):
            acc[k] = acc.get(k, 0) + v


def run_research_task(
    backend: LLMBackend,
    store: DataStore,
    task: Dict[str, Any],
    max_steps: int = 12,
) -> TrajectoryRecord:
    """Run one SEC/CVE research task and return its recorded TrajectoryRecord."""
    started_at = utc_now_iso()
    t0 = time.perf_counter()

    env = AgentEnvironment(store=store, max_steps=max_steps)
    env.reset(task)

    tool_schemas = {
        "openai": TOOL_SCHEMAS_OPENAI,
        "anthropic": TOOL_SCHEMAS_ANTHROPIC,
        "gemini": TOOL_SCHEMAS_GEMINI,
    }
    state = backend.start_conversation(
        system_prompt=RESEARCH_SYSTEM_PROMPT,
        user_prompt=task["prompt"],
        tool_schemas=tool_schemas,
        task=task,
    )

    steps: List[StepRecord] = []
    usage: Dict[str, Any] = {}
    status = "max_steps"
    final_output: Any = {}
    score_rec = ScoreRecord(passed=None, score=0.0, details={})
    err_msg: Optional[str] = None

    try:
        for step_idx in range(1, max_steps + 1):
            st0 = time.perf_counter()
            turn = backend.next_turn(state)
            _merge_usage(usage, turn.usage)

            if not turn.tool_calls:
                final_output = parse_json_from_text(turn.text)
                step_out, _, _, info = env.step({"name": "final_answer", "arguments": {"answer": final_output}})
                gr = info.get("grader_result") or step_out.get("grader_result") or {}
                score_rec = ScoreRecord(
                    passed=gr.get("passed"),
                    score=float(gr.get("score") or 0.0),
                    details=dict(gr.get("details") or {}),
                )
                steps.append(
                    StepRecord(
                        step_index=step_idx,
                        thought="",
                        tool_calls=[],
                        assistant_text=turn.text,
                        duration_ms=int((time.perf_counter() - st0) * 1000),
                    )
                )
                status = "submitted"
                break

            tc_records: List[ToolCallRecord] = []
            tool_results_for_llm: List[Dict[str, Any]] = []
            env_done = False

            for tc in turn.tool_calls:
                tt0 = time.perf_counter()
                step_out, _, done, _ = env.step({"name": tc.name, "arguments": tc.arguments})
                obs = step_out.get("observation", step_out)
                tc_records.append(
                    ToolCallRecord(
                        name=tc.name,
                        arguments=tc.arguments,
                        result=obs,
                        duration_ms=int((time.perf_counter() - tt0) * 1000),
                    )
                )
                tool_results_for_llm.append({"id": tc.id, "name": tc.name, "output": obs})
                if done:
                    env_done = True
                    break

            steps.append(
                StepRecord(
                    step_index=step_idx,
                    thought="",
                    tool_calls=tc_records,
                    assistant_text=turn.text,
                    duration_ms=int((time.perf_counter() - st0) * 1000),
                )
            )
            backend.append_tool_results(state, tool_results_for_llm)
            if env_done:
                status = "max_steps"
                break
    except Exception as exc:
        status = "error"
        err_msg = f"{type(exc).__name__}: {exc}"

    finished_at = utc_now_iso()
    dur = round(time.perf_counter() - t0, 3)

    return TrajectoryRecord(
        task_id=str(task["task_id"]),
        environment="research",
        provider=backend.provider_name,
        model=backend.model,
        prompt=str(task["prompt"]),
        status=status,
        final_output=final_output,
        steps=steps,
        score=score_rec,
        timing=TimingRecord(started_at=started_at, finished_at=finished_at, duration_sec=dur),
        task_metadata={
            "task_family": task.get("task_family", ""),
            "domain": task.get("domain", ""),
            "difficulty": task.get("difficulty", ""),
        },
        usage=usage,
        error=err_msg,
    )


def run_cve_fix_task(
    backend: LLMBackend,
    task: Dict[str, Any],
    cache_dir: Path | str,
    max_steps: int = 20,
    run_eval: bool = False,
    eval_timeout: int = 300,
    keep_workdir: bool = False,
    local_repo_path: Optional[Path | str] = None,
) -> TrajectoryRecord:
    """Run one CVE-Fix coding task in a sandboxed checkout and optionally score via harness."""
    started_at = utc_now_iso()
    t0 = time.perf_counter()

    sandbox = CVEFixSandbox(cache_dir=cache_dir, max_steps=max_steps, keep_workdir=keep_workdir)
    steps: List[StepRecord] = []
    usage: Dict[str, Any] = {}
    status = "max_steps"
    final_patch = ""
    score_rec = ScoreRecord(passed=None, score=0.0, details={"evaluated": False})
    err_msg: Optional[str] = None

    tool_schemas = {
        "openai": CVE_FIX_SCHEMAS_OPENAI,
        "anthropic": CVE_FIX_SCHEMAS_ANTHROPIC,
        "gemini": CVE_FIX_SCHEMAS_GEMINI,
    }

    try:
        sandbox.reset(task, local_repo_path=local_repo_path)
        user_prompt = (
            f"Repository: {task.get('repo', '')}\n"
            f"Language: {task.get('language', '')} ({task.get('ecosystem', '')})\n"
            f"Instance ID: {task['instance_id']}\n\n"
            f"Problem Statement:\n{task['problem_statement']}"
        )
        state = backend.start_conversation(
            system_prompt=CVE_FIX_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            tool_schemas=tool_schemas,
            task=task,
        )

        for step_idx in range(1, max_steps + 1):
            st0 = time.perf_counter()
            turn = backend.next_turn(state)
            _merge_usage(usage, turn.usage)

            if not turn.tool_calls:
                final_patch = sandbox.get_patch()
                steps.append(
                    StepRecord(
                        step_index=step_idx,
                        thought="",
                        tool_calls=[],
                        assistant_text=turn.text,
                        duration_ms=int((time.perf_counter() - st0) * 1000),
                    )
                )
                status = "submitted"
                break

            tc_records: List[ToolCallRecord] = []
            tool_results_for_llm: List[Dict[str, Any]] = []
            done_now = False

            for tc in turn.tool_calls:
                tt0 = time.perf_counter()
                obs, done = sandbox.step({"name": tc.name, "arguments": tc.arguments})
                tc_records.append(
                    ToolCallRecord(
                        name=tc.name,
                        arguments=tc.arguments,
                        result=obs,
                        duration_ms=int((time.perf_counter() - tt0) * 1000),
                    )
                )
                tool_results_for_llm.append({"id": tc.id, "name": tc.name, "output": obs})
                if done:
                    done_now = True
                    status = "submitted" if tc.name == "submit_patch" else "max_steps"
                    break

            steps.append(
                StepRecord(
                    step_index=step_idx,
                    thought="",
                    tool_calls=tc_records,
                    assistant_text=turn.text,
                    duration_ms=int((time.perf_counter() - st0) * 1000),
                )
            )
            backend.append_tool_results(state, tool_results_for_llm)
            if done_now:
                break

        final_patch = sandbox.get_patch()
    except Exception as exc:
        status = "error"
        err_msg = f"{type(exc).__name__}: {exc}"
    finally:
        sandbox.cleanup()

    if run_eval and status != "error":
        eval_res = evaluate_patch(
            task=task,
            model_patch=final_patch,
            cache_dir=cache_dir,
            timeout=eval_timeout,
            keep_workdir=keep_workdir,
        )
        resolved = bool(eval_res.get("resolved"))
        score_rec = ScoreRecord(
            passed=resolved,
            score=1.0 if resolved else 0.0,
            details=eval_res,
        )

    finished_at = utc_now_iso()
    dur = round(time.perf_counter() - t0, 3)

    return TrajectoryRecord(
        task_id=str(task["instance_id"]),
        environment="cve-fix",
        provider=backend.provider_name,
        model=backend.model,
        prompt=str(task["problem_statement"]),
        status=status,
        final_output=final_patch,
        steps=steps,
        score=score_rec,
        timing=TimingRecord(started_at=started_at, finished_at=finished_at, duration_sec=dur),
        task_metadata={
            "repo": task.get("repo", ""),
            "language": task.get("language", ""),
            "ecosystem": task.get("ecosystem", ""),
            "cve_id": task.get("cve_id", ""),
            "split": task.get("split", ""),
        },
        usage=usage,
        error=err_msg,
    )
