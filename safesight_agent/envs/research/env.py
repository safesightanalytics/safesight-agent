"""Gym-like deterministic RL / evaluation environment for SEC and CVE tool-use agents."""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Tuple
from .datastore import DataStore
from .tools import ToolRegistry, TOOL_SCHEMAS_OPENAI
from .grader import grade_prediction


def truncate_observation(obs: Any, max_chars: int = 1200) -> str:
    raw = json.dumps(obs, ensure_ascii=False, sort_keys=True)
    if len(raw) <= max_chars:
        return raw
    return raw[: max_chars - 18] + "... [truncated]"


class AgentEnvironment:
    """Gym-style environment: reset(task) -> observation, step(tool_call) -> (obs, reward, done, info)."""

    def __init__(
        self,
        store: DataStore,
        max_steps: int = 12,
        max_obs_chars: int = 1200,
    ) -> None:
        self.store = store
        self.registry = ToolRegistry(store)
        self.max_steps = max_steps
        self.max_obs_chars = max_obs_chars
        self.current_task: Optional[Dict[str, Any]] = None
        self.step_count: int = 0
        self.done: bool = False
        self.history: List[Dict[str, Any]] = []

    def reset(self, task: Dict[str, Any]) -> Dict[str, Any]:
        self.current_task = task
        self.step_count = 0
        self.done = False
        self.history = []
        return {
            "task_id": task["task_id"],
            "prompt": task["prompt"],
            "domain": task.get("domain", ""),
            "difficulty": task.get("difficulty", ""),
            "max_steps": self.max_steps,
            "available_tools": self.registry.list_tools(),
            "tool_schemas": TOOL_SCHEMAS_OPENAI,
        }

    def step(
        self,
        tool_call: Dict[str, Any],
        thought: str = "",
    ) -> Tuple[Dict[str, Any], float, bool, Dict[str, Any]]:
        if self.current_task is None:
            raise RuntimeError("Call reset(task) before step().")
        if self.done:
            raise RuntimeError("Episode already finished. Call reset(task) to start a new one.")

        name = str(tool_call.get("name") or "")
        args = tool_call.get("arguments") or {}

        if name == "final_answer":
            answer = args.get("answer")
            if "gold_answer" in self.current_task:
                grade = grade_prediction(self.current_task, answer)
            else:
                grade = {"passed": None, "score": 0.0, "details": {"reason": "public_test_no_gold"}}
            self.done = True
            info = {
                "step_count": self.step_count,
                "grader_result": grade,
                "final_answer": answer,
            }
            return {"status": "submitted", "grader_result": grade}, float(grade["score"]), True, info

        self.step_count += 1
        raw_obs = self.registry.call(name, args)
        obs_str = truncate_observation(raw_obs, self.max_obs_chars)

        self.history.append(
            {
                "step_index": self.step_count,
                "thought": thought,
                "tool_call": {"name": name, "arguments": args},
                "observation": obs_str,
            }
        )

        if self.step_count >= self.max_steps:
            self.done = True
            grade = {"passed": False, "score": 0.0, "details": {"reason": "max_steps_exceeded"}}
            return (
                {"observation": raw_obs, "observation_text": obs_str, "status": "max_steps_exceeded"},
                0.0,
                True,
                {"step_count": self.step_count, "grader_result": grade},
            )

        return (
            {"observation": raw_obs, "observation_text": obs_str, "status": "ok"},
            0.0,
            False,
            {"step_count": self.step_count},
        )
