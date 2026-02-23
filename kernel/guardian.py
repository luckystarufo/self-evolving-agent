"""Guardian: the supervisor process that orchestrates safe evolution."""

from __future__ import annotations

import logging
import time
from pathlib import Path

from config.settings import Settings
from kernel.audit import AuditLog
from kernel.integrity import IntegrityChecker
from kernel.policy import PolicyEngine, Violation
from kernel.rollback import RollbackManager
from kernel.sandbox import Sandbox, SandboxResult

logger = logging.getLogger(__name__)


class Guardian:
    """Supervisor that ensures safe agent evolution.

    Responsibilities:
    - Validates proposed code changes against policies
    - Verifies kernel integrity before/after each cycle
    - Runs tests in a Docker sandbox
    - Commits successful changes or rolls back failures
    - Maintains an append-only audit log
    """

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        root = settings.project_root

        self.policy = PolicyEngine(
            protected_paths=settings.protected_paths,
            project_root=root,
        )
        self.integrity = IntegrityChecker(
            project_root=root,
            protected_paths=settings.protected_paths,
        )
        self.rollback = RollbackManager(project_root=root)
        self.sandbox = Sandbox(
            project_root=root,
            image_name=settings.sandbox_image,
            timeout=settings.sandbox_timeout,
            memory_limit=settings.sandbox_memory_limit,
        )
        self.audit = AuditLog(log_path=settings.audit_log_path)

    # ── Initialization ───────────────────────────────────────────────

    def initialize(self) -> None:
        """Set up git repo, checksums, and sandbox image."""
        logger.info("Guardian initializing...")

        # Initialize git
        self.rollback.init_repo()

        # Save initial checksums of protected files
        self.integrity.save_checksums()

        # Build sandbox image if not present
        if not self.sandbox.image_exists():
            logger.info("Building sandbox Docker image...")
            if not self.sandbox.build_image():
                logger.warning("Sandbox build failed — tests will run locally")

        self.audit.log("guardian_initialized")
        logger.info("Guardian initialized")

    # ── Pre-cycle checks ─────────────────────────────────────────────

    def pre_cycle_check(self) -> bool:
        """Run safety checks before allowing an evolution cycle."""
        # Verify kernel integrity
        valid, tampered = self.integrity.verify()
        if not valid:
            logger.error("INTEGRITY VIOLATION: %s", tampered)
            self.audit.log_integrity_failure(tampered)
            return False

        return True

    # ── Validation ───────────────────────────────────────────────────

    def validate_changes(self, changes: dict[str, str]) -> tuple[bool, list[Violation]]:
        """Validate proposed code changes against all policies."""
        is_valid, violations = self.policy.validate_changes(changes)

        if not is_valid:
            descriptions = [f"{v.file}:{v.line} - {v.description}" for v in violations]
            logger.warning("Policy violations: %s", descriptions)

        return is_valid, violations

    # ── Testing ──────────────────────────────────────────────────────

    def run_tests(self, test_paths: list[str] | None = None) -> SandboxResult:
        """Run tests in sandbox (or locally if sandbox unavailable)."""
        if self.sandbox.image_exists():
            return self.sandbox.run_tests(test_paths)
        else:
            # Fallback: run tests locally
            logger.warning("Sandbox unavailable, running tests locally")
            return self._run_tests_locally(test_paths)

    def _run_tests_locally(self, test_paths: list[str] | None = None) -> SandboxResult:
        import subprocess

        cmd = ["python", "-m", "pytest", "-v", "--tb=short"]
        if test_paths:
            cmd.extend(test_paths)
        else:
            cmd.append("tests/")

        try:
            result = subprocess.run(
                cmd,
                cwd=self.settings.project_root,
                capture_output=True,
                text=True,
                timeout=60,
            )
            return SandboxResult(
                success=result.returncode == 0,
                exit_code=result.returncode,
                stdout=result.stdout,
                stderr=result.stderr,
            )
        except Exception as e:
            return SandboxResult(
                success=False, exit_code=-1, stdout="", stderr=str(e)
            )

    # ── Evolution lifecycle ──────────────────────────────────────────

    def begin_evolution(self, generation: int) -> str | None:
        """Begin an evolution attempt: create snapshot and branch.

        Returns the pre-evolution commit hash, or None if checks fail.
        """
        self.audit.log_cycle_start(generation)

        if not self.pre_cycle_check():
            self.audit.log_cycle_end(generation, "blocked_by_safety_check")
            return None

        snapshot = self.rollback.create_snapshot(f"pre-gen-{generation}")
        branch_name = f"evolution/gen-{generation}"
        if not self.rollback.create_branch(branch_name):
            return None

        return snapshot

    def apply_changes(self, changes: dict[str, str]) -> bool:
        """Write validated changes to disk."""
        for file_path, content in changes.items():
            full_path = self.settings.project_root / file_path
            full_path.parent.mkdir(parents=True, exist_ok=True)
            full_path.write_text(content)
        return True

    def complete_evolution(self, generation: int, goal: str) -> bool:
        """Commit and merge a successful evolution."""
        branch_name = f"evolution/gen-{generation}"
        self.rollback.commit_evolution(generation, goal)

        if not self.rollback.merge_branch(branch_name):
            logger.error("Merge failed for generation %d", generation)
            self.audit.log_cycle_end(generation, "merge_failed")
            return False

        # Re-save checksums (kernel shouldn't have changed, but verify)
        valid, tampered = self.integrity.verify()
        if not valid:
            logger.error("Integrity check failed after merge!")
            self.audit.log_integrity_failure(tampered)
            return False

        self.audit.log_cycle_end(generation, "success")
        logger.info("Generation %d committed successfully", generation)
        return True

    def abort_evolution(self, generation: int, reason: str) -> None:
        """Roll back a failed evolution attempt."""
        branch_name = f"evolution/gen-{generation}"
        self.rollback.abort_branch(branch_name)
        self.audit.log_rollback(generation, reason)
        self.audit.log_cycle_end(generation, f"aborted: {reason}")
        logger.info("Generation %d aborted: %s", generation, reason)
