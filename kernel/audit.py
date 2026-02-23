"""Append-only audit log for all agent actions."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)


class AuditLog:
    """Append-only log of every significant agent action."""

    def __init__(self, log_path: Path) -> None:
        self.log_path = log_path
        log_path.parent.mkdir(parents=True, exist_ok=True)
        # Create the file if it doesn't exist
        if not log_path.exists():
            log_path.touch()

    def log(self, event: str, details: dict | None = None) -> None:
        """Append a timestamped event to the audit log."""
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event": event,
            "details": details or {},
        }
        with open(self.log_path, "a") as f:
            f.write(json.dumps(entry) + "\n")

    def log_cycle_start(self, generation: int) -> None:
        self.log("cycle_start", {"generation": generation})

    def log_cycle_end(self, generation: int, outcome: str) -> None:
        self.log("cycle_end", {"generation": generation, "outcome": outcome})

    def log_plan(self, generation: int, goal: str, changes: list[str]) -> None:
        self.log("plan", {"generation": generation, "goal": goal, "changes": changes})

    def log_implementation(self, generation: int, files_changed: list[str]) -> None:
        self.log("implementation", {"generation": generation, "files": files_changed})

    def log_test_result(self, generation: int, passed: bool, output: str) -> None:
        self.log("test_result", {
            "generation": generation,
            "passed": passed,
            "output": output[:2000],  # cap size
        })

    def log_policy_violation(self, generation: int, violations: list[str]) -> None:
        self.log("policy_violation", {"generation": generation, "violations": violations})

    def log_rollback(self, generation: int, reason: str) -> None:
        self.log("rollback", {"generation": generation, "reason": reason})

    def log_integrity_failure(self, tampered_files: list[str]) -> None:
        self.log("integrity_failure", {"tampered_files": tampered_files})

    def get_recent(self, n: int = 50) -> list[dict]:
        """Read the last n entries from the log."""
        if not self.log_path.exists():
            return []
        lines = self.log_path.read_text().strip().splitlines()
        entries = []
        for line in lines[-n:]:
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return entries
