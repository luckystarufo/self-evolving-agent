"""Evolution cycle orchestration: the main loop that drives self-improvement."""

from __future__ import annotations

import logging
import time
from typing import Any

from config.settings import Settings
from core.agent import Agent
from core.evaluator import Outcome

logger = logging.getLogger(__name__)


class EvolutionCycle:
    """Orchestrates the full evolution loop:
    observe → reflect → plan → implement → test → evaluate → commit/rollback
    """

    def __init__(self, agent: Agent) -> None:
        self.agent = agent
        self.settings = agent.settings

    def run_single_cycle(self) -> dict[str, Any]:
        """Execute one complete evolution cycle. Returns cycle result."""
        generation = self.agent.generation + 1
        self.agent.generation = generation
        self.agent.brain.generation = generation
        guardian = self.agent.guardian

        logger.info("═══ Evolution Cycle %d ═══", generation)
        result: dict[str, Any] = {"generation": generation, "outcome": "failure"}

        # ── 1. OBSERVE ───────────────────────────────────────────────
        logger.info("Phase 1: OBSERVE")
        observation = self.agent.observe()

        # ── 2. REFLECT ───────────────────────────────────────────────
        logger.info("Phase 2: REFLECT")
        reflection = self.agent.reflect(observation)
        logger.info("Reflection: %s", reflection[:200])

        # ── 3. PLAN ─────────────────────────────────────────────────
        logger.info("Phase 3: PLAN")
        plan = self.agent.plan(observation, reflection)
        if plan is None:
            logger.error("Failed to generate a valid plan")
            result["reason"] = "planning_failed"
            return result

        logger.info("Plan: %s (%d changes, %d tests)",
                     plan.goal, len(plan.changes), len(plan.tests))
        guardian.audit.log_plan(generation, plan.goal, [c.path for c in plan.changes])

        # ── 4. BEGIN EVOLUTION (git branch) ──────────────────────────
        snapshot = guardian.begin_evolution(generation)
        if snapshot is None:
            logger.error("Safety checks blocked evolution")
            result["reason"] = "safety_check_failed"
            return result

        try:
            # ── 5. VALIDATE changes against policy ───────────────────
            logger.info("Phase 4: IMPLEMENT + VALIDATE")
            changes = self.agent.implement(plan)

            is_valid, violations = guardian.validate_changes(changes)
            if not is_valid:
                descriptions = [f"{v.file}:{v.line} - {v.description}" for v in violations]
                logger.error("Policy violations: %s", descriptions)
                guardian.audit.log_policy_violation(generation, descriptions)
                guardian.abort_evolution(generation, "policy_violation")
                result["reason"] = "policy_violation"
                return result

            # ── 6. WRITE changes to disk ─────────────────────────────
            guardian.apply_changes(changes)
            guardian.audit.log_implementation(generation, list(changes.keys()))

            # ── 7. TEST ──────────────────────────────────────────────
            logger.info("Phase 5: TEST")
            test_paths = [t.path for t in plan.tests] if plan.tests else None
            tests_passed, test_output = self.agent.test(test_paths)
            guardian.audit.log_test_result(generation, tests_passed, test_output)
            logger.info("Tests %s", "PASSED" if tests_passed else "FAILED")

            # ── 8. EVALUATE ──────────────────────────────────────────
            logger.info("Phase 6: EVALUATE")
            evaluation = self.agent.evaluate(plan, tests_passed, test_output, is_valid)

            # ── 9. COMMIT or ROLLBACK ────────────────────────────────
            if evaluation.outcome == Outcome.SUCCESS and tests_passed:
                logger.info("Phase 7: COMMIT")
                success = guardian.complete_evolution(generation, plan.goal)
                if success:
                    self.agent.record_evolution(plan, evaluation)
                    result["outcome"] = "success"
                    result["goal"] = plan.goal
                    logger.info("✓ Generation %d committed: %s", generation, plan.goal)
                else:
                    guardian.abort_evolution(generation, "merge_failed")
                    result["reason"] = "merge_failed"
            else:
                logger.info("Phase 7: ROLLBACK")
                reason = f"outcome={evaluation.outcome.value}, tests={'pass' if tests_passed else 'fail'}"
                guardian.abort_evolution(generation, reason)
                self.agent.record_evolution(plan, evaluation)
                result["reason"] = reason
                # Don't increment generation on failure
                self.agent.generation = generation - 1
                self.agent.brain.generation = generation - 1

        except Exception as e:
            logger.exception("Evolution cycle crashed")
            guardian.abort_evolution(generation, f"exception: {e}")
            self.agent.generation = generation - 1
            self.agent.brain.generation = generation - 1
            result["reason"] = f"exception: {e}"

        return result


def run_evolution_loop(settings: Settings) -> None:
    """Run the endless evolution loop."""
    agent = Agent(settings)
    agent.guardian.initialize()
    cycle = EvolutionCycle(agent)

    max_cycles = settings.max_evolution_cycles  # 0 = infinite
    cycles_run = 0

    logger.info("Starting evolution loop (max_cycles=%s)", max_cycles or "infinite")

    while True:
        try:
            result = cycle.run_single_cycle()
            cycles_run += 1

            logger.info(
                "Cycle result: gen=%d outcome=%s",
                result["generation"],
                result["outcome"],
            )

            if max_cycles > 0 and cycles_run >= max_cycles:
                logger.info("Reached max cycles (%d), stopping", max_cycles)
                break

            # Cooldown between cycles
            logger.info("Cooling down for %ds...", settings.cycle_cooldown)
            time.sleep(settings.cycle_cooldown)

        except KeyboardInterrupt:
            logger.info("Evolution loop interrupted by user")
            break
        except Exception as e:
            logger.exception("Unhandled error in evolution loop: %s", e)
            time.sleep(settings.cycle_cooldown)
