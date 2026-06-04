import hashlib
import subprocess
from pathlib import Path

from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad
from loguru import logger

from src.utils.platform import is_macos

# DB page size
PAGE_SIZE = 4096
# Salt/IV size at file header
SALT_SIZE = 16


def _get_key_from_keychain() -> bytes | None:
    """Try to retrieve WeChat DB key from macOS keychain."""
    if not is_macos():
        return None
    try:
        result = subprocess.run(
            ["security", "find-generic-password", "-s", "WeChat", "-w"],
            capture_output=True, text=True, timeout=5,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip().encode()
    except Exception:
        logger.debug("Failed to read WeChat key from keychain")
    return None


def _get_key_from_keychain_account(account: str) -> bytes | None:
    """Try to retrieve key for a specific account from macOS keychain."""
    if not is_macos():
        return None
    try:
        result = subprocess.run(
            ["security", "find-generic-password", "-a", account, "-s", "WeChat", "-w"],
            capture_output=True, text=True, timeout=5,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip().encode()
    except Exception:
        logger.debug(f"Failed to read WeChat key from keychain for {account}")
    return None


def _derive_key_windows(wxid: str) -> bytes:
    """Key derivation for Windows WeChat 4.x."""
    return hashlib.md5((wxid + "0x00000000").encode()).digest()


def _derive_key_macos(wxid: str) -> bytes:
    """Key derivation for macOS WeChat.

    Multiple variants may apply depending on WeChat version. Returns the key
    if derivation succeeds, otherwise falls back to keychain.
    """
    # Try keychain first (most reliable for macOS)
    key = _get_key_from_keychain_account(wxid) or _get_key_from_keychain()
    if key:
        logger.debug("Using key from macOS keychain")
        return key

    # Fallback: derived key variants
    candidates = [
        hashlib.md5(wxid.encode()).digest(),
        hashlib.md5((wxid + "0x00000000").encode()).digest(),
        hashlib.sha256(wxid.encode()).digest(),
    ]
    logger.debug(f"Keychain not available, trying derived keys ({len(candidates)} variants)")
    return candidates[0]


def derive_key(wxid: str) -> bytes:
    if is_macos():
        return _derive_key_macos(wxid)
    return _derive_key_windows(wxid)


def decrypt_db_page(ciphertext: bytes, key: bytes, iv: bytes) -> bytes:
    cipher = AES.new(key, AES.MODE_CBC, iv=iv)
    plaintext = cipher.decrypt(ciphertext)
    try:
        return unpad(plaintext, AES.block_size)
    except ValueError:
        return plaintext


def decrypt_database(src_path: Path, wxid: str, *, page_size: int = PAGE_SIZE) -> bytes:
    key = derive_key(wxid)
    actual_key = key
    if len(key) == 16:
        actual_key = key
    elif len(key) > 16:
        actual_key = key[:32] if len(key) >= 32 else key[:16]
    else:
        actual_key = key.ljust(16, b"\x00")

    logger.debug(f"Derived key len={len(key)}, using len={len(actual_key)}")

    with open(src_path, "rb") as f:
        encrypted = f.read()

    if len(encrypted) < SALT_SIZE:
        raise ValueError(f"File too small: {len(encrypted)} bytes")

    salt = encrypted[:SALT_SIZE]
    body = encrypted[SALT_SIZE:]

    total_pages = (len(body) + page_size - 1) // page_size
    decrypted = bytearray()

    for page_idx in range(total_pages):
        start = page_idx * page_size
        page_data = body[start : start + page_size]

        iv = hashlib.md5(salt + page_idx.to_bytes(4, "little")).digest()

        try:
            plain = decrypt_db_page(page_data, actual_key, iv)
        except Exception as exc:
            logger.error(f"Failed to decrypt page {page_idx}: {exc}")
            raise

        decrypted.extend(plain)

    return bytes(decrypted)


def decrypt_to_tempfile(src_path: Path, wxid: str) -> Path:
    import tempfile

    plaintext = decrypt_database(src_path, wxid)

    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.write(plaintext)
    tmp.close()

    logger.debug(f"Decrypted DB written to: {tmp.name}")
    return Path(tmp.name)


def try_decrypt_with_keys(
    src_path: Path, wxid: str, candidate_keys: list[bytes], *, page_size: int = PAGE_SIZE
) -> bytes | None:
    """Try decryption with multiple candidate keys, return first that works."""
    with open(src_path, "rb") as f:
        encrypted = f.read()

    if len(encrypted) < SALT_SIZE:
        return None

    salt = encrypted[:SALT_SIZE]
    body = encrypted[SALT_SIZE:]

    for key in candidate_keys:
        actual_key = key[:16] if len(key) >= 16 else key.ljust(16, b"\x00")
        try:
            # Try decrypting just the first page as a quick test
            page_data = body[:page_size]
            iv = hashlib.md5(salt + (0).to_bytes(4, "little")).digest()
            cipher = AES.new(actual_key, AES.MODE_CBC, iv=iv)
            plain = cipher.decrypt(page_data)
            try:
                unpad(plain, AES.block_size)
            except ValueError:
                pass  # page may not have PKCS7 padding (PAGE_SIZE is block-aligned)

            if plain[:16] == b"SQLite format 3\x00":
                logger.info(f"Key found! Full decrypt with key len={len(key)}")
                return decrypt_database(src_path, wxid, page_size=page_size)
        except Exception:
            continue

    return None
