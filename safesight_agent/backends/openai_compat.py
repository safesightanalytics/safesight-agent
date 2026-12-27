"""OpenAI and OpenAI-compatible (vLLM, Ollama, LiteLLM) chat-completions backend."""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

import requests

from .base import AssistantTurn, LLMBackend, ToolCallRequest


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
    ) -> None:
        super().__init__(model=model, timeout=timeout)
        self.provider_name = provider_name
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key if api_key is not None else os.environ.get(api_key_env, "")
        self.temperature = temperature
        if provider_name == "openai" and not self.api_key:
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
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": state["messages"],
            "tools": state["tools"],
            "tool_choice": "auto",
            "temperature": self.temperature,
        }
        resp = requests.post(
            f"{self.base_url}/chat/completions",
            headers=headers,
            json=payload,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        msg = data["choices"][0]["message"]
        state["messages"].append(msg)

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
