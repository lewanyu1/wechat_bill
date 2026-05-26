import json
import sqlite3
import threading
import time
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from loguru import logger

from src.storage.config import settings


class LocalCache:
    """SQLite-based dedup cache and retry queue."""

    def __init__(self, db_path: Path | None = None) -> None:
        self._db_path = str(db_path or settings.cache_path)
        self._db_path_parent = Path(self._db_path).parent
        self._lock = threading.Lock()
        self._init_db()

    def _init_db(self) -> None:
        self._db_path_parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS pushed (
                    record_id TEXT PRIMARY KEY,
                    pushed_at REAL NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS retry_queue (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    payload TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    attempts INTEGER DEFAULT 0,
                    last_error TEXT
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_retry_created ON retry_queue(created_at)")
            conn.commit()

    @contextmanager
    def _connect(self) -> Generator[sqlite3.Connection, None, None]:
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def is_pushed(self, record_id: str) -> bool:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT 1 FROM pushed WHERE record_id = ?", (record_id,)).fetchone()
            return row is not None

    def mark_pushed(self, record_ids: list[str]) -> None:
        now = time.time()
        with self._lock, self._connect() as conn:
            conn.executemany(
                "INSERT OR IGNORE INTO pushed (record_id, pushed_at) VALUES (?, ?)",
                [(rid, now) for rid in record_ids],
            )
            conn.commit()

    def enqueue_retry(self, records: list[dict], error: str = "") -> None:
        now = time.time()
        payload = json.dumps(records, ensure_ascii=False)
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO retry_queue (payload, created_at, attempts, last_error) VALUES (?, ?, 0, ?)",
                (payload, now, error),
            )
            conn.commit()

    def pop_retry_batch(self, limit: int = 10) -> list[tuple[int, list[dict]]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, payload FROM retry_queue ORDER BY created_at ASC LIMIT ?",
                (limit,),
            ).fetchall()
            result = [(r["id"], json.loads(r["payload"])) for r in rows]
            if result:
                ids = [r[0] for r in result]
                conn.executemany(
                    "UPDATE retry_queue SET attempts = attempts + 1 WHERE id = ?",
                    [(i,) for i in ids],
                )
                conn.commit()
            return result

    def remove_retry(self, retry_id: int) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM retry_queue WHERE id = ?", (retry_id,))
            conn.commit()

    def retry_queue_size(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) as cnt FROM retry_queue").fetchone()
            return row["cnt"]

    def prune_pushed(self, before_days: int = 30) -> None:
        cutoff = time.time() - before_days * 86400
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM pushed WHERE pushed_at < ?", (cutoff,))
            conn.commit()
