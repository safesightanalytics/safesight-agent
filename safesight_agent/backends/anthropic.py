"""Anthropic Messages API tool-use backend."""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

import requests

from .base import AssistantTurn, LLMBackend, ToolCallRequest


class AnthropicBackend(LLMBackend):
    provider_name = "anthropic"

    def __init__(
        self,
        model: str,
        api_key: Optional[str] = None,
        api_key_env: str = "ANTHROPIC_API_KEY",
        base_url: str = "https://api.anthropic.com",
        timeout: int = 120,
        max_tokens: int = 2048,
        temperature: float = 0.0,
    ) -> None:
        super().__init__(model=model, timeout=timeout)
        self.api_key = api_key if api_key is not None else os.environ.get(api_key_env, "")
        self.base_url = base_url.rstrip("/")
        self.max_tokens = max_tokens
        self.temperature = temperature
        if not self.api_key:
            raise ValueError(f"Missing API key: set {api_key_env} in your environment.")

    def start_conversation(
        self,
        system_prompt: str,
        user_prompt: str,
        tool_schemas: Dict[str, List[Dict[str, Any]]],
        task: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        return {
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
            "tools": tool_schemas["anthropic"],
        }

    def next_turn(self, state: Dict[str, Any]) -> AssistantTurn:
        headers = {
            "Content-Type": "application/json",
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
        }
        payload = {
            "model": self.model,
            "system": state["system"],
            "messages": state["messages"],
            "tools": state["tools"],
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
        }
        resp = requests.post(
            f"{self.base_url}/v1/messages",
            headers=headers,
            json=payload,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        blocks = data.get("content") or []
        state["messages"].append({"role": "assistant", "content": blocks})

        text_parts = [str(b.get("text") or "") for b in blocks if b.get("type") == "text"]
        tcs = [
            ToolCallRequest(
                id=str(b.get("id") or f"tu_{i}"),
                name=str(b["name"]),
                arguments=dict(b.get("input") or {}),
            )
            for i, b in enumerate(blocks)
            if b.get("type") == "tool_use"
        ]
        return AssistantTurn(
            text="\n".join(text_parts),
            tool_calls=tcs,
            usage=dict(data.get("usage") or {}),
        )

    def append_tool_results(self, state: Dict[str, Any], results: List[Dict[str, Any]]) -> None:
        blocks = [
            {
                "type": "tool_result",
                "tool_use_id": item["id"],
                "content": json.dumps(item["output"], ensure_ascii=False),
            }
            for item in results
        ]
        state["messages"].append({"role": "user", "content": blocks})
