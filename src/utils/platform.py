import os
import sys
from pathlib import Path


def is_windows() -> bool:
    return sys.platform == "win32"


def is_macos() -> bool:
    return sys.platform == "darwin"


def wechat_data_dir() -> Path | None:
    # Manual override via env var
    manual = os.environ.get("WECHAT_DATA_DIR", "")
    if manual:
        p = Path(manual)
        if p.exists():
            return p

    if is_windows():
        candidates = [
            Path(os.environ.get("USERPROFILE", "")) / "Documents" / "WeChat Files",
        ]
    elif is_macos():
        home = Path.home()
        candidates = [
            # App Store / newer sandboxed version
            home / "Library" / "Containers" / "com.tencent.xinWeChat" / "Data" / "Documents",
            # Older sandboxed version
            home / "Library" / "Containers" / "com.tencent.xinWeChat" / "Data" / "Library" / "Application Support" / "com.tencent.xinWeChat",
            # Direct download version
            home / "Library" / "Application Support" / "com.tencent.xinWeChat",
            # Older / alternative naming
            home / "Library" / "Application Support" / "微信",
        ]
    else:
        return None

    for base in candidates:
        if base.exists():
            return base

    return None


def wechat_version_dir() -> str | None:
    base = wechat_data_dir()
    if base is None:
        return None

    data_dir = base / "Data" if is_macos() else base
    if not data_dir.exists():
        # Check if base itself has account subdirs (direct download layout)
        return None

    versions = sorted([d for d in data_dir.iterdir() if d.is_dir()], reverse=True)
    for v in versions:
        if v.name.startswith("wxid_"):
            continue
        return v.name
    return None
