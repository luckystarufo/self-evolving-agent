"""Evaluation framework for evolution outcomes."""

from __future__ import annotations

import logging
from enum import Enum

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class Outcome(str, Enum):
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILURE = "failure"


class Evaluation(BaseModel):
    """Structured evaluation of an evolution attempt."""

    outcome: Outcome
    reasoning: str
    tests_passed: bool
    policy_clean: bool
    improvements: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


def evaluate_from_response(response_data: dict | None) -> Evaluation:
    """Parse Claude's evaluation response into an Evaluation."""
    if response_data is None:
        return Evaluation(
            outcome=Outcome.FAILURE,
            reasoning="Failed to get evaluation from Claude",
            tests_passed=False,
            policy_clean=False,
        )

    try:
        return Evaluation(
            outcome=Outcome(response_data.get("outcome", "failure")),
            reasoning=response_data.get("reasoning", ""),
            tests_passed=response_data.get("tests_passed", False),
            policy_clean=response_data.get("policy_clean", True),
            improvements=response_data.get("improvements", []),
            issues=response_data.get("issues", []),
            confidence=response_data.get("confidence", 0.5),
        )
    except (ValueError, KeyError) as e:
        logger.error("Failed to parse evaluation: %s", e)
        return Evaluation(
            outcome=Outcome.FAILURE,
            reasoning=f"Parse error: {e}",
            tests_passed=False,
            policy_clean=False,
        )
