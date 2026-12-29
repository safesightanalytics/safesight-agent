"""Model backend factory for safesight-agent."""
from __future__ import annotations

from typing import Optional

from .anthropic import AnthropicBackend
from .base import AssistantTurn, LLMBackend, ToolCallRequest
from .gemini import GeminiBackend
from .mock import MockBackend
from .openai_compat import OpenAICompatBackend


def get_backend(
    provider: str,
    model: Optional[str] = None,
    base_url: Optional[str] = None,
    api_key: Optional[str] = None,
    api_key_env: Optional[str] = None,
    timeout: int = 120,
    mock_mode: str = "scripted",
) -> LLMBackend:
    p = provider.lower().strip()
    if p == "mock":
        return MockBackend(model=model or f"mock-{mock_mode}", mode=mock_mode)
    if p == "openai":
        return OpenAICompatBackend(
            model=model or "gpt-4o-mini",
            base_url=base_url or "https://api.openai.com/v1",
            api_key=api_key,
            api_key_env=api_key_env or "OPENAI_API_KEY",
            provider_name="openai",
            timeout=timeout,
        )
    if p == "groq":
        return OpenAICompatBackend(
            model=model or "openai/gpt-oss-120b",
            base_url=base_url or "https://api.groq.com/openai/v1",
            api_key=api_key,
            api_key_env=api_key_env or "GROQ_API_KEY",
            provider_name="groq",
            timeout=timeout,
        )
    if p == "openai-compat":
        if not base_url:
            raise ValueError("--base-url is required for provider 'openai-compat'.")
        return OpenAICompatBackend(
            model=model or "local-model",
            base_url=base_url,
            api_key=api_key,
            api_key_env=api_key_env or "OPENAI_API_KEY",
            provider_name="openai-compat",
            timeout=timeout,
        )
    if p == "anthropic":
        return AnthropicBackend(
            model=model or "claude-sonnet-4-20250514",
            api_key=api_key,
            api_key_env=api_key_env or "ANTHROPIC_API_KEY",
            base_url=base_url or "https://api.anthropic.com",
            timeout=timeout,
        )
    if p == "gemini":
        return GeminiBackend(
            model=model or "gemini-3.5-flash-lite",
            api_key=api_key,
            api_key_env=api_key_env or "GEMINI_API_KEY",
            base_url=base_url or "https://generativelanguage.googleapis.com/v1beta",
            timeout=timeout,
        )
    raise ValueError(
        f"Unknown provider: {provider!r}. Choose from: mock, openai, groq, openai-compat, anthropic, gemini."
    )


__all__ = [
    "LLMBackend",
    "AssistantTurn",
    "ToolCallRequest",
    "OpenAICompatBackend",
    "AnthropicBackend",
    "GeminiBackend",
    "MockBackend",
    "get_backend",
]
