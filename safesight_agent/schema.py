"""Open JSONL trajectory schema (safesight.trajectory.v1) for recording and validating agent runs."""
from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from .config import SCHEMA_VERSION, __version__


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass
class ToolCallRecord:
    name: str
    arguments: Dict[str, Any] = field(default_factory=dict)
    result: Any = None
    duration_ms: int = 0
    error: Optional[str] = None


@dataclass
class StepRecord:
    step_index: int
    thought: str = ""
    tool_calls: List[ToolCallRecord] = field(default_factory=list)
    assistant_text: str = ""
    duration_ms: int = 0


@dataclass
class TimingRecord:
    started_at: str = field(default_factory=utc_now_iso)
    finished_at: str = field(default_factory=utc_now_iso)
    duration_sec: float = 0.0


@dataclass
class ScoreRecord:
    passed: Optional[bool] = None
    score: float = 0.0
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class TrajectoryRecord:
    """Single task execution trajectory in safesight.trajectory.v1 JSONL format."""

    task_id: str
    environment: str  # "research" | "cve-fix"
    provider: str
    model: str
    prompt: str
    status: str  # "submitted" | "max_steps" | "error"
    final_output: Any  # JSON answer (research) or unified diff patch (cve-fix)
    steps: List[StepRecord] = field(default_factory=list)
    score: ScoreRecord = field(default_factory=ScoreRecord)
    timing: TimingRecord = field(default_factory=TimingRecord)
    task_metadata: Dict[str, Any] = field(default_factory=dict)
    usage: Dict[str, Any] = field(default_factory=dict)
    schema_version: str = SCHEMA_VERSION
    toolkit_version: str = __version__
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TrajectoryRecord":
        steps = [
            StepRecord(
                step_index=int(s.get("step_index", i + 1)),
                thought=str(s.get("thought") or ""),
                tool_calls=[
                    ToolCallRecord(
                        name=str(tc.get("name") or ""),
                        arguments=dict(tc.get("arguments") or {}),
                        result=tc.get("result"),
                        duration_ms=int(tc.get("duration_ms") or 0),
                        error=tc.get("error"),
                    )
                    for tc in (s.get("tool_calls") or [])
                ],
                assistant_text=str(s.get("assistant_text") or ""),
                duration_ms=int(s.get("duration_ms") or 0),
            )
            for i, s in enumerate(data.get("steps") or [])
        ]
        sc = data.get("score") or {}
        tm = data.get("timing") or {}
        return cls(
            schema_version=str(data.get("schema_version") or SCHEMA_VERSION),
            toolkit_version=str(data.get("toolkit_version") or __version__),
            run_id=str(data.get("run_id") or uuid.uuid4().hex),
            task_id=str(data["task_id"]),
            environment=str(data["environment"]),
            provider=str(data["provider"]),
            model=str(data["model"]),
            prompt=str(data.get("prompt") or ""),
            status=str(data.get("status") or "submitted"),
            final_output=data.get("final_output"),
            steps=steps,
            score=ScoreRecord(
                passed=sc.get("passed"),
                score=float(sc.get("score") or 0.0),
                details=dict(sc.get("details") or {}),
            ),
            timing=TimingRecord(
                started_at=str(tm.get("started_at") or ""),
                finished_at=str(tm.get("finished_at") or ""),
                duration_sec=float(tm.get("duration_sec") or 0.0),
            ),
            task_metadata=dict(data.get("task_metadata") or {}),
            usage=dict(data.get("usage") or {}),
            error=data.get("error"),
        )


REQUIRED_TOP_LEVEL_KEYS = {
    "schema_version",
    "task_id",
    "environment",
    "provider",
    "model",
    "status",
    "steps",
    "final_output",
    "score",
    "timing",
}


def validate_trajectory_dict(record: Dict[str, Any]) -> List[str]:
    """Return a list of schema validation errors (empty list means valid)."""
    errors: List[str] = []
    if not isinstance(record, dict):
        return ["Record must be a JSON object."]
    missing = sorted(REQUIRED_TOP_LEVEL_KEYS - set(record.keys()))
    if missing:
        errors.append(f"Missing required keys: {', '.join(missing)}")
    if record.get("environment") not in ("research", "cve-fix"):
        errors.append(f"Invalid environment: {record.get('environment')!r}")
    if not isinstance(record.get("steps"), list):
        errors.append("'steps' must be a list.")
    if not isinstance(record.get("score"), dict):
        errors.append("'score' must be an object.")
    if not isinstance(record.get("timing"), dict):
        errors.append("'timing' must be an object.")
    return errors


def write_trajectories_jsonl(path: Path | str, records: Iterable[TrajectoryRecord]) -> int:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with p.open("w", encoding="utf-8") as f:
        for rec in records:
            f.write(rec.to_json() + "\n")
            count += 1
    return count


def read_trajectories_jsonl(path: Path | str) -> List[Dict[str, Any]]:
    p = Path(path)
    rows: List[Dict[str, Any]] = []
    with p.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows
