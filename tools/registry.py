"""Tool discovery and registration."""

from __future__ import annotations

import importlib
import pkgutil
from pathlib import Path
from typing import Any

from tools.base import Tool, ToolResult


class ToolRegistry:
    """Discovers, registers, and dispatches tools."""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    # ── Registration ─────────────────────────────────────────────────

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def unregister(self, name: str) -> None:
        self._tools.pop(name, None)

    # ── Discovery ────────────────────────────────────────────────────

    def discover_builtin(self) -> None:
        """Auto-discover and register all tools in tools/builtin/."""
        import tools.builtin as builtin_pkg

        for _importer, modname, _ispkg in pkgutil.iter_modules(builtin_pkg.__path__):
            module = importlib.import_module(f"tools.builtin.{modname}")
            for attr_name in dir(module):
                attr = getattr(module, attr_name)
                if (
                    isinstance(attr, type)
                    and issubclass(attr, Tool)
                    and attr is not Tool
                ):
                    self.register(attr())

    def discover_acquired(self) -> None:
        """Auto-discover and register agent-created tools in tools/acquired/."""
        acquired_dir = Path(__file__).parent / "acquired"
        if not acquired_dir.exists():
            return
        import tools.acquired as acquired_pkg

        for _importer, modname, _ispkg in pkgutil.iter_modules(acquired_pkg.__path__):
            try:
                module = importlib.import_module(f"tools.acquired.{modname}")
                for attr_name in dir(module):
                    attr = getattr(module, attr_name)
                    if (
                        isinstance(attr, type)
                        and issubclass(attr, Tool)
                        and attr is not Tool
                    ):
                        self.register(attr())
            except Exception:
                continue  # skip broken acquired tools

    def discover_all(self) -> None:
        self.discover_builtin()
        self.discover_acquired()

    # ── Access ───────────────────────────────────────────────────────

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def list_tools(self) -> list[Tool]:
        return list(self._tools.values())

    def list_names(self) -> list[str]:
        return list(self._tools.keys())

    # ── Execution ────────────────────────────────────────────────────

    def execute(self, name: str, **kwargs: Any) -> ToolResult:
        tool = self._tools.get(name)
        if tool is None:
            return ToolResult(success=False, error=f"Unknown tool: {name}")
        try:
            return tool.execute(**kwargs)
        except Exception as exc:
            return ToolResult(success=False, error=f"{type(exc).__name__}: {exc}")

    def to_claude_tools(self) -> list[dict[str, Any]]:
        """Return all tool specs in Anthropic tool-use format."""
        return [t.to_claude_tool() for t in self._tools.values()]
