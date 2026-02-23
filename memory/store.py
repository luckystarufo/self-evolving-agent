"""SQLite-backed persistent memory store."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from memory.types import Episode, Memory, MemoryType


class MemoryStore:
    """Persistent memory backed by SQLite."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(db_path))
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT NOT NULL,
                content TEXT NOT NULL,
                metadata TEXT DEFAULT '{}',
                importance REAL DEFAULT 0.5,
                created_at TEXT NOT NULL,
                accessed_at TEXT,
                access_count INTEGER DEFAULT 0,
                tags TEXT DEFAULT '[]'
            );

            CREATE TABLE IF NOT EXISTS episodes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                generation INTEGER NOT NULL,
                goal TEXT NOT NULL,
                outcome TEXT NOT NULL,
                changes TEXT DEFAULT '[]',
                reflection TEXT DEFAULT '',
                timestamp TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_memories_type ON memories(type);
            CREATE INDEX IF NOT EXISTS idx_memories_importance ON memories(importance DESC);
            CREATE INDEX IF NOT EXISTS idx_episodes_generation ON episodes(generation);
            """
        )
        self._conn.commit()

    # ── Memory CRUD ──────────────────────────────────────────────────

    def store(self, memory: Memory) -> int:
        cur = self._conn.execute(
            """INSERT INTO memories (type, content, metadata, importance, created_at, tags)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                memory.type.value,
                memory.content,
                json.dumps(memory.metadata),
                memory.importance,
                memory.created_at.isoformat(),
                json.dumps(memory.tags),
            ),
        )
        self._conn.commit()
        return cur.lastrowid  # type: ignore[return-value]

    def recall(
        self,
        memory_type: MemoryType | None = None,
        limit: int = 20,
        min_importance: float = 0.0,
        tags: list[str] | None = None,
    ) -> list[Memory]:
        query = "SELECT * FROM memories WHERE importance >= ?"
        params: list = [min_importance]

        if memory_type:
            query += " AND type = ?"
            params.append(memory_type.value)

        if tags:
            for tag in tags:
                query += " AND tags LIKE ?"
                params.append(f"%{tag}%")

        query += " ORDER BY importance DESC, created_at DESC LIMIT ?"
        params.append(limit)

        rows = self._conn.execute(query, params).fetchall()
        memories = []
        for row in rows:
            m = Memory(
                id=row["id"],
                type=MemoryType(row["type"]),
                content=row["content"],
                metadata=json.loads(row["metadata"]),
                importance=row["importance"],
                created_at=datetime.fromisoformat(row["created_at"]),
                accessed_at=datetime.fromisoformat(row["accessed_at"]) if row["accessed_at"] else None,
                access_count=row["access_count"],
                tags=json.loads(row["tags"]),
            )
            # Update access metadata
            now = datetime.now(timezone.utc)
            self._conn.execute(
                "UPDATE memories SET accessed_at = ?, access_count = access_count + 1 WHERE id = ?",
                (now.isoformat(), m.id),
            )
            memories.append(m)

        self._conn.commit()
        return memories

    def search(self, query_text: str, limit: int = 10) -> list[Memory]:
        """Simple keyword search across memory content."""
        rows = self._conn.execute(
            "SELECT * FROM memories WHERE content LIKE ? ORDER BY importance DESC LIMIT ?",
            (f"%{query_text}%", limit),
        ).fetchall()
        return [
            Memory(
                id=row["id"],
                type=MemoryType(row["type"]),
                content=row["content"],
                metadata=json.loads(row["metadata"]),
                importance=row["importance"],
                created_at=datetime.fromisoformat(row["created_at"]),
                tags=json.loads(row["tags"]),
            )
            for row in rows
        ]

    # ── Episodes ─────────────────────────────────────────────────────

    def record_episode(self, episode: Episode) -> int:
        cur = self._conn.execute(
            """INSERT INTO episodes (generation, goal, outcome, changes, reflection, timestamp)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                episode.generation,
                episode.goal,
                episode.outcome,
                json.dumps(episode.changes),
                episode.reflection,
                episode.timestamp.isoformat(),
            ),
        )
        self._conn.commit()
        return cur.lastrowid  # type: ignore[return-value]

    def get_episodes(self, limit: int = 10) -> list[Episode]:
        rows = self._conn.execute(
            "SELECT * FROM episodes ORDER BY generation DESC LIMIT ?", (limit,)
        ).fetchall()
        return [
            Episode(
                generation=row["generation"],
                goal=row["goal"],
                outcome=row["outcome"],
                changes=json.loads(row["changes"]),
                reflection=row["reflection"],
                timestamp=datetime.fromisoformat(row["timestamp"]),
            )
            for row in rows
        ]

    def get_latest_generation(self) -> int:
        row = self._conn.execute(
            "SELECT MAX(generation) as gen FROM episodes"
        ).fetchone()
        return row["gen"] if row and row["gen"] is not None else 0

    # ── Housekeeping ─────────────────────────────────────────────────

    def close(self) -> None:
        self._conn.close()
