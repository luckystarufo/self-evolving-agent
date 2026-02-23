"""Python code execution tool."""

from __future__ import annotations

import io
import contextlib
import traceback
from typing import Any

from tools.base import Tool, ToolCategory, ToolParam, ToolResult, ToolSpec


class PythonExecTool(Tool):
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="python_exec",
            description="Execute Python code and capture output.",
            category=ToolCategory.CODE,
            parameters=[
                ToolParam(name="code", type="string", description="Python code to execute"),
            ],
        )

    def execute(self, **kwargs: Any) -> ToolResult:
        code = kwargs.get("code", "")
        if not code:
            return ToolResult(success=False, error="code is required")

        stdout_buf = io.StringIO()
        stderr_buf = io.StringIO()
        local_ns: dict[str, Any] = {}

        try:
            with contextlib.redirect_stdout(stdout_buf), contextlib.redirect_stderr(stderr_buf):
                exec(code, {"__builtins__": __builtins__}, local_ns)  # noqa: S102
            return ToolResult(
                success=True,
                output=stdout_buf.getvalue(),
                error=stderr_buf.getvalue(),
            )
        except Exception:
            return ToolResult(
                success=False,
                output=stdout_buf.getvalue(),
                error=traceback.format_exc(),
            )
