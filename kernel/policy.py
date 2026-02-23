"""Forbidden pattern enforcement for agent-generated code."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Violation:
    """A policy violation found in code."""

    file: str
    line: int
    pattern: str
    description: str
    content: str


# Patterns that are forbidden in agent-generated code
FORBIDDEN_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\beval\s*\("), "Use of eval() is forbidden"),
    (re.compile(r"\bexec\s*\("), "Use of exec() is forbidden"),
    (re.compile(r"\bos\.system\s*\("), "Use of os.system() is forbidden"),
    (re.compile(r"\bsubprocess\.\w+\(.*shell\s*=\s*True"), "subprocess with shell=True is forbidden"),
    (re.compile(r"__import__\s*\("), "Use of __import__() is forbidden"),
    (re.compile(r"\bcompile\s*\(.*exec"), "Dynamic code compilation is forbidden"),
    (re.compile(r"open\s*\(.*/etc/"), "Accessing system files is forbidden"),
    (re.compile(r"\brmtree\s*\(\s*['\"/]"), "Deleting root paths is forbidden"),
]


@dataclass
class PolicyEngine:
    """Validates code changes against safety policies."""

    protected_paths: list[str] = field(default_factory=lambda: ["kernel/", "main.py", "tests/test_kernel.py"])
    project_root: Path = field(default_factory=lambda: Path.cwd())

    def is_protected(self, file_path: str) -> bool:
        """Check if a file path falls within protected areas."""
        rel = file_path
        # Normalize to relative path
        try:
            rel = str(Path(file_path).relative_to(self.project_root))
        except ValueError:
            pass  # already relative

        for protected in self.protected_paths:
            if protected.endswith("/"):
                if rel.startswith(protected) or rel.startswith(protected.rstrip("/")):
                    return True
            else:
                if rel == protected:
                    return True
        return False

    def check_file(self, file_path: str, content: str) -> list[Violation]:
        """Scan a single file's content for forbidden patterns."""
        violations = []
        for i, line in enumerate(content.splitlines(), 1):
            for pattern, description in FORBIDDEN_PATTERNS:
                if pattern.search(line):
                    violations.append(
                        Violation(
                            file=file_path,
                            line=i,
                            pattern=pattern.pattern,
                            description=description,
                            content=line.strip(),
                        )
                    )
        return violations

    def validate_changes(self, changes: dict[str, str]) -> tuple[bool, list[Violation]]:
        """Validate a set of file changes (path → content).

        Returns (is_valid, violations).
        """
        all_violations: list[Violation] = []

        for file_path, content in changes.items():
            # Check protected paths
            if self.is_protected(file_path):
                all_violations.append(
                    Violation(
                        file=file_path,
                        line=0,
                        pattern="PROTECTED_PATH",
                        description=f"Cannot modify protected file: {file_path}",
                        content="",
                    )
                )
                continue

            # Check forbidden patterns
            all_violations.extend(self.check_file(file_path, content))

        return len(all_violations) == 0, all_violations
