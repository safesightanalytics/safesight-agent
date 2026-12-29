"""OpenAI and OpenAI-compatible (Groq, vLLM, Ollama, LiteLLM) chat-completions backend."""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

import requests

from .base import AssistantTurn, LLMBackend, ToolCallRequest


def _estimate_tokens(messages: List[Dict[str, Any]], tools_chars: int = 0) -> int:
    total_chars = tools_chars
    for m in messages:
        total_chars += len(json.dumps(m, ensure_ascii=False))
    # Conservative ~3 chars/token estimate for code + JSON
    return total_chars // 3


def _compact_messages(
    messages: List[Dict[str, Any]],
    max_prompt_tokens: int,
    tools_chars: int = 0,
    keep_tail: int = 4,
) -> List[Dict[str, Any]]:
    """Return a compacted copy of messages fitting within max_prompt_tokens.

    Preserves system + initial user prompt and the most recent turns.
    First truncates older tool outputs, then drops oldest complete assistant/tool groups.
    """
    if _estimate_tokens(messages, tools_chars) <= max_prompt_tokens:
        return messages

    out = [dict(m) for m in messages]
    head_end = min(2, len(out))
    tail_start = max(head_end, len(out) - keep_tail)

    # Pass 1: truncate older tool outputs
    for i in range(head_end, tail_start):
        if out[i].get("role") == "tool":
            c = str(out[i].get("content") or "")
            if len(c) > 320:
                out[i]["content"] = c[:260] + "... [compacted for token budget]"
        if _estimate_tokens(out, tools_chars) <= max_prompt_tokens:
            return out

    # Pass 2: drop oldest complete assistant + its tool responses between head and tail
    while _estimate_tokens(out, tools_chars) > max_prompt_tokens and tail_start > head_end:
        # Remove one group starting at head_end
        drop_end = head_end + 1
        while drop_end < tail_start and out[drop_end].get("role") == "tool":
            drop_end += 1
        del out[head_end:drop_end]
        tail_start = max(head_end, len(out) - keep_tail)

    # Pass 3: if even the tail is over budget, truncate large tool outputs in tail
    if _estimate_tokens(out, tools_chars) > max_prompt_tokens:
        for i in range(head_end, len(out)):
            if out[i].get("role") == "tool":
                c = str(out[i].get("content") or "")
                if len(c) > 1200:
                    out[i]["content"] = c[:1100] + "... [truncated for token budget]"
            if _estimate_tokens(out, tools_chars) <= max_prompt_tokens:
                break

    return out


class OpenAICompatBackend(LLMBackend):
    def __init__(
        self,
        model: str,
        base_url: str = "https://api.openai.com/v1",
        api_key: Optional[str] = None,
        api_key_env: str = "OPENAI_API_KEY",
        provider_name: str = "openai",
        timeout: int = 120,
        temperature: float = 0.0,
        max_prompt_tokens: Optional[int] = None,
        max_tokens: Optional[int] = None,
    ) -> None:
        super().__init__(model=model, timeout=timeout)
        self.provider_name = provider_name
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key if api_key is not None else os.environ.get(api_key_env, "")
        self.temperature = temperature
        self.max_prompt_tokens = max_prompt_tokens
        self.max_tokens = max_tokens
        if provider_name in ("openai", "groq") and not self.api_key:
            raise ValueError(f"Missing API key: set {api_key_env} in your environment.")

    def start_conversation(
        self,
        system_prompt: str,
        user_prompt: str,
        tool_schemas: Dict[str, List[Dict[str, Any]]],
        task: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        return {
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "tools": tool_schemas["openai"],
        }

    def next_turn(self, state: Dict[str, Any]) -> AssistantTurn:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        messages = state["messages"]
        if self.max_prompt_tokens is not None:
            tools_chars = len(json.dumps(state["tools"], ensure_ascii=False))
            messages = _compact_messages(messages, self.max_prompt_tokens, tools_chars=tools_chars)

        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "tools": state["tools"],
            "tool_choice": "auto",
            "temperature": self.temperature,
        }
        if self.max_tokens is not None:
            payload["max_tokens"] = self.max_tokens

        resp = requests.post(
            f"{self.base_url}/chat/completions",
            headers=headers,
            json=payload,
            timeout=self.timeout,
        )
        if resp.status_code >= 400:
            body_excerpt = (resp.text or "")[:500]
            raise requests.HTTPError(
                f"{resp.status_code} {resp.reason} for {self.base_url}/chat/completions: {body_excerpt}",
                response=resp,
            )
        data = resp.json()
        msg = data["choices"][0]["message"]

        # Keep only standard OpenAI assistant fields (strip provider-specific fields
        # like Groq's 'reasoning' or 'channel' so subsequent turns stay valid and compact).
        clean_msg: Dict[str, Any] = {"role": msg.get("role") or "assistant"}
        if msg.get("content") is not None:
            clean_msg["content"] = msg["content"]
        elif not msg.get("tool_calls"):
            clean_msg["content"] = ""
        if msg.get("tool_calls"):
            clean_msg["tool_calls"] = msg["tool_calls"]
        state["messages"].append(clean_msg)

        tcs: List[ToolCallRequest] = []
        for idx, tc in enumerate(msg.get("tool_calls") or []):
            raw_args = tc.get("function", {}).get("arguments") or "{}"
            if isinstance(raw_args, str):
                try:
                    parsed_args = json.loads(raw_args)
                except json.JSONDecodeError:
                    parsed_args = {}
            else:
                parsed_args = dict(raw_args)
            tcs.append(
                ToolCallRequest(
                    id=str(tc.get("id") or f"call_{idx}"),
                    name=str(tc["function"]["name"]),
                    arguments=parsed_args,
                )
            )
        return AssistantTurn(
            text=str(msg.get("content") or ""),
            tool_calls=tcs,
            usage=dict(data.get("usage") or {}),
        )

    def append_tool_results(self, state: Dict[str, Any], results: List[Dict[str, Any]]) -> None:
        for item in results:
            state["messages"].append(
                {
                    "role": "tool",
                    "tool_call_id": item["id"],
                    "content": json.dumps(item["output"], ensure_ascii=False),
                }
            )
