"""Data models for the memory system."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class MemoryType(str, Enum):
    EPISODIC = "episodic"      # What happened (evolution attempts, outcomes)
    SEMANTIC = "semantic"      # What the agent knows (facts, capabilities)
    PROCEDURAL = "procedural"  # How to do things (strategies, patterns)


class Memory(BaseModel):
    """A single memory entry."""

    id: int | None = None
    type: MemoryType
    content: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    importance: float = Field(default=0.5, ge=0.0, le=1.0)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    accessed_at: datetime | None = None
    access_count: int = 0
    tags: list[str] = Field(default_factory=list)


class Episode(BaseModel):
    """Record of an evolution cycle."""

    generation: int
    goal: str
    outcome: str  # "success", "partial", "failure"
    changes: list[str] = Field(default_factory=list)
    reflection: str = ""
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
