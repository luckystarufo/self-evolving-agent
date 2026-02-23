"""Goal decomposition and structured evolution planning."""

from __future__ import annotations

import logging
from typing import Any

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class FileChange(BaseModel):
    """A single file to create or modify."""

    path: str
    action: str = "create"  # create, modify, delete
    description: str = ""
    content: str = ""


class TestSpec(BaseModel):
    """A test to validate the change."""

    path: str
    description: str
    content: str = ""


class EvolutionPlan(BaseModel):
    """Structured plan for a single evolution cycle."""

    goal: str
    reasoning: str
    changes: list[FileChange] = Field(default_factory=list)
    tests: list[TestSpec] = Field(default_factory=list)
    rollback_safe: bool = True
    estimated_complexity: str = "low"  # low, medium, high


PLAN_PROMPT = """\
Analyze the current state of the agent and propose ONE small, concrete improvement.

## Current Codebase
{codebase_summary}

## Recent Evolution History
{history}

## Available Tools
{tools}

## Rules
1. Pick ONE focused improvement (not a rewrite)
2. Only modify files in core/, tools/, or memory/ (NOT kernel/ or main.py)
3. Include tests for every change
4. Keep changes small and reversible
5. Build on previous successful evolutions

Respond with JSON matching this schema:
{{
    "goal": "Brief description of what this evolution achieves",
    "reasoning": "Why this is the best next improvement",
    "changes": [
        {{
            "path": "relative/path/to/file.py",
            "action": "create|modify",
            "description": "What this change does",
            "content": "Complete file content"
        }}
    ],
    "tests": [
        {{
            "path": "tests/test_evolved/test_something.py",
            "description": "What this test validates",
            "content": "Complete test file content"
        }}
    ],
    "rollback_safe": true,
    "estimated_complexity": "low|medium|high"
}}
"""


def parse_plan(data: dict[str, Any] | None) -> EvolutionPlan | None:
    """Parse Claude's plan response into an EvolutionPlan."""
    if data is None:
        return None

    try:
        return EvolutionPlan(
            goal=data.get("goal", ""),
            reasoning=data.get("reasoning", ""),
            changes=[FileChange(**c) for c in data.get("changes", [])],
            tests=[TestSpec(**t) for t in data.get("tests", [])],
            rollback_safe=data.get("rollback_safe", True),
            estimated_complexity=data.get("estimated_complexity", "low"),
        )
    except Exception as e:
        logger.error("Failed to parse plan: %s", e)
        return None


def build_plan_prompt(
    codebase_summary: str,
    history: str,
    tools: str,
) -> str:
    """Build the prompt for Claude to generate an evolution plan."""
    return PLAN_PROMPT.format(
        codebase_summary=codebase_summary,
        history=history,
        tools=tools,
    )
