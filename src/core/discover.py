from dataclasses import dataclass
from pathlib import Path

from loguru import logger

from src.utils.platform import is_macos, is_windows, wechat_data_dir


@dataclass
class WechatAccount:
    wxid: str
    data_dir: Path
    msg_db_path: Path
    micro_msg_db_path: Path | None = None

    @property
    def is_valid(self) -> bool:
        return self.msg_db_path.exists()


def _discover_macos(base: Path) -> list[WechatAccount]:
    """macOS: accounts in app_data/wxid_*, DBs in xwechat_files/wxid_*_hash/db_storage/message/."""
    accounts: list[WechatAccount] = []

    app_data = base / "app_data"
    xwechat_files = base / "xwechat_files"

    if not app_data.exists():
        logger.warning("app_data directory not found")
        return []

    # Collect wxid from app_data
    for entry in app_data.iterdir():
        if not entry.is_dir() or not entry.name.startswith("wxid_"):
            continue
        wxid = entry.name

        # Find corresponding xwechat_files directory (wxid_hash)
        msg_db = None
        if xwechat_files.exists():
            for xf in xwechat_files.iterdir():
                if xf.is_dir() and xf.name.startswith(wxid):
                    # Find the newest message DB
                    msg_dir = xf / "db_storage" / "message"
                    if msg_dir.exists():
                        db_files = sorted(
                            [f for f in msg_dir.iterdir() if f.name.startswith("message_") and f.name.endswith(".db") and not f.name.endswith(("-wal", "-shm"))],
                            key=lambda f: f.stat().st_size,
                            reverse=True,
                        )
                        if db_files:
                            msg_db = db_files[0]

        if msg_db:
            accounts.append(WechatAccount(
                wxid=wxid,
                data_dir=entry,
                msg_db_path=msg_db,
            ))
            logger.info(f"Found account: {wxid} -> {msg_db}")

    return accounts


def _discover_windows(base: Path) -> list[WechatAccount]:
    """Windows: ChatMsg.db under wxid_*/Message/."""
    accounts: list[WechatAccount] = []
    candidates: list[Path] = []

    for entry in base.iterdir():
        if entry.is_dir():
            if entry.name.startswith("wxid_"):
                candidates.append(entry)
            else:
                for sub in entry.iterdir():
                    if sub.is_dir() and sub.name.startswith("wxid_"):
                        candidates.append(sub)

    seen: set[str] = set()
    for cand in candidates:
        if cand.name in seen:
            continue
        seen.add(cand.name)

        msg_db = cand / "Message" / "ChatMsg.db"
        micro_db = cand / "MicroMsg.db"

        account = WechatAccount(
            wxid=cand.name,
            data_dir=cand,
            msg_db_path=msg_db,
            micro_msg_db_path=micro_db if micro_db.exists() else None,
        )

        if account.is_valid:
            logger.info(f"Found account: {account.wxid} -> {account.msg_db_path}")
            accounts.append(account)
        else:
            logger.debug(f"Skipping {cand.name}: no ChatMsg.db found")

    return accounts


def discover_accounts() -> list[WechatAccount]:
    base = wechat_data_dir()
    if base is None:
        logger.warning("WeChat data directory not found")
        return []

    logger.info(f"Scanning WeChat data directory: {base}")

    if is_macos():
        accounts = _discover_macos(base)
    elif is_windows():
        accounts = _discover_windows(base)
    else:
        accounts = []

    logger.info(f"Discovered {len(accounts)} account(s)")
    return accounts
