"""The Agent class: the self-evolving intelligence."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from config.settings import Settings
from core.brain import Brain
from core.evaluator import Evaluation, Outcome, evaluate_from_response
from core.planner import EvolutionPlan, build_plan_prompt, parse_plan
from kernel.guardian import Guardian
from memory.store import MemoryStore
from memory.types import Episode, Memory, MemoryType
from tools.registry import ToolRegistry

logger = logging.getLogger(__name__)


class Agent:
    """The self-evolving agent that observes, plans, and improves itself."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.generation = 0

        # Tool system
        self.tool_registry = ToolRegistry()
        self.tool_registry.discover_all()

        # Memory
        self.memory = MemoryStore(settings.memory_db_path)
        self.generation = self.memory.get_latest_generation()

        # Brain (Claude)
        self.brain = Brain(settings, self.tool_registry)
        self.brain.generation = self.generation

        # Guardian (safety kernel)
        self.guardian = Guardian(settings)

    # ── 1. OBSERVE ───────────────────────────────────────────────────

    def observe(self) -> str:
        """Read the agent's own codebase and state, return a summary."""
        root = self.settings.project_root
        summary_parts: list[str] = []

        # List all Python files
        py_files = sorted(root.rglob("*.py"))
        file_list = []
        for f in py_files:
            rel = f.relative_to(root)
            # Skip __pycache__ and .venv
            if "__pycache__" in str(rel) or ".venv" in str(rel):
                continue
            try:
                size = f.stat().st_size
                file_list.append(f"  {rel} ({size} bytes)")
            except OSError:
                pass

        summary_parts.append("## Project Files\n" + "\n".join(file_list))

        # Current tools
        tools = self.tool_registry.list_names()
        summary_parts.append(f"## Available Tools\n  {', '.join(tools)}")

        # Recent episodes
        episodes = self.memory.get_episodes(limit=5)
        if episodes:
            ep_lines = [
                f"  Gen {ep.generation}: {ep.goal} → {ep.outcome}"
                for ep in episodes
            ]
            summary_parts.append("## Recent History\n" + "\n".join(ep_lines))
        else:
            summary_parts.append("## Recent History\n  No previous evolutions.")

        # Generation
        summary_parts.append(f"## Current Generation: {self.generation}")

        return "\n\n".join(summary_parts)

    # ── 2. REFLECT ───────────────────────────────────────────────────

    def reflect(self, observation: str) -> str:
        """Ask Claude to identify capability gaps and improvement opportunities."""
        prompt = f"""Given the current state of your codebase, identify the single most \
valuable improvement you could make.

{observation}

Respond with a brief analysis (2-3 paragraphs) covering:
1. What capabilities exist now
2. What's missing or could be improved
3. The single highest-value next step

Focus on small, testable, incremental improvements."""

        result = self.brain.think(prompt)
        return result["text"]

    # ── 3. PLAN ──────────────────────────────────────────────────────

    def plan(self, observation: str, reflection: str) -> EvolutionPlan | None:
        """Ask Claude to create a structured evolution plan."""
        # Build recent history from episodes
        episodes = self.memory.get_episodes(limit=5)
        history = "\n".join(
            f"Gen {ep.generation}: {ep.goal} → {ep.outcome}" for ep in episodes
        ) or "No previous evolutions."

        prompt = build_plan_prompt(
            codebase_summary=observation,
            history=history,
            tools=", ".join(self.tool_registry.list_names()),
        )
        prompt += f"\n\n## Reflection\n{reflection}"

        data = self.brain.think_json(prompt)
        return parse_plan(data)

    # ── 4. IMPLEMENT ─────────────────────────────────────────────────

    def implement(self, plan: EvolutionPlan) -> dict[str, str]:
        """Convert a plan into actual file changes.

        Returns a dict of {relative_path: file_content}.
        """
        changes: dict[str, str] = {}

        for change in plan.changes:
            changes[change.path] = change.content

        for test in plan.tests:
            changes[test.path] = test.content

        return changes

    # ── 5. TEST ──────────────────────────────────────────────────────

    def test(self, test_paths: list[str] | None = None) -> tuple[bool, str]:
        """Run tests via the Guardian's sandbox."""
        result = self.guardian.run_tests(test_paths)
        output = result.stdout + "\n" + result.stderr
        return result.success, output.strip()

    # ── 6. EVALUATE ──────────────────────────────────────────────────

    def evaluate(
        self,
        plan: EvolutionPlan,
        tests_passed: bool,
        test_output: str,
        policy_clean: bool,
    ) -> Evaluation:
        """Ask Claude to evaluate the outcome of an evolution attempt."""
        prompt = f"""Evaluate the outcome of this evolution attempt.

## Goal
{plan.goal}

## Changes Made
{[c.path + ': ' + c.description for c in plan.changes]}

## Tests Passed: {tests_passed}
## Test Output (last 1000 chars):
{test_output[-1000:]}

## Policy Clean (no forbidden patterns): {policy_clean}

Respond with JSON:
{{
    "outcome": "success|partial|failure",
    "reasoning": "Explain why this outcome",
    "tests_passed": {str(tests_passed).lower()},
    "policy_clean": {str(policy_clean).lower()},
    "improvements": ["list of what improved"],
    "issues": ["list of any issues"],
    "confidence": 0.0-1.0
}}"""

        data = self.brain.think_json(prompt)
        return evaluate_from_response(data)

    # ── Record outcome ───────────────────────────────────────────────

    def record_evolution(
        self, plan: EvolutionPlan, evaluation: Evaluation
    ) -> None:
        """Record the evolution attempt in memory."""
        episode = Episode(
            generation=self.generation,
            goal=plan.goal,
            outcome=evaluation.outcome.value,
            changes=[c.path for c in plan.changes],
            reflection=evaluation.reasoning,
        )
        self.memory.record_episode(episode)

        # Store as semantic memory if successful
        if evaluation.outcome == Outcome.SUCCESS:
            self.memory.store(
                Memory(
                    type=MemoryType.PROCEDURAL,
                    content=f"Evolution gen {self.generation}: {plan.goal} succeeded. "
                    f"Changes: {[c.path for c in plan.changes]}",
                    importance=0.8,
                    tags=["evolution", "success"],
                )
            )
        elif evaluation.outcome == Outcome.FAILURE:
            self.memory.store(
                Memory(
                    type=MemoryType.EPISODIC,
                    content=f"Evolution gen {self.generation}: {plan.goal} failed. "
                    f"Issues: {evaluation.issues}",
                    importance=0.6,
                    tags=["evolution", "failure"],
                )
            )
