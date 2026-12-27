"""Google Gemini generateContent function-calling backend."""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

import requests

from .base import AssistantTurn, LLMBackend, ToolCallRequest


class GeminiBackend(LLMBackend):
    provider_name = "gemini"

    def __init__(
        self,
        model: str = "gemini-3.5-flash-lite",
        api_key: Optional[str] = None,
        api_key_env: str = "GEMINI_API_KEY",
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
        timeout: int = 120,
        temperature: float = 0.0,
    ) -> None:
        super().__init__(model=model, timeout=timeout)
        self.api_key = api_key if api_key is not None else os.environ.get(api_key_env, "")
        self.base_url = base_url.rstrip("/")
        self.temperature = temperature
        if not self.api_key:
            raise ValueError(f"Missing API key: set {api_key_env} in your environment.")

    @staticmethod
    def _sanitize_schema(node: Any) -> Any:
        if isinstance(node, dict):
            out = {}
            for k, v in node.items():
                if k == "additionalProperties":
                    continue
                if k == "type" and isinstance(v, str):
                    out[k] = v.upper()
                else:
                    out[k] = GeminiBackend._sanitize_schema(v)
            return out
        if isinstance(node, list):
            return [GeminiBackend._sanitize_schema(x) for x in node]
        return node

    def start_conversation(
        self,
        system_prompt: str,
        user_prompt: str,
        tool_schemas: Dict[str, List[Dict[str, Any]]],
        task: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        decls = [
            {
                "name": d["name"],
                "description": d.get("description", ""),
                "parameters": self._sanitize_schema(d.get("parameters", {})),
            }
            for d in tool_schemas["gemini"]
        ]
        return {
            "system": system_prompt,
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "tools": [{"functionDeclarations": decls}],
        }

    def next_turn(self, state: Dict[str, Any]) -> AssistantTurn:
        url = f"{self.base_url}/models/{self.model}:generateContent"
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self.api_key,
        }
        payload = {
            "systemInstruction": {"parts": [{"text": state["system"]}]},
            "contents": state["contents"],
            "tools": state["tools"],
            "generationConfig": {"temperature": self.temperature},
        }
        resp = requests.post(url, headers=headers, json=payload, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        cand = data["candidates"][0]["content"]
        state["contents"].append(cand)

        parts = cand.get("parts") or []
        text_parts = [str(p.get("text") or "") for p in parts if "text" in p]
        tcs = [
            ToolCallRequest(
                id=f"gemini_fc_{i}",
                name=str(p["functionCall"]["name"]),
                arguments=dict(p["functionCall"].get("args") or {}),
            )
            for i, p in enumerate(parts)
            if "functionCall" in p
        ]
        return AssistantTurn(
            text="\n".join(text_parts),
            tool_calls=tcs,
            usage=dict(data.get("usageMetadata") or {}),
        )

    def append_tool_results(self, state: Dict[str, Any], results: List[Dict[str, Any]]) -> None:
        response_parts = [
            {
                "functionResponse": {
                    "name": item["name"],
                    "response": {"result": item["output"]},
                }
            }
            for item in results
        ]
        state["contents"].append({"role": "user", "parts": response_parts})
