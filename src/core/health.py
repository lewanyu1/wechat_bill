import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import httpx
from loguru import logger

from src.storage.config import settings


@dataclass
class HealthStatus:
    wechat_running: bool = False
    db_readable: bool = False
    network_ok: bool = False
    detail: str = ""

    @property
    def is_healthy(self) -> bool:
        return self.wechat_running and self.db_readable and self.network_ok


def check_wechat_process() -> bool:
    try:
        if sys.platform == "win32":
            result = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq WeChat.exe"],
                capture_output=True, text=True, timeout=5,
            )
            return "WeChat.exe" in result.stdout
        else:
            result = subprocess.run(
                ["pgrep", "-l", "WeChat"],
                capture_output=True, text=True, timeout=5,
            )
            return result.returncode == 0
    except Exception:
        logger.debug("Failed to check WeChat process")
        return False


def check_db_readable(db_path: Path) -> bool:
    try:
        return db_path.exists() and db_path.stat().st_size > 0
    except OSError:
        return False


def check_network() -> bool:
    try:
        import httpx
        resp = httpx.head(settings.api_url, timeout=5.0)
        return resp.status_code < 500
    except Exception:
        return False


def run_health_check(db_path: Path | None = None) -> HealthStatus:
    status = HealthStatus()

    status.wechat_running = check_wechat_process()
    if db_path:
        status.db_readable = check_db_readable(db_path)
    status.network_ok = check_network()

    parts = []
    if status.wechat_running:
        parts.append("WeChat: running")
    else:
        parts.append("WeChat: NOT running")
    if status.db_readable:
        parts.append("DB: ok")
    else:
        parts.append("DB: not found")
    if status.network_ok:
        parts.append("Network: ok")
    else:
        parts.append("Network: unreachable")
    status.detail = " | ".join(parts)

    logger.info(f"Health check: {status.detail}")
    return status
