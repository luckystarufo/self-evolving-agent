"""Abstract base class and data models for the tool system."""

from __future__ import annotations

import abc
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class ToolCategory(str, Enum):
    FILESYSTEM = "filesystem"
    TERMINAL = "terminal"
    CODE = "code"
    WEB = "web"
    CUSTOM = "custom"


class ToolParam(BaseModel):
    """Describes a single parameter for a tool."""

    name: str
    type: str = "string"
    description: str
    required: bool = True


class ToolSpec(BaseModel):
    """Machine-readable specification of a tool's interface."""

    name: str
    description: str
    category: ToolCategory
    parameters: list[ToolParam] = Field(default_factory=list)


class ToolResult(BaseModel):
    """Standardized result from running a tool."""

    success: bool
    output: str = ""
    error: str = ""
    data: dict[str, Any] = Field(default_factory=dict)


class Tool(abc.ABC):
    """Abstract base class that every tool must implement."""

    @abc.abstractmethod
    def spec(self) -> ToolSpec:
        """Return the tool specification."""

    @abc.abstractmethod
    def execute(self, **kwargs: Any) -> ToolResult:
        """Execute the tool with the given arguments."""

    @property
    def name(self) -> str:
        return self.spec().name

    def to_claude_tool(self) -> dict[str, Any]:
        """Convert to the dict format expected by Anthropic's tool-use API."""
        s = self.spec()
        properties: dict[str, Any] = {}
        required: list[str] = []
        for p in s.parameters:
            properties[p.name] = {"type": p.type, "description": p.description}
            if p.required:
                required.append(p.name)
        return {
            "name": s.name,
            "description": s.description,
            "input_schema": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        }
