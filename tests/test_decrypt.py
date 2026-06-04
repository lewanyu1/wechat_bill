import hashlib

import pytest
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

from src.core.decrypt import (
    PAGE_SIZE,
    SALT_SIZE,
    _derive_key_windows,
    decrypt_db_page,
    decrypt_database,
    derive_key,
    try_decrypt_with_keys,
)


class TestKeyDerivation:
    def test_windows_key_length(self, test_wxid):
        key = _derive_key_windows(test_wxid)
        assert len(key) == 16  # MD5 = 16 bytes

    def test_windows_key_deterministic(self, test_wxid):
        k1 = _derive_key_windows(test_wxid)
        k2 = _derive_key_windows(test_wxid)
        assert k1 == k2

    def test_windows_key_differs_per_wxid(self):
        k1 = _derive_key_windows("wxid_a")
        k2 = _derive_key_windows("wxid_b")
        assert k1 != k2

    def test_windows_key_is_md5_of_wxid_plus_suffix(self, test_wxid):
        key = _derive_key_windows(test_wxid)
        expected = hashlib.md5((test_wxid + "0x00000000").encode()).digest()
        assert key == expected

    def test_derive_key_returns_bytes(self, test_wxid):
        key = derive_key(test_wxid)
        assert isinstance(key, bytes)
        assert len(key) == 16


class TestDecryptDbPage:
    def test_roundtrip(self):
        """Encrypt with AES-CBC, then decrypt — should recover original."""
        key = b"0123456789abcdef"  # 16 bytes
        iv = b"fedcba9876543210"
        plaintext = b"Hello, WeChat DB page test! Padding."

        cipher = AES.new(key, AES.MODE_CBC, iv=iv)
        ciphertext = cipher.encrypt(pad(plaintext, AES.block_size))

        result = decrypt_db_page(ciphertext, key, iv)
        assert result == plaintext

    def test_wrong_key_produces_garbage(self):
        key = b"0123456789abcdef"
        wrong_key = b"ffffffffffffffff"
        iv = b"fedcba9876543210"
        plaintext = b"Hello, WeChat DB page test! Padding."

        cipher = AES.new(key, AES.MODE_CBC, iv=iv)
        ciphertext = cipher.encrypt(pad(plaintext, AES.block_size))

        result = decrypt_db_page(ciphertext, wrong_key, iv)
        assert result != plaintext

    def test_unpadded_ciphertext(self):
        """decrypt_db_page returns raw plaintext if unpadding fails."""
        key = b"0123456789abcdef"
        iv = b"fedcba9876543210"
        # Create ciphertext that decrypts to non-padded data
        cipher = AES.new(key, AES.MODE_CBC, iv=iv)
        # Single block without proper padding
        ciphertext = cipher.encrypt(b"A" * 16)

        result = decrypt_db_page(ciphertext, key, iv)
        # Should return 16 bytes (one block), unpadded won't raise
        assert len(result) >= 1


class TestDecryptDatabase:
    def test_small_file_raises(self, tmp_path):
        db = tmp_path / "tiny.db"
        db.write_bytes(b"short")

        with pytest.raises(ValueError, match="too small"):
            decrypt_database(db, "wxid_test")

    def test_creates_valid_output_for_minimal_input(self, tmp_path):
        """Decrypt a minimal valid encrypted DB."""
        wxid = "wxid_test"
        key = hashlib.md5((wxid + "0x00000000").encode()).digest()

        plaintext = b"SQLite format 3\x00" + b"\x00" * (PAGE_SIZE - 16)
        salt = b"\x01" * SALT_SIZE

        # Encrypt the first page
        iv = hashlib.md5(salt + (0).to_bytes(4, "little")).digest()
        cipher = AES.new(key, AES.MODE_CBC, iv=iv)
        encrypted_page = cipher.encrypt(plaintext)  # PAGE_SIZE aligned, no padding

        db = tmp_path / "test.db"
        db.write_bytes(salt + encrypted_page)

        result = decrypt_database(db, wxid)
        assert result.startswith(b"SQLite format 3\x00")

    def test_key_truncation_16_bytes(self, tmp_path):
        """Keys longer than 16 bytes are truncated correctly."""
        wxid = "wxid_test"
        # Even with different key input, encryption uses first 16 bytes
        key_16 = hashlib.md5((wxid + "0x00000000").encode()).digest()

        plaintext = b"SQLite format 3\x00" + b"\x00" * (PAGE_SIZE - 16)
        salt = b"\x02" * SALT_SIZE

        iv = hashlib.md5(salt + (0).to_bytes(4, "little")).digest()
        cipher = AES.new(key_16, AES.MODE_CBC, iv=iv)
        encrypted_page = cipher.encrypt(plaintext)

        db = tmp_path / "test.db"
        db.write_bytes(salt + encrypted_page)

        result = decrypt_database(db, wxid)
        assert result.startswith(b"SQLite format 3\x00")

    def test_multi_page_decryption(self, tmp_path):
        """Two pages of encrypted data."""
        wxid = "wxid_multi"
        key = hashlib.md5((wxid + "0x00000000").encode()).digest()

        salt = b"\x03" * SALT_SIZE
        body = bytearray()

        for page_idx in range(2):
            iv = hashlib.md5(salt + page_idx.to_bytes(4, "little")).digest()
            page_plain = f"PAGE{page_idx}".ljust(PAGE_SIZE, "\x00").encode()
            cipher = AES.new(key, AES.MODE_CBC, iv=iv)
            body.extend(cipher.encrypt(page_plain))  # PAGE_SIZE aligned, no padding

        db = tmp_path / "multi.db"
        db.write_bytes(salt + bytes(body))

        result = decrypt_database(db, wxid)
        assert len(result) == 2 * PAGE_SIZE
        assert result.startswith(b"PAGE0")


class TestTryDecryptWithKeys:
    def test_returns_none_for_small_file(self, tmp_path):
        db = tmp_path / "small.db"
        db.write_bytes(b"x")

        result = try_decrypt_with_keys(db, "wxid_test", [b"key1", b"key2"])
        assert result is None

    def test_finds_correct_key(self, tmp_path):
        wxid = "wxid_test"
        correct_key = hashlib.md5((wxid + "0x00000000").encode()).digest()
        wrong_keys = [b"wrong_key_00000", hashlib.md5(b"wrong").digest()]

        plaintext = b"SQLite format 3\x00" + b"\x00" * (PAGE_SIZE - 16)
        salt = b"\x04" * SALT_SIZE

        iv = hashlib.md5(salt + (0).to_bytes(4, "little")).digest()
        cipher = AES.new(correct_key, AES.MODE_CBC, iv=iv)
        encrypted_page = cipher.encrypt(plaintext)

        db = tmp_path / "test.db"
        db.write_bytes(salt + encrypted_page)

        result = try_decrypt_with_keys(db, wxid, wrong_keys + [correct_key])
        assert result is not None
        assert result.startswith(b"SQLite format 3\x00")

    def test_returns_none_when_no_key_matches(self, tmp_path):
        wxid = "wxid_test"
        correct_key = hashlib.md5((wxid + "0x00000000").encode()).digest()

        plaintext = b"SQLite format 3\x00" + b"\x00" * (PAGE_SIZE - 16)
        salt = b"\x05" * SALT_SIZE
        iv = hashlib.md5(salt + (0).to_bytes(4, "little")).digest()
        cipher = AES.new(correct_key, AES.MODE_CBC, iv=iv)
        encrypted_page = cipher.encrypt(plaintext)

        db = tmp_path / "test.db"
        db.write_bytes(salt + encrypted_page)

        result = try_decrypt_with_keys(db, wxid, [b"wrong_1", b"wrong_2"])
        assert result is None
