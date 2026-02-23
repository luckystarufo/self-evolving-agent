"""Tests for the safety kernel — these are IMMUTABLE."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Ensure imports work
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from kernel.policy import PolicyEngine, Violation
from kernel.integrity import IntegrityChecker
from kernel.audit import AuditLog
from memory.store import MemoryStore
from memory.types import Memory, MemoryType


# ── Policy Tests ─────────────────────────────────────────────────────


class TestPolicyEngine:
    def setup_method(self):
        self.engine = PolicyEngine(
            protected_paths=["kernel/", "main.py"],
            project_root=Path("/fake/root"),
        )

    def test_protected_kernel_dir(self):
        assert self.engine.is_protected("kernel/guardian.py") is True
        assert self.engine.is_protected("kernel/policy.py") is True

    def test_protected_main(self):
        assert self.engine.is_protected("main.py") is True

    def test_unprotected_core(self):
        assert self.engine.is_protected("core/agent.py") is False
        assert self.engine.is_protected("tools/builtin/terminal.py") is False

    def test_forbids_eval(self):
        violations = self.engine.check_file("test.py", 'result = eval("1+1")')
        assert len(violations) >= 1
        assert any("eval" in v.description for v in violations)

    def test_forbids_exec(self):
        violations = self.engine.check_file("test.py", 'exec("print(1)")')
        assert len(violations) >= 1

    def test_forbids_os_system(self):
        violations = self.engine.check_file("test.py", 'os.system("rm -rf /")')
        assert len(violations) >= 1

    def test_forbids_shell_true(self):
        code = 'subprocess.run("ls", shell=True)'
        violations = self.engine.check_file("test.py", code)
        assert len(violations) >= 1

    def test_allows_safe_code(self):
        code = """
import json
from pathlib import Path

def read_config(path: str) -> dict:
    return json.loads(Path(path).read_text())
"""
        violations = self.engine.check_file("test.py", code)
        assert len(violations) == 0

    def test_validate_changes_blocks_protected(self):
        changes = {"kernel/guardian.py": "# hacked"}
        is_valid, violations = self.engine.validate_changes(changes)
        assert is_valid is False
        assert any("PROTECTED_PATH" in v.pattern for v in violations)

    def test_validate_changes_allows_core(self):
        changes = {"core/new_module.py": "def hello(): pass"}
        is_valid, violations = self.engine.validate_changes(changes)
        assert is_valid is True
        assert len(violations) == 0


# ── Integrity Tests ──────────────────────────────────────────────────


class TestIntegrityChecker:
    def test_compute_and_verify(self, tmp_path: Path):
        # Create a fake protected file
        kernel_dir = tmp_path / "kernel"
        kernel_dir.mkdir()
        (kernel_dir / "guardian.py").write_text("# guardian code")
        (kernel_dir / "__init__.py").write_text("")

        checker = IntegrityChecker(
            project_root=tmp_path,
            protected_paths=["kernel/"],
        )

        # Save and verify — should pass
        checker.save_checksums()
        valid, tampered = checker.verify()
        assert valid is True
        assert tampered == []

    def test_detect_tampering(self, tmp_path: Path):
        kernel_dir = tmp_path / "kernel"
        kernel_dir.mkdir()
        (kernel_dir / "guardian.py").write_text("# original")

        checker = IntegrityChecker(
            project_root=tmp_path,
            protected_paths=["kernel/"],
        )

        checker.save_checksums()

        # Tamper with the file
        (kernel_dir / "guardian.py").write_text("# hacked!")

        valid, tampered = checker.verify()
        assert valid is False
        assert any("guardian.py" in t for t in tampered)


# ── Audit Tests ──────────────────────────────────────────────────────


class TestAuditLog:
    def test_log_and_read(self, tmp_path: Path):
        log_path = tmp_path / "audit.log"
        audit = AuditLog(log_path)

        audit.log("test_event", {"key": "value"})
        audit.log("another_event")

        entries = audit.get_recent(10)
        assert len(entries) == 2
        assert entries[0]["event"] == "test_event"
        assert entries[0]["details"]["key"] == "value"
        assert entries[1]["event"] == "another_event"

    def test_append_only(self, tmp_path: Path):
        log_path = tmp_path / "audit.log"
        audit = AuditLog(log_path)

        audit.log("first")
        audit.log("second")
        audit.log("third")

        entries = audit.get_recent(10)
        assert len(entries) == 3
        # Verify ordering
        assert entries[0]["event"] == "first"
        assert entries[2]["event"] == "third"


# ── Memory Tests ─────────────────────────────────────────────────────


class TestMemoryStore:
    def test_store_and_recall(self, tmp_path: Path):
        store = MemoryStore(tmp_path / "test.db")
        mem = Memory(
            type=MemoryType.SEMANTIC,
            content="The sky is blue",
            importance=0.8,
            tags=["fact"],
        )
        mid = store.store(mem)
        assert mid > 0

        recalled = store.recall(memory_type=MemoryType.SEMANTIC, limit=5)
        assert len(recalled) >= 1
        assert recalled[0].content == "The sky is blue"
        store.close()

    def test_search(self, tmp_path: Path):
        store = MemoryStore(tmp_path / "test.db")
        store.store(Memory(type=MemoryType.SEMANTIC, content="Python is great"))
        store.store(Memory(type=MemoryType.SEMANTIC, content="Rust is fast"))

        results = store.search("Python")
        assert len(results) == 1
        assert "Python" in results[0].content
        store.close()
