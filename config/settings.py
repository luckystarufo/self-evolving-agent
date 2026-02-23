"""Application settings loaded from environment and .env file."""

from __future__ import annotations

import os
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings

# Project root is the parent of the config/ directory
PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """All configurable settings for the self-evolving agent."""

    model_config = {"env_file": str(PROJECT_ROOT / ".env"), "extra": "ignore"}

    # ── API ──────────────────────────────────────────────────────────
    anthropic_api_key: str = Field(..., description="Anthropic API key")
    model_name: str = Field("claude-sonnet-4-20250514", description="Claude model to use")
    max_tokens: int = Field(4096, description="Max tokens per API response")

    # ── Paths ────────────────────────────────────────────────────────
    project_root: Path = Field(default=PROJECT_ROOT)
    data_dir: Path = Field(default=PROJECT_ROOT / "data")
    kernel_dir: Path = Field(default=PROJECT_ROOT / "kernel")
    core_dir: Path = Field(default=PROJECT_ROOT / "core")
    tools_dir: Path = Field(default=PROJECT_ROOT / "tools")
    memory_dir: Path = Field(default=PROJECT_ROOT / "memory")

    # ── Memory ───────────────────────────────────────────────────────
    memory_db_path: Path = Field(default=PROJECT_ROOT / "data" / "memory.db")

    # ── Audit ────────────────────────────────────────────────────────
    audit_log_path: Path = Field(default=PROJECT_ROOT / "data" / "audit.log")

    # ── Sandbox ──────────────────────────────────────────────────────
    sandbox_image: str = Field("self-evolving-agent-sandbox", description="Docker image name")
    sandbox_timeout: int = Field(120, description="Sandbox execution timeout in seconds")
    sandbox_memory_limit: str = Field("512m", description="Container memory limit")

    # ── Evolution ────────────────────────────────────────────────────
    max_evolution_cycles: int = Field(0, description="0 = run forever")
    cycle_cooldown: int = Field(5, description="Seconds between evolution cycles")

    # ── Safety ───────────────────────────────────────────────────────
    protected_paths: list[str] = Field(
        default=[
            "kernel/",
            "main.py",
            "tests/test_kernel.py",
        ],
        description="Glob patterns the agent cannot modify",
    )


def get_settings() -> Settings:
    """Return a cached Settings instance."""
    if not hasattr(get_settings, "_instance"):
        get_settings._instance = Settings()  # type: ignore[arg-type]
    return get_settings._instance
