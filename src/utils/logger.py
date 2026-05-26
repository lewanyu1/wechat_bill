import sys
from pathlib import Path

from loguru import logger


LOG_DIR = Path.home() / ".wechat-collector" / "logs"


def setup_logger(*, level: str = "INFO", rotation: str = "10 MB", retention: str = "7 days") -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    logger.remove()

    logger.add(
        sys.stderr,
        level=level,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> — <level>{message}</level>",
        colorize=True,
    )

    logger.add(
        LOG_DIR / "collector_{time:YYYY-MM-DD}.log",
        level="DEBUG",
        format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | {process}:{thread} | {name}:{function}:{line} — {message}",
        rotation=rotation,
        retention=retention,
        encoding="utf-8",
    )

    logger.info(f"Log directory: {LOG_DIR}")
