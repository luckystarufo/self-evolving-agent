"""Code editing tool for reading and modifying source files."""

from __future__ import annotations

import difflib
from pathlib import Path
from typing import Any

from tools.base import Tool, ToolCategory, ToolParam, ToolResult, ToolSpec


class CodeEditorTool(Tool):
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="code_editor",
            description="Read, search, and edit source code files with line-level precision.",
            category=ToolCategory.CODE,
            parameters=[
                ToolParam(
                    name="action",
                    type="string",
                    description="One of: view, replace, insert, search",
                ),
                ToolParam(name="path", type="string", description="File path to operate on"),
                ToolParam(name="start_line", type="integer", description="Start line (1-indexed)", required=False),
                ToolParam(name="end_line", type="integer", description="End line (1-indexed, inclusive)", required=False),
                ToolParam(name="content", type="string", description="New content for replace/insert", required=False),
                ToolParam(name="pattern", type="string", description="Search pattern (for search action)", required=False),
            ],
        )

    def execute(self, **kwargs: Any) -> ToolResult:
        action = kwargs.get("action", "")
        path_str = kwargs.get("path", "")
        if not path_str:
            return ToolResult(success=False, error="path is required")

        path = Path(path_str)

        if action == "view":
            return self._view(path, kwargs.get("start_line"), kwargs.get("end_line"))
        elif action == "replace":
            return self._replace(path, kwargs.get("start_line"), kwargs.get("end_line"), kwargs.get("content", ""))
        elif action == "insert":
            return self._insert(path, kwargs.get("start_line", 1), kwargs.get("content", ""))
        elif action == "search":
            return self._search(path, kwargs.get("pattern", ""))
        else:
            return ToolResult(success=False, error=f"Unknown action: {action}")

    def _view(self, path: Path, start: Any, end: Any) -> ToolResult:
        try:
            lines = path.read_text().splitlines(keepends=True)
            s = max(1, int(start)) if start else 1
            e = min(len(lines), int(end)) if end else len(lines)
            numbered = [f"{i:4d} | {line}" for i, line in enumerate(lines[s - 1 : e], start=s)]
            return ToolResult(success=True, output="".join(numbered))
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))

    def _replace(self, path: Path, start: Any, end: Any, content: str) -> ToolResult:
        try:
            lines = path.read_text().splitlines(keepends=True)
            s = max(1, int(start)) if start else 1
            e = min(len(lines), int(end)) if end else len(lines)
            new_lines = content.splitlines(keepends=True)
            if new_lines and not new_lines[-1].endswith("\n"):
                new_lines[-1] += "\n"
            old = lines[:]
            lines[s - 1 : e] = new_lines
            path.write_text("".join(lines))
            diff = difflib.unified_diff(old, lines, lineterm="")
            return ToolResult(success=True, output="\n".join(diff) or "Replaced (no diff)")
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))

    def _insert(self, path: Path, line_no: Any, content: str) -> ToolResult:
        try:
            lines = path.read_text().splitlines(keepends=True) if path.exists() else []
            idx = max(0, int(line_no) - 1)
            new_lines = content.splitlines(keepends=True)
            if new_lines and not new_lines[-1].endswith("\n"):
                new_lines[-1] += "\n"
            lines[idx:idx] = new_lines
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("".join(lines))
            return ToolResult(success=True, output=f"Inserted {len(new_lines)} lines at line {line_no}")
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))

    def _search(self, path: Path, pattern: str) -> ToolResult:
        if not pattern:
            return ToolResult(success=False, error="pattern is required for search")
        try:
            matches: list[str] = []
            if path.is_file():
                files = [path]
            elif path.is_dir():
                files = sorted(path.rglob("*.py"))
            else:
                return ToolResult(success=False, error=f"Path not found: {path}")

            for f in files:
                for i, line in enumerate(f.read_text().splitlines(), 1):
                    if pattern.lower() in line.lower():
                        matches.append(f"{f}:{i}: {line.strip()}")
            return ToolResult(success=True, output="\n".join(matches) if matches else "No matches found")
        except Exception as exc:
            return ToolResult(success=False, error=str(exc))
