"""다운로드 리스트 저장 (SQLite). 앱을 껐다 켜도 리스트와 상태가 남는다."""
from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass, fields
from pathlib import Path

QUEUED = "QUEUED"
RUNNING = "RUNNING"
COMPLETED = "COMPLETED"
FAILED = "FAILED"


@dataclass
class Item:
    id: int
    url: str
    title: str | None
    media_type: str
    resolution: int | None
    sample_rate: int | None
    status: str
    progress: float
    error: str | None
    error_detail: str | None
    output_path: str | None
    thumbnail_path: str | None
    created_at: float
    finished_at: float | None


_COLUMNS = [f.name for f in fields(Item)]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS downloads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT NOT NULL,
    title TEXT,
    media_type TEXT NOT NULL,
    resolution INTEGER,
    sample_rate INTEGER,
    status TEXT NOT NULL,
    progress REAL NOT NULL DEFAULT 0,
    error TEXT,
    error_detail TEXT,
    output_path TEXT,
    thumbnail_path TEXT,
    created_at REAL NOT NULL,
    finished_at REAL
)
"""


class Database:
    def __init__(self, path: Path | str):
        self._conn = sqlite3.connect(str(path))
        self._conn.row_factory = sqlite3.Row
        self._conn.execute(_SCHEMA)
        self._conn.execute("PRAGMA user_version = 1")
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def _item(self, row: sqlite3.Row | None) -> Item | None:
        return Item(**{c: row[c] for c in _COLUMNS}) if row else None

    def insert(self, url: str, title: str | None, media_type: str,
               resolution: int | None, sample_rate: int | None) -> int:
        cur = self._conn.execute(
            "INSERT INTO downloads (url, title, media_type, resolution, sample_rate, status, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (url, title, media_type, resolution, sample_rate, QUEUED, time.time()),
        )
        self._conn.commit()
        return int(cur.lastrowid)

    def get(self, item_id: int) -> Item | None:
        return self._item(self._conn.execute("SELECT * FROM downloads WHERE id = ?", (item_id,)).fetchone())

    def all(self) -> list[Item]:
        """최근 요청이 위로"""
        rows = self._conn.execute("SELECT * FROM downloads ORDER BY created_at DESC, id DESC").fetchall()
        return [self._item(r) for r in rows]

    def update(self, item_id: int, **values) -> None:
        if not values:
            return
        bad = set(values) - set(_COLUMNS) - {"id"}
        if bad or "id" in values:
            raise ValueError(f"unknown columns: {bad}")
        cols = ", ".join(f"{k} = ?" for k in values)
        self._conn.execute(f"UPDATE downloads SET {cols} WHERE id = ?", (*values.values(), item_id))
        self._conn.commit()

    def delete(self, ids: list[int]) -> None:
        self._conn.executemany("DELETE FROM downloads WHERE id = ?", [(i,) for i in ids])
        self._conn.commit()

    def next_queued(self, exclude: set[int]) -> Item | None:
        """먼저 요청한 대기 항목부터"""
        rows = self._conn.execute(
            "SELECT * FROM downloads WHERE status = ? ORDER BY created_at ASC, id ASC", (QUEUED,)
        ).fetchall()
        for r in rows:
            if r["id"] not in exclude:
                return self._item(r)
        return None

    def count(self, status: str) -> int:
        return self._conn.execute("SELECT COUNT(*) FROM downloads WHERE status = ?", (status,)).fetchone()[0]

    def reset_running(self) -> None:
        """앱이 강제 종료돼 RUNNING으로 남은 항목은 대기열로 돌린다 (받던 부분은 이어받기)"""
        self._conn.execute("UPDATE downloads SET status = ? WHERE status = ?", (QUEUED, RUNNING))
        self._conn.commit()

    def completed(self) -> list[Item]:
        rows = self._conn.execute("SELECT * FROM downloads WHERE status = ?", (COMPLETED,)).fetchall()
        return [self._item(r) for r in rows]

    def requeue(self, item_id: int) -> None:
        self.update(item_id, status=QUEUED, progress=0.0, error=None, error_detail=None, finished_at=None)
