import time

from src.storage.cache import LocalCache


class TestLocalCache:
    def test_is_pushed_initially_false(self, tmp_path):
        cache = LocalCache(tmp_path / "test.db")
        assert cache.is_pushed("record_1") is False

    def test_mark_pushed_then_is_pushed(self, tmp_path):
        cache = LocalCache(tmp_path / "test.db")
        cache.mark_pushed(["record_1", "record_2"])
        assert cache.is_pushed("record_1") is True
        assert cache.is_pushed("record_2") is True
        assert cache.is_pushed("record_3") is False

    def test_mark_pushed_idempotent(self, tmp_path):
        cache = LocalCache(tmp_path / "test.db")
        cache.mark_pushed(["record_1"])
        cache.mark_pushed(["record_1"])  # should not raise
        assert cache.is_pushed("record_1") is True

    def test_retry_queue_empty_initially(self, tmp_path):
        cache = LocalCache(tmp_path / "test.db")
        assert cache.retry_queue_size() == 0

    def test_enqueue_and_pop_retry(self, tmp_path):
        cache = LocalCache(tmp_path / "test.db")
        records = [{"amount": 1.0, "merchant": "test"}]
        cache.enqueue_retry(records, error="timeout")

        assert cache.retry_queue_size() == 1

        batch = cache.pop_retry_batch(limit=10)
        assert len(batch) == 1
        retry_id, payload = batch[0]
        assert payload == records

    def test_pop_retry_increments_attempts(self, tmp_path):
        cache = LocalCache(tmp_path / "test.db")
        cache.enqueue_retry([{"a": 1}])
        cache.pop_retry_batch(limit=10)  # attempt 0 -> 1
        batch = cache.pop_retry_batch(limit=10)  # should still be there, attempt 1 -> 2
        assert len(batch) == 1

    def test_remove_retry(self, tmp_path):
        cache = LocalCache(tmp_path / "test.db")
        cache.enqueue_retry([{"a": 1}])

        batch = cache.pop_retry_batch(limit=10)
        retry_id, _ = batch[0]
        cache.remove_retry(retry_id)

        assert cache.retry_queue_size() == 0

    def test_retry_queue_fifo_order(self, tmp_path):
        cache = LocalCache(tmp_path / "test.db")
        cache.enqueue_retry([{"id": 1}])
        cache.enqueue_retry([{"id": 2}])
        cache.enqueue_retry([{"id": 3}])

        batch = cache.pop_retry_batch(limit=2)
        assert len(batch) == 2
        assert batch[0][1][0]["id"] == 1
        assert batch[1][1][0]["id"] == 2

    def test_retry_queue_size_reflects_remaining(self, tmp_path):
        cache = LocalCache(tmp_path / "test.db")
        cache.enqueue_retry([{"id": 1}])
        cache.enqueue_retry([{"id": 2}])

        batch = cache.pop_retry_batch(limit=1)
        cache.remove_retry(batch[0][0])

        assert cache.retry_queue_size() == 1

    def test_prune_pushed(self, tmp_path):
        cache = LocalCache(tmp_path / "test.db")
        cache.mark_pushed(["old_record"])

        # Directly update the timestamp to be old
        import sqlite3
        old_time = time.time() - 60 * 86400  # 60 days ago
        conn = sqlite3.connect(str(tmp_path / "test.db"))
        conn.execute("UPDATE pushed SET pushed_at = ? WHERE record_id = ?", (old_time, "old_record"))
        conn.commit()
        conn.close()

        cache.prune_pushed(before_days=30)
        assert cache.is_pushed("old_record") is False

    def test_prune_keeps_recent(self, tmp_path):
        cache = LocalCache(tmp_path / "test.db")
        cache.mark_pushed(["recent"])
        cache.prune_pushed(before_days=30)
        assert cache.is_pushed("recent") is True

    def test_creates_db_directory(self, tmp_path):
        db_path = tmp_path / "subdir" / "cache.db"
        cache = LocalCache(db_path)
        assert db_path.parent.exists()
        assert db_path.exists()
        cache.mark_pushed(["x"])
        assert cache.is_pushed("x") is True
