"""Shell command execution tool."""

from __future__ import annotations

import subprocess
from typing import Any

from tools.base import Tool, ToolCategory, ToolParam, ToolResult, ToolSpec


class TerminalTool(Tool):
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="terminal",
            description="Execute shell commands and return stdout/stderr.",
            category=ToolCategory.TERMINAL,
            parameters=[
                ToolParam(name="command", type="string", description="Shell command to execute"),
                ToolParam(name="timeout", type="integer", description="Timeout in seconds", required=False),
            ],
        )

    def execute(self, **kwargs: Any) -> ToolResult:
        command = kwargs.get("command", "")
        timeout = int(kwargs.get("timeout", 30))
        if not command:
            return ToolResult(success=False, error="command is required")
        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=kwargs.get("cwd"),
            )
            return ToolResult(
                success=result.returncode == 0,
                output=result.stdout,
                error=result.stderr,
                data={"returncode": result.returncode},
            )
        except subprocess.TimeoutExpired:
            return ToolResult(success=False, error=f"Command timed out after {timeout}s")
        except Exception as e:
            return ToolResult(success=False, error=str(e))
