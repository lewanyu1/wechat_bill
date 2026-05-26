import time
from collections.abc import Callable

import httpx
from loguru import logger

from src.storage.config import settings


class PushError(Exception):
    pass


class RetryExhaustedError(PushError):
    pass


class Pusher:
    def __init__(
        self,
        *,
        api_url: str | None = None,
        api_key: str | None = None,
        on_failure: Callable[[list[dict], str], None] | None = None,
    ) -> None:
        self._api_url = api_url or settings.api_url
        self._api_key = api_key or settings.api_key
        self._on_failure = on_failure
        self._client = httpx.Client(timeout=30.0)
        self._buffer: list[dict] = []
        self._last_flush = time.monotonic()

    def enqueue(self, records: list[dict]) -> None:
        self._buffer.extend(records)
        if len(self._buffer) >= settings.batch_size or _window_expired(self._last_flush):
            self.flush()

    def flush(self) -> None:
        if not self._buffer:
            return
        batch = self._buffer[:settings.batch_size]
        self._buffer = self._buffer[settings.batch_size:]

        try:
            self._push_with_retry(batch)
            self._last_flush = time.monotonic()
        except RetryExhaustedError:
            if self._on_failure:
                self._on_failure(batch, "retry exhausted")
            self._buffer = batch + self._buffer
        except PushError as exc:
            if self._on_failure:
                self._on_failure(batch, str(exc))
            self._buffer = batch + self._buffer

    def _push_with_retry(self, batch: list[dict]) -> None:
        delay = settings.retry_base_delay
        attempt = 0

        while attempt < settings.retry_max_attempts:
            attempt += 1
            try:
                resp = self._client.post(
                    self._api_url,
                    json={"transactions": batch},
                    headers=self._auth_headers(),
                )
                resp.raise_for_status()
                logger.info(f"Pushed {len(batch)} records (attempt {attempt})")
                return
            except httpx.HTTPStatusError as exc:
                if 400 <= exc.response.status_code < 500:
                    logger.error(f"Client error {exc.response.status_code}, not retrying")
                    raise PushError(str(exc)) from exc
                logger.warning(f"Push attempt {attempt} failed: {exc}")
            except httpx.RequestError as exc:
                logger.warning(f"Push attempt {attempt} network error: {exc}")

            if attempt < settings.retry_max_attempts:
                time.sleep(min(delay, settings.retry_max_delay))
                delay *= 2

        raise RetryExhaustedError(f"Failed after {settings.retry_max_attempts} attempts")

    def _auth_headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    def close(self) -> None:
        self.flush()
        self._client.close()


def _window_expired(last_flush: float) -> bool:
    return (time.monotonic() - last_flush) >= settings.batch_window
