import multiprocessing
import signal
import sys
import threading
import time
from typing import Any

from loguru import logger

from src.core.discover import discover_accounts
from src.core.health import HealthStatus, run_health_check
from src.core.parser import parse_payment_message
from src.storage.cache import LocalCache
from src.storage.config import settings
from src.sync.engine import SyncEngine
from src.sync.monitor import FileMonitor
from src.sync.pusher import Pusher
from src.ui.tray_icon import SystemTray, TrayStatus


class App:
    def __init__(self) -> None:
        self._stop_event = multiprocessing.Event()
        self._cache = LocalCache()
        self._tray = SystemTray(
            on_sync_trigger=self._manual_sync,
            on_quit=self._shutdown,
        )
        self._pusher = Pusher(
            on_failure=self._on_push_failure,
        )
        self._engines: list[SyncEngine] = []
        self._monitors: list[FileMonitor] = []
        self._processes: list[multiprocessing.Process] = []

    def start(self) -> None:
        logger.info("Starting WeChat Collector...")

        accounts = discover_accounts()
        if not accounts:
            logger.warning("No WeChat accounts found")
            self._tray.status = TrayStatus.WECHAT_NOT_RUNNING

        for account in accounts:
            engine = SyncEngine(account, on_new_records=self._on_new_records)
            self._engines.append(engine)

            monitor = FileMonitor(account.msg_db_path, on_change=lambda: engine.scan())
            monitor.start()
            self._monitors.append(monitor)

            engine.start_polling(stop_event=self._stop_event)

        self._tray.run_in_thread()

        if accounts:
            self._tray.status = TrayStatus.OK
        health = run_health_check()
        self._update_tray_from_health(health)

        self._start_health_checker()
        self._start_retry_worker()

        logger.info(f"App started with {len(accounts)} account(s)")
        self._tray.update_sync_count(self._cache.retry_queue_size())

    def _on_new_records(self, records: list[dict]) -> None:
        parsed = []
        for rec in records:
            content = rec.get("content") or rec.get("message") or ""
            chatroom = rec.get("chatroom_id") or rec.get("talker_id") or ""
            payment = parse_payment_message(str(content), str(chatroom))
            if payment:
                rid = payment.trade_no or str(hash(payment.raw_content))
                if not self._cache.is_pushed(rid):
                    parsed.append({
                        "amount_yuan": payment.amount_yuan,
                        "merchant": payment.merchant,
                        "trade_time": payment.trade_time,
                        "trade_no": payment.trade_no,
                        "payment_method": payment.payment_method,
                        "remark": payment.remark,
                        "record_id": rid,
                    })

        if parsed:
            self._pusher.enqueue(parsed)
            self._cache.mark_pushed([p["record_id"] for p in parsed])
            self._cache.prune_pushed()
            self._tray.update_sync_count(self._tray.sync_count + len(parsed))

    def _on_push_failure(self, batch: list[dict], error: str) -> None:
        self._cache.enqueue_retry(batch, error)
        self._tray.status = TrayStatus.ERROR
        logger.warning(f"Push failed, enqueued {len(batch)} for retry: {error}")

    def _manual_sync(self) -> None:
        logger.info("Manual sync triggered")
        for engine in self._engines:
            records = engine.scan()
            if records:
                self._on_new_records(records)

    def _start_health_checker(self) -> None:
        def _loop() -> None:
            while not self._stop_event.is_set():
                health = run_health_check()
                self._update_tray_from_health(health)
                self._stop_event.wait(timeout=30)

        t = threading.Thread(target=_loop, name="health-checker", daemon=True)
        t.start()

    def _start_retry_worker(self) -> None:
        def _loop() -> None:
            while not self._stop_event.is_set():
                items = self._cache.pop_retry_batch(limit=10)
                for rid, batch in items:
                    try:
                        self._pusher._push_with_retry(batch)
                        self._cache.remove_retry(rid)
                    except Exception:
                        pass
                self._stop_event.wait(timeout=60)

        t = threading.Thread(target=_loop, name="retry-worker", daemon=True)
        t.start()

    def _update_tray_from_health(self, health: HealthStatus) -> None:
        if not health.wechat_running:
            self._tray.status = TrayStatus.WECHAT_NOT_RUNNING
        elif not health.network_ok:
            self._tray.status = TrayStatus.ERROR
        else:
            self._tray.status = TrayStatus.OK

    def _shutdown(self) -> None:
        logger.info("Shutting down from tray...")
        self.stop()
        sys.exit(0)

    def stop(self) -> None:
        logger.info("Stopping...")
        self._stop_event.set()

        for monitor in self._monitors:
            monitor.stop()
        for engine in self._engines:
            engine.stop()
        self._pusher.close()
        self._tray.stop()

        self._monitors.clear()
        self._engines.clear()

        logger.info("App stopped")


def main() -> None:
    from src.utils.logger import setup_logger
    setup_logger()
    logger.info(f"data_dir={settings.data_dir}, api_url={settings.api_url}")

    app = App()

    def _handle_signal(signum: int, _frame: Any) -> None:
        logger.info(f"Received signal {signum}")
        app.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    try:
        app.start()
    except KeyboardInterrupt:
        app.stop()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
