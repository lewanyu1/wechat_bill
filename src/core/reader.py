import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from loguru import logger


class MessageReader:
    """Read-only accessor for decrypted WeChat ChatMsg.db."""

    def __init__(self, db_path: Path | str) -> None:
        self._db_path = str(db_path)

    @contextmanager
    def _connect(self) -> Generator[sqlite3.Connection, None, None]:
        conn = sqlite3.connect(f"file:{self._db_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def table_names(self) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            ).fetchall()
            return [r["name"] for r in rows]

    def table_schema(self, table: str) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(f"PRAGMA table_info('{table}')").fetchall()
            return [dict(r) for r in rows]

    def fetch_new_messages(
        self, table: str, *, after_rowid: int = 0, limit: int = 100
    ) -> list[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute(
                f"SELECT * FROM '{table}' WHERE rowid > ? ORDER BY rowid ASC LIMIT ?",
                (after_rowid, limit),
            ).fetchall()

    def max_rowid(self, table: str) -> int:
        with self._connect() as conn:
            row = conn.execute(f"SELECT MAX(rowid) as mx FROM '{table}'").fetchone()
            return row["mx"] or 0
