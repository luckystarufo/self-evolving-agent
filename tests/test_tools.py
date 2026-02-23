"""Tests for the tool system."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.base import Tool, ToolCategory, ToolParam, ToolResult, ToolSpec
from tools.registry import ToolRegistry
from tools.builtin.file_system import FileSystemTool
from tools.builtin.terminal import TerminalTool
from tools.builtin.python_exec import PythonExecTool
from tools.builtin.code_editor import CodeEditorTool


# ── Base Tool Tests ──────────────────────────────────────────────────


class TestToolSpec:
    def test_tool_to_claude_format(self):
        tool = FileSystemTool()
        claude_tool = tool.to_claude_tool()
        assert claude_tool["name"] == "file_system"
        assert "properties" in claude_tool["input_schema"]
        assert "action" in claude_tool["input_schema"]["properties"]


# ── FileSystem Tool Tests ────────────────────────────────────────────


class TestFileSystemTool:
    def setup_method(self):
        self.tool = FileSystemTool()

    def test_write_and_read(self, tmp_path: Path):
        test_file = str(tmp_path / "test.txt")
        result = self.tool.execute(action="write", path=test_file, content="hello world")
        assert result.success is True

        result = self.tool.execute(action="read", path=test_file)
        assert result.success is True
        assert result.output == "hello world"

    def test_list_dir(self, tmp_path: Path):
        (tmp_path / "a.txt").write_text("a")
        (tmp_path / "b.txt").write_text("b")

        result = self.tool.execute(action="list", path=str(tmp_path))
        assert result.success is True
        assert "a.txt" in result.output
        assert "b.txt" in result.output

    def test_exists(self, tmp_path: Path):
        result = self.tool.execute(action="exists", path=str(tmp_path / "nope.txt"))
        assert result.output == "False"

        (tmp_path / "yes.txt").write_text("yes")
        result = self.tool.execute(action="exists", path=str(tmp_path / "yes.txt"))
        assert result.output == "True"

    def test_delete(self, tmp_path: Path):
        f = tmp_path / "delete_me.txt"
        f.write_text("goodbye")
        result = self.tool.execute(action="delete", path=str(f))
        assert result.success is True
        assert not f.exists()


# ── Terminal Tool Tests ──────────────────────────────────────────────


class TestTerminalTool:
    def setup_method(self):
        self.tool = TerminalTool()

    def test_echo(self):
        result = self.tool.execute(command="echo hello")
        assert result.success is True
        assert "hello" in result.output

    def test_failing_command(self):
        result = self.tool.execute(command="false")
        assert result.success is False

    def test_timeout(self):
        result = self.tool.execute(command="sleep 10", timeout=1)
        assert result.success is False
        assert "timed out" in result.error.lower()


# ── PythonExec Tool Tests ────────────────────────────────────────────


class TestPythonExecTool:
    def setup_method(self):
        self.tool = PythonExecTool()

    def test_simple_print(self):
        result = self.tool.execute(code='print("hello from exec")')
        assert result.success is True
        assert "hello from exec" in result.output

    def test_syntax_error(self):
        result = self.tool.execute(code="def broken(")
        assert result.success is False
        assert "SyntaxError" in result.error

    def test_computation(self):
        result = self.tool.execute(code="import math\nprint(math.factorial(10))")
        assert result.success is True
        assert "3628800" in result.output


# ── CodeEditor Tool Tests ────────────────────────────────────────────


class TestCodeEditorTool:
    def setup_method(self):
        self.tool = CodeEditorTool()

    def test_view(self, tmp_path: Path):
        f = tmp_path / "code.py"
        f.write_text("line1\nline2\nline3\n")

        result = self.tool.execute(action="view", path=str(f))
        assert result.success is True
        assert "line1" in result.output
        assert "line3" in result.output

    def test_view_range(self, tmp_path: Path):
        f = tmp_path / "code.py"
        f.write_text("a\nb\nc\nd\ne\n")

        result = self.tool.execute(action="view", path=str(f), start_line=2, end_line=4)
        assert result.success is True
        assert "b" in result.output
        assert "d" in result.output

    def test_search(self, tmp_path: Path):
        f = tmp_path / "code.py"
        f.write_text("def foo():\n    pass\ndef bar():\n    return 42\n")

        result = self.tool.execute(action="search", path=str(f), pattern="def")
        assert result.success is True
        assert "foo" in result.output
        assert "bar" in result.output


# ── Registry Tests ───────────────────────────────────────────────────


class TestToolRegistry:
    def test_discover_builtin(self):
        registry = ToolRegistry()
        registry.discover_builtin()
        names = registry.list_names()
        assert "file_system" in names
        assert "terminal" in names
        assert "python_exec" in names
        assert "web_request" in names
        assert "code_editor" in names

    def test_execute_unknown_tool(self):
        registry = ToolRegistry()
        result = registry.execute("nonexistent", arg="value")
        assert result.success is False
        assert "Unknown tool" in result.error

    def test_to_claude_tools(self):
        registry = ToolRegistry()
        registry.discover_builtin()
        tools = registry.to_claude_tools()
        assert len(tools) >= 5
        assert all("name" in t for t in tools)
        assert all("input_schema" in t for t in tools)
