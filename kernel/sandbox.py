"""Docker-based isolated sandbox for testing agent-written code."""

from __future__ import annotations

import logging
import tempfile
import shutil
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class SandboxResult:
    """Result of running code in the sandbox."""

    success: bool
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False


class Sandbox:
    """Runs tests inside a Docker container for isolation."""

    def __init__(
        self,
        project_root: Path,
        image_name: str = "self-evolving-agent-sandbox",
        timeout: int = 120,
        memory_limit: str = "512m",
    ) -> None:
        self.project_root = project_root
        self.image_name = image_name
        self.timeout = timeout
        self.memory_limit = memory_limit

    def build_image(self) -> bool:
        """Build the sandbox Docker image."""
        import subprocess

        result = subprocess.run(
            ["docker", "build", "-t", self.image_name, "."],
            cwd=self.project_root,
            capture_output=True,
            text=True,
            timeout=300,
        )
        if result.returncode != 0:
            logger.error("Docker build failed: %s", result.stderr[-500:])
            return False
        logger.info("Built sandbox image: %s", self.image_name)
        return True

    def image_exists(self) -> bool:
        """Check if the sandbox image exists."""
        import subprocess

        result = subprocess.run(
            ["docker", "image", "inspect", self.image_name],
            capture_output=True,
            text=True,
        )
        return result.returncode == 0

    def run_tests(self, test_paths: list[str] | None = None) -> SandboxResult:
        """Run the test suite inside a Docker container.

        Args:
            test_paths: Specific test files/directories to run. Defaults to all tests.
        """
        import subprocess

        cmd = ["pytest", "-v", "--tb=short"]
        if test_paths:
            cmd.extend(test_paths)
        else:
            cmd.append("tests/")

        docker_cmd = [
            "docker", "run",
            "--rm",
            "--memory", self.memory_limit,
            "--network", "none",  # no network access
            "--read-only",  # read-only filesystem
            "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
            "-w", "/workspace",
            "-v", f"{self.project_root}:/workspace:ro",
            self.image_name,
        ] + cmd

        try:
            result = subprocess.run(
                docker_cmd,
                capture_output=True,
                text=True,
                timeout=self.timeout,
            )
            return SandboxResult(
                success=result.returncode == 0,
                exit_code=result.returncode,
                stdout=result.stdout,
                stderr=result.stderr,
            )
        except subprocess.TimeoutExpired:
            logger.error("Sandbox timed out after %ds", self.timeout)
            return SandboxResult(
                success=False, exit_code=-1, stdout="", stderr="Timeout", timed_out=True
            )
        except FileNotFoundError:
            logger.error("Docker not found — is it installed?")
            return SandboxResult(
                success=False, exit_code=-1, stdout="", stderr="Docker not found"
            )
        except Exception as e:
            logger.error("Sandbox error: %s", e)
            return SandboxResult(
                success=False, exit_code=-1, stdout="", stderr=str(e)
            )

    def run_command(self, command: str) -> SandboxResult:
        """Run an arbitrary command in the sandbox."""
        import subprocess

        docker_cmd = [
            "docker", "run",
            "--rm",
            "--memory", self.memory_limit,
            "--network", "none",
            "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m",
            "-w", "/workspace",
            "-v", f"{self.project_root}:/workspace:ro",
            self.image_name,
            "bash", "-c", command,
        ]

        try:
            result = subprocess.run(
                docker_cmd,
                capture_output=True,
                text=True,
                timeout=self.timeout,
            )
            return SandboxResult(
                success=result.returncode == 0,
                exit_code=result.returncode,
                stdout=result.stdout,
                stderr=result.stderr,
            )
        except subprocess.TimeoutExpired:
            return SandboxResult(
                success=False, exit_code=-1, stdout="", stderr="Timeout", timed_out=True
            )
        except Exception as e:
            return SandboxResult(
                success=False, exit_code=-1, stdout="", stderr=str(e)
            )
