from src.storage.config import Settings, settings as global_settings


class TestSettings:
    def test_defaults(self, clean_env):
        s = Settings()
        assert s.api_url == "http://localhost:8080/api/ingest/wechat-pay"
        assert s.api_key == ""
        assert s.poll_interval == 15
        assert s.batch_size == 5
        assert s.batch_window == 30
        assert s.retry_max_attempts == 5
        assert s.retry_base_delay == 1.0
        assert s.retry_max_delay == 30.0

    def test_cache_path(self, clean_env):
        s = Settings()
        assert s.cache_path.name == "cache.db"
        assert ".wechat-collector" in str(s.cache_path)

    def test_env_override(self, clean_env, monkeypatch):
        monkeypatch.setenv("WECHAT_COLLECTOR_API_URL", "https://example.com/api")
        monkeypatch.setenv("WECHAT_COLLECTOR_API_KEY", "test-key-123")
        monkeypatch.setenv("WECHAT_COLLECTOR_POLL_INTERVAL", "60")
        monkeypatch.setenv("WECHAT_COLLECTOR_BATCH_SIZE", "10")

        s = Settings()
        assert s.api_url == "https://example.com/api"
        assert s.api_key == "test-key-123"
        assert s.poll_interval == 60
        assert s.batch_size == 10

    def test_env_prefix_isolation(self, clean_env, monkeypatch):
        """Env vars without prefix should not affect settings."""
        monkeypatch.setenv("API_URL", "https://evil.com")
        s = Settings()
        assert s.api_url == "http://localhost:8080/api/ingest/wechat-pay"

    def test_global_instance(self):
        assert global_settings.poll_interval == 15
