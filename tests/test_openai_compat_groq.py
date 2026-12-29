"""Unit tests for OpenAI-compatible and Groq provider wiring."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from safesight_agent.backends import OpenAICompatBackend, get_backend


def test_groq_provider_requires_api_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        get_backend("groq", model="openai/gpt-oss-120b")


def test_groq_provider_defaults(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key-not-real")
    b = get_backend("groq", model="qwen/qwen3.8-27b")
    assert isinstance(b, OpenAICompatBackend)
    assert b.provider_name == "groq"
    assert b.base_url == "https://api.groq.com/openai/v1"
    assert b.model == "qwen/qwen3.8-27b"


def test_openai_compat_requires_base_url():
    with pytest.raises(ValueError, match="--base-url"):
        get_backend("openai-compat", model="local-model")


def test_openai_compat_strips_provider_specific_fields_from_history():
    b = OpenAICompatBackend(
        model="openai/gpt-oss-120b",
        base_url="https://api.groq.com/openai/v1",
        api_key="test-key-not-real",
        provider_name="groq",
    )
    state = b.start_conversation(
        system_prompt="sys",
        user_prompt="usr",
        tool_schemas={"openai": [{"type": "function", "function": {"name": "list_files", "parameters": {}}}]},
    )

    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.raise_for_status.return_value = None
    fake_resp.json.return_value = {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": None,
                    "reasoning": "internal chain of thought that should not be re-sent",
                    "tool_calls": [
                        {
                            "id": "call_1",
                            "type": "function",
                            "function": {"name": "list_files", "arguments": '{"path": "."}'},
                        }
                    ],
                }
            }
        ],
        "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
    }

    with patch("safesight_agent.backends.openai_compat.requests.post", return_value=fake_resp) as mock_post:
        turn = b.next_turn(state)

    assert len(turn.tool_calls) == 1
    assert turn.tool_calls[0].name == "list_files"
    assert turn.tool_calls[0].arguments == {"path": "."}
    assert turn.usage["total_tokens"] == 120
    # History message must not retain provider-specific 'reasoning' field
    appended = state["messages"][-1]
    assert appended["role"] == "assistant"
    assert "reasoning" not in appended
    assert "tool_calls" in appended
    # Auth header used Bearer token
    sent_headers = mock_post.call_args.kwargs["headers"]
    assert sent_headers["Authorization"] == "Bearer test-key-not-real"


def test_openai_compat_compacts_history_under_max_prompt_tokens():
    from safesight_agent.backends.openai_compat import _compact_messages, _estimate_tokens

    msgs = [
        {"role": "system", "content": "sys prompt"},
        {"role": "user", "content": "fix bug"},
    ]
    for i in range(6):
        msgs.append({
            "role": "assistant",
            "tool_calls": [{"id": f"c{i}", "type": "function", "function": {"name": "read_file", "arguments": "{}"}}],
        })
        msgs.append({"role": "tool", "tool_call_id": f"c{i}", "content": "x" * 3500})

    compacted = _compact_messages(msgs, max_prompt_tokens=2000, tools_chars=1500)
    assert compacted[0]["role"] == "system"
    assert compacted[1]["role"] == "user"
    assert _estimate_tokens(compacted, tools_chars=1500) <= 2000
    # Ensure no orphaned leading tool message right after user prompt
    assert compacted[2]["role"] == "assistant"
