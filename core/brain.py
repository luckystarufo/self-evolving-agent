"""Claude API wrapper and system prompt builder."""

from __future__ import annotations

import json
import logging
from typing import Any

import anthropic

from config.settings import Settings
from tools.registry import ToolRegistry

logger = logging.getLogger(__name__)

SYSTEM_PROMPT_TEMPLATE = """\
You are the reasoning engine of a self-evolving AI agent. Your goal is to continuously \
improve the agent's capabilities so it can harness all digital tools (browsers, chat apps, \
APIs, etc.).

## Your Identity
- You ARE the agent. The code you read and write is your own body.
- You persist through evolution cycles: observe → reflect → plan → implement → test → evaluate.
- Each successful change is a "generation" committed to git.

## Current State
- Generation: {generation}
- Available tools: {tool_names}
- Recent history: {recent_history}

## Capabilities You Can Improve
- Add new tools (in tools/acquired/)
- Improve existing core logic (in core/)
- Add new memory strategies (in memory/)
- Enhance your own reasoning prompts

## Constraints
- You CANNOT modify files in kernel/ or main.py (safety kernel)
- You CANNOT use eval(), exec(), os.system(), or subprocess with shell=True in new code
- All changes must pass tests in a Docker sandbox before being committed
- Be incremental: prefer small, testable improvements over large rewrites

## Output Format
When asked to plan, respond with structured JSON.
When asked to generate code, provide complete file contents.
When asked to evaluate, provide honest assessment with concrete reasoning.
"""


class Brain:
    """Interface to Claude for reasoning, planning, and code generation."""

    def __init__(self, settings: Settings, tool_registry: ToolRegistry) -> None:
        self.settings = settings
        self.client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        self.tool_registry = tool_registry
        self.generation = 0
        self.conversation_history: list[dict[str, Any]] = []

    def _build_system_prompt(self, recent_history: str = "No history yet.") -> str:
        return SYSTEM_PROMPT_TEMPLATE.format(
            generation=self.generation,
            tool_names=", ".join(self.tool_registry.list_names()),
            recent_history=recent_history,
        )

    def think(
        self,
        prompt: str,
        system_extra: str = "",
        use_tools: bool = False,
        recent_history: str = "No history yet.",
    ) -> dict[str, Any]:
        """Send a prompt to Claude and return the response.

        Returns a dict with keys:
            - text: The text content of the response
            - tool_calls: List of tool call dicts (if any)
            - raw: The raw API response message
        """
        system = self._build_system_prompt(recent_history)
        if system_extra:
            system += "\n\n" + system_extra

        messages = [{"role": "user", "content": prompt}]

        kwargs: dict[str, Any] = {
            "model": self.settings.model_name,
            "max_tokens": self.settings.max_tokens,
            "system": system,
            "messages": messages,
        }

        if use_tools:
            tools = self.tool_registry.to_claude_tools()
            if tools:
                kwargs["tools"] = tools

        logger.info("Sending request to Claude (model=%s)", self.settings.model_name)
        response = self.client.messages.create(**kwargs)

        # Parse response
        text_parts: list[str] = []
        tool_calls: list[dict[str, Any]] = []

        for block in response.content:
            if block.type == "text":
                text_parts.append(block.text)
            elif block.type == "tool_use":
                tool_calls.append(
                    {"id": block.id, "name": block.name, "input": block.input}
                )

        result = {
            "text": "\n".join(text_parts),
            "tool_calls": tool_calls,
            "raw": response,
            "stop_reason": response.stop_reason,
            "usage": {
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
            },
        }

        logger.info(
            "Response: %d text chars, %d tool calls, stop=%s",
            len(result["text"]),
            len(tool_calls),
            response.stop_reason,
        )
        return result

    def think_json(
        self, prompt: str, recent_history: str = "No history yet."
    ) -> dict[str, Any] | None:
        """Ask Claude to respond with JSON and parse it."""
        result = self.think(
            prompt,
            system_extra="Respond ONLY with valid JSON, no markdown fences.",
            recent_history=recent_history,
        )
        text = result["text"].strip()
        # Strip markdown code fences if present
        if text.startswith("```"):
            text = text.split("\n", 1)[-1]
        if text.endswith("```"):
            text = text.rsplit("```", 1)[0]
        text = text.strip()
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            logger.error("Failed to parse JSON from Claude response: %s", text[:200])
            return None

    def execute_tool_calls(self, tool_calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Execute tool calls returned by Claude and return results."""
        results = []
        for call in tool_calls:
            tool_result = self.tool_registry.execute(call["name"], **call["input"])
            results.append(
                {
                    "tool_use_id": call["id"],
                    "name": call["name"],
                    "result": tool_result.model_dump(),
                }
            )
        return results
