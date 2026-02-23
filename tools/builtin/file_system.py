"""File system operations tool."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from tools.base import Tool, ToolCategory, ToolParam, ToolResult, ToolSpec


class FileSystemTool(Tool):
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="file_system",
            description="Read, write, list, and delete files and directories.",
            category=ToolCategory.FILESYSTEM,
            parameters=[
                ToolParam(name="action", type="string", description="One of: read, write, list, delete, exists"),
                ToolParam(name="path", type="string", description="File or directory path"),
                ToolParam(name="content", type="string", description="Content to write (for write action)", required=False),
            ],
        )

    def execute(self, **kwargs: Any) -> ToolResult:
        action = kwargs.get("action", "")
        path_str = kwargs.get("path", "")
        if not path_str:
            return ToolResult(success=False, error="path is required")

        path = Path(path_str)

        if action == "read":
            return self._read(path)
        elif action == "write":
            return self._write(path, kwargs.get("content", ""))
        elif action == "list":
            return self._list(path)
        elif action == "delete":
            return self._delete(path)
        elif action == "exists":
            return ToolResult(success=True, output=str(path.exists()))
        else:
            return ToolResult(success=False, error=f"Unknown action: {action}")

    def _read(self, path: Path) -> ToolResult:
        try:
            content = path.read_text()
            return ToolResult(success=True, output=content)
        except Exception as e:
            return ToolResult(success=False, error=str(e))

    def _write(self, path: Path, content: str) -> ToolResult:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
            return ToolResult(success=True, output=f"Wrote {len(content)} bytes to {path}")
        except Exception as e:
            return ToolResult(success=False, error=str(e))

    def _list(self, path: Path) -> ToolResult:
        try:
            if not path.is_dir():
                return ToolResult(success=False, error=f"Not a directory: {path}")
            entries = sorted(str(e.relative_to(path)) for e in path.iterdir())
            return ToolResult(success=True, output="\n".join(entries))
        except Exception as e:
            return ToolResult(success=False, error=str(e))

    def _delete(self, path: Path) -> ToolResult:
        try:
            if path.is_file():
                path.unlink()
            elif path.is_dir():
                import shutil
                shutil.rmtree(path)
            else:
                return ToolResult(success=False, error=f"Path does not exist: {path}")
            return ToolResult(success=True, output=f"Deleted {path}")
        except Exception as e:
            return ToolResult(success=False, error=str(e))
