"""Git-based snapshot and rollback system."""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)


class RollbackManager:
    """Creates git snapshots before changes and rolls back on failure."""

    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root

    def _git(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *args],
            cwd=self.project_root,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def is_git_repo(self) -> bool:
        result = self._git("rev-parse", "--is-inside-work-tree")
        return result.returncode == 0

    def init_repo(self) -> None:
        """Initialize a git repo if one doesn't exist."""
        if not self.is_git_repo():
            self._git("init")
            self._git("add", "-A")
            self._git("commit", "-m", "Generation 0: initial state")
            logger.info("Initialized git repository")

    def get_current_commit(self) -> str:
        """Return the current HEAD commit hash."""
        result = self._git("rev-parse", "HEAD")
        return result.stdout.strip()

    def create_snapshot(self, message: str = "pre-evolution snapshot") -> str:
        """Stage all changes and commit as a snapshot, return commit hash."""
        self._git("add", "-A")
        result = self._git("commit", "-m", f"[snapshot] {message}", "--allow-empty")
        if result.returncode != 0:
            logger.warning("Snapshot commit returned: %s", result.stderr)
        return self.get_current_commit()

    def create_branch(self, branch_name: str) -> bool:
        """Create and checkout a new branch for an evolution attempt."""
        result = self._git("checkout", "-b", branch_name)
        if result.returncode != 0:
            logger.error("Failed to create branch %s: %s", branch_name, result.stderr)
            return False
        return True

    def commit_evolution(self, generation: int, goal: str) -> str:
        """Commit a successful evolution on the current branch."""
        self._git("add", "-A")
        msg = f"Generation {generation}: {goal}"
        self._git("commit", "-m", msg)
        commit = self.get_current_commit()
        logger.info("Committed evolution: %s", msg)
        return commit

    def merge_branch(self, branch_name: str) -> bool:
        """Merge an evolution branch into main."""
        self._git("checkout", "main")
        result = self._git("merge", branch_name, "--no-ff", "-m", f"Merge {branch_name}")
        if result.returncode != 0:
            # Try master if main doesn't exist
            self._git("checkout", "master")
            result = self._git("merge", branch_name, "--no-ff", "-m", f"Merge {branch_name}")
        if result.returncode != 0:
            logger.error("Merge failed: %s", result.stderr)
            return False
        # Clean up the branch
        self._git("branch", "-d", branch_name)
        return True

    def rollback(self, commit_hash: str) -> bool:
        """Hard reset to a previous commit."""
        # First go back to main/master
        result = self._git("checkout", "main")
        if result.returncode != 0:
            self._git("checkout", "master")

        result = self._git("reset", "--hard", commit_hash)
        if result.returncode != 0:
            logger.error("Rollback failed: %s", result.stderr)
            return False
        logger.info("Rolled back to %s", commit_hash[:8])
        return True

    def abort_branch(self, branch_name: str) -> None:
        """Abandon an evolution branch and return to main."""
        # Discard any uncommitted changes
        self._git("checkout", "--", ".")
        self._git("clean", "-fd")
        # Switch back to main
        result = self._git("checkout", "main")
        if result.returncode != 0:
            self._git("checkout", "master")
        # Delete the failed branch
        self._git("branch", "-D", branch_name)
        logger.info("Aborted branch %s", branch_name)

    def get_generation_log(self, limit: int = 20) -> list[str]:
        """Return recent commit messages."""
        result = self._git("log", f"--oneline", f"-{limit}")
        if result.returncode != 0:
            return []
        return result.stdout.strip().splitlines()
