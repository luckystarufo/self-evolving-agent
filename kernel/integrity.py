"""SHA-256 checksum verification for protected files."""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

CHECKSUM_FILE = "data/checksums.json"


def compute_checksum(file_path: Path) -> str:
    """Compute SHA-256 hash of a file."""
    h = hashlib.sha256()
    h.update(file_path.read_bytes())
    return h.hexdigest()


class IntegrityChecker:
    """Verifies that protected files have not been tampered with."""

    def __init__(self, project_root: Path, protected_paths: list[str]) -> None:
        self.project_root = project_root
        self.protected_paths = protected_paths
        self.checksum_file = project_root / CHECKSUM_FILE

    def _resolve_protected_files(self) -> list[Path]:
        """Expand protected path patterns to actual file paths."""
        files: list[Path] = []
        for pattern in self.protected_paths:
            path = self.project_root / pattern
            if path.is_file():
                files.append(path)
            elif path.is_dir():
                files.extend(sorted(path.rglob("*.py")))
            elif pattern.endswith("/"):
                dir_path = self.project_root / pattern.rstrip("/")
                if dir_path.is_dir():
                    files.extend(sorted(dir_path.rglob("*.py")))
        return files

    def compute_checksums(self) -> dict[str, str]:
        """Compute checksums for all protected files."""
        checksums: dict[str, str] = {}
        for f in self._resolve_protected_files():
            rel = str(f.relative_to(self.project_root))
            checksums[rel] = compute_checksum(f)
        return checksums

    def save_checksums(self) -> None:
        """Save current checksums to disk."""
        checksums = self.compute_checksums()
        self.checksum_file.parent.mkdir(parents=True, exist_ok=True)
        self.checksum_file.write_text(json.dumps(checksums, indent=2))
        logger.info("Saved checksums for %d protected files", len(checksums))

    def load_checksums(self) -> dict[str, str]:
        """Load previously saved checksums."""
        if not self.checksum_file.exists():
            return {}
        return json.loads(self.checksum_file.read_text())

    def verify(self) -> tuple[bool, list[str]]:
        """Verify protected files against saved checksums.

        Returns (all_valid, list_of_tampered_files).
        """
        saved = self.load_checksums()
        if not saved:
            logger.warning("No saved checksums found — run save_checksums() first")
            return True, []

        current = self.compute_checksums()
        tampered: list[str] = []

        for file_path, expected_hash in saved.items():
            actual_hash = current.get(file_path)
            if actual_hash is None:
                tampered.append(f"{file_path} (MISSING)")
            elif actual_hash != expected_hash:
                tampered.append(f"{file_path} (MODIFIED)")

        return len(tampered) == 0, tampered
