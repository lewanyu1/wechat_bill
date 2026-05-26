import threading
from collections.abc import Callable
from pathlib import Path

from loguru import logger
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer


class WechatDbEventHandler(FileSystemEventHandler):
    def __init__(self, callback: Callable[[], None]) -> None:
        super().__init__()
        self._callback = callback

    def on_modified(self, event) -> None:
        if event.is_directory:
            return
        path = Path(event.src_path)
        if path.name in ("ChatMsg.db", "MicroMsg.db"):
            logger.debug(f"File modified: {path.name}")
            self._callback()


class FileMonitor:
    def __init__(self, db_path: Path, on_change: Callable[[], None]) -> None:
        self._db_path = db_path
        self._watch_dir = db_path.parent
        self._observer = Observer()
        self._handler = WechatDbEventHandler(on_change)
        self._running = False

    def start(self) -> None:
        self._observer.schedule(self._handler, str(self._watch_dir), recursive=False)
        self._observer.start()
        self._running = True
        logger.info(f"File monitor started on {self._watch_dir}")

    def stop(self) -> None:
        self._observer.stop()
        self._observer.join(timeout=5)
        self._running = False
        logger.info("File monitor stopped")
