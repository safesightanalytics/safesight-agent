from pathlib import Path

from safesight_agent.schema import (
    ScoreRecord,
    StepRecord,
    TimingRecord,
    ToolCallRecord,
    TrajectoryRecord,
    read_trajectories_jsonl,
    validate_trajectory_dict,
    write_trajectories_jsonl,
)


def test_trajectory_roundtrip_and_validation(tmp_path: Path):
    rec = TrajectoryRecord(
        task_id="bench_demo_001",
        environment="research",
        provider="mock",
        model="mock-scripted",
        prompt="Look up CVE-2026-0001.",
        status="submitted",
        final_output={"cvss_base_score": 9.8},
        steps=[
            StepRecord(
                step_index=1,
                assistant_text="Checking CVE.",
                tool_calls=[
                    ToolCallRecord(
                        name="get_cve",
                        arguments={"cve_id": "CVE-2026-0001"},
                        result={"cvss_base_score": 9.8},
                        duration_ms=4,
                    )
                ],
                duration_ms=6,
            )
        ],
        score=ScoreRecord(passed=True, score=1.0, details={"exact": True}),
        timing=TimingRecord(started_at="2026-12-26T00:00:00Z", finished_at="2026-12-26T00:00:01Z", duration_sec=1.0),
    )

    out = tmp_path / "traj.jsonl"
    assert write_trajectories_jsonl(out, [rec]) == 1
    rows = read_trajectories_jsonl(out)
    assert len(rows) == 1
    assert validate_trajectory_dict(rows[0]) == []

    parsed = TrajectoryRecord.from_dict(rows[0])
    assert parsed.task_id == rec.task_id
    assert parsed.score.passed is True
    assert parsed.steps[0].tool_calls[0].name == "get_cve"


def test_validate_catches_missing_keys_and_bad_env():
    errs = validate_trajectory_dict({"task_id": "x", "environment": "invalid"})
    assert any("Missing required keys" in e for e in errs)
    assert any("Invalid environment" in e for e in errs)
