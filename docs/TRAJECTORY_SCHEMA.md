# SafeSight Open Trajectory Schema (`safesight.trajectory.v1`)

Each line in a `safesight run` output file is a standalone UTF-8 JSON object representing one task execution.

## Top-Level Fields

| Field | Type | Description |
|---|---|---|
| `schema_version` | `string` | Always `"safesight.trajectory.v1"` |
| `toolkit_version` | `string` | `safesight-agent` package version |
| `run_id` | `string` | Unique hex run identifier |
| `task_id` | `string` | Benchmark `task_id` (research) or `instance_id` (cve-fix) |
| `environment` | `string` | `"research"` or `"cve-fix"` |
| `provider` | `string` | Backend provider (`"mock"`, `"openai"`, `"openai-compat"`, `"anthropic"`, `"gemini"`) |
| `model` | `string` | Model identifier |
| `prompt` | `string` | Task prompt or security problem statement |
| `status` | `string` | `"submitted"`, `"max_steps"`, or `"error"` |
| `steps` | `array` | Ordered list of `StepRecord` objects |
| `final_output` | `any` | Parsed JSON answer (`research`) or unified git diff patch (`cve-fix`) |
| `score` | `object` | `{ "passed": bool \| null, "score": float, "details": object }` |
| `timing` | `object` | `{ "started_at": ISO-8601 UTC, "finished_at": ISO-8601 UTC, "duration_sec": float }` |
| `task_metadata` | `object` | Environment-specific metadata (e.g., `task_family`, `repo`, `language`, `cve_id`) |
| `usage` | `object` | Aggregated provider token usage when returned by the API |
| `error` | `string \| null` | Error message if `status == "error"` |

## `StepRecord` Object

```json
{
  "step_index": 1,
  "thought": "",
  "assistant_text": "Calling get_cve for cve_kev_dossier.",
  "duration_ms": 14,
  "tool_calls": [
    {
      "name": "get_cve",
      "arguments": {"cve_id": "CVE-2026-0001"},
      "result": {"cve_id": "CVE-2026-0001", "cvss_base_score": 9.8},
      "duration_ms": 3,
      "error": null
    }
  ]
}
```
