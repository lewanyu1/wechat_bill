import threading
import time
from collections.abc import Callable

from loguru import logger

from src.core.discover import WechatAccount
from src.core.decrypt import decrypt_to_tempfile
from src.core.reader import MessageReader
from src.storage.config import settings


class SyncEngine:
    """Incremental sync engine with rowid-based cursor management."""

    def __init__(
        self,
        account: WechatAccount,
        on_new_records: Callable[[list[dict]], None] | None = None,
    ) -> None:
        self._account = account
        self._on_new_records = on_new_records
        self._cursor: int = 0
        self._running = False
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    @property
    def cursor(self) -> int:
        return self._cursor

    def scan(self) -> list[dict]:
        """Scan for new messages since last cursor position."""
        tmp = decrypt_to_tempfile(self._account.msg_db_path, self._account.wxid)
        try:
            reader = MessageReader(tmp)
            tables = reader.table_names()
            logger.debug(f"Tables in ChatMsg.db: {tables}")

            all_new: list[dict] = []
            for table in tables:
                rows = reader.fetch_new_messages(table, after_rowid=self._cursor, limit=settings.batch_size)
                if rows:
                    all_new.extend(dict(r) for r in rows)

            if all_new:
                max_r = max(r.get("rowid", 0) for r in all_new if isinstance(r.get("rowid"), int))
                with self._lock:
                    if max_r > self._cursor:
                        self._cursor = max_r
                logger.info(f"Scanned {len(all_new)} new records, cursor -> {self._cursor}")

            return all_new
        finally:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass

    def start_polling(self, stop_event: threading.Event) -> None:
        self._running = True

        def _loop() -> None:
            logger.info(f"Polling started for {self._account.wxid}, interval={settings.poll_interval}s")
            while self._running and not stop_event.is_set():
                try:
                    records = self.scan()
                    if records and self._on_new_records:
                        self._on_new_records(records)
                except Exception:
                    logger.exception("Scan error")

                stop_event.wait(timeout=settings.poll_interval)

        self._thread = threading.Thread(target=_loop, name=f"sync-{self._account.wxid}", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)

    def full_scan(
        self, start_time: str | None = None, end_time: str | None = None
    ) -> list[dict]:
        """Historical backfill scan for a time range."""
        logger.info(f"Full scan: {start_time} ~ {end_time}")
        tmp = decrypt_to_tempfile(self._account.msg_db_path, self._account.wxid)
        try:
            reader = MessageReader(tmp)
            tables = reader.table_names()
            all_records: list[dict] = []
            for table in tables:
                rows = reader.fetch_new_messages(table, after_rowid=0, limit=10_000)
                all_records.extend(dict(r) for r in rows)
            return all_records
        finally:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
