"""Unified backend interface for tool-calling LLM providers and mock/scripted agents."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ToolCallRequest:
    id: str
    name: str
    arguments: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AssistantTurn:
    text: str = ""
    tool_calls: List[ToolCallRequest] = field(default_factory=list)
    usage: Dict[str, Any] = field(default_factory=dict)


class LLMBackend(ABC):
    """Abstract tool-using agent backend."""

    provider_name: str = "base"

    def __init__(self, model: str, timeout: int = 120) -> None:
        self.model = model
        self.timeout = timeout

    @abstractmethod
    def start_conversation(
        self,
        system_prompt: str,
        user_prompt: str,
        tool_schemas: Dict[str, List[Dict[str, Any]]],
        task: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Initialize provider-specific conversation state."""

    @abstractmethod
    def next_turn(self, state: Dict[str, Any]) -> AssistantTurn:
        """Request the next assistant message / tool calls."""

    @abstractmethod
    def append_tool_results(
        self,
        state: Dict[str, Any],
        results: List[Dict[str, Any]],
    ) -> None:
        """Append tool execution observations back into conversation state.

        Each item in results has keys: id, name, output (JSON-serializable).
        """
