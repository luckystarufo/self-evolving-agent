"""Shared test fixtures."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

# Ensure the project root is on the path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


@pytest.fixture
def project_root() -> Path:
    return PROJECT_ROOT


@pytest.fixture
def temp_dir(tmp_path: Path) -> Path:
    """A temporary directory for test files."""
    return tmp_path


@pytest.fixture
def sample_python_file(tmp_path: Path) -> Path:
    """Create a sample Python file for testing."""
    f = tmp_path / "sample.py"
    f.write_text('def hello():\n    return "Hello, world!"\n')
    return f


@pytest.fixture
def mock_settings(tmp_path: Path):
    """Create a Settings instance with test-safe paths."""
    from config.settings import Settings

    return Settings(
        anthropic_api_key="test-key-not-real",
        project_root=tmp_path,
        data_dir=tmp_path / "data",
        kernel_dir=tmp_path / "kernel",
        core_dir=tmp_path / "core",
        tools_dir=tmp_path / "tools",
        memory_dir=tmp_path / "memory",
        memory_db_path=tmp_path / "data" / "memory.db",
        audit_log_path=tmp_path / "data" / "audit.log",
    )
