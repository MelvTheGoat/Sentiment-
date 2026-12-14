"""A polite HTTP client: rate limited, retries on errors, caches to disk.

Every download is saved under the cache folder. Asking for the same URL
again reads the saved copy instead of hitting the website.
"""

import hashlib
import logging
import threading
import time
from collections.abc import Callable
from pathlib import Path

import httpx

log = logging.getLogger(__name__)

RETRY_STATUS = {429, 500, 502, 503, 504}


class RateLimiter:
    """Allow at most `per_second` calls per second, spread out evenly."""

    def __init__(
        self,
        per_second: float,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.min_interval = 1.0 / per_second
        self._clock = clock
        self._sleep = sleep
        self._next_allowed = 0.0
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            now = self._clock()
            if now < self._next_allowed:
                self._sleep(self._next_allowed - now)
                now = self._next_allowed
            self._next_allowed = now + self.min_interval


class DiskCache:
    """Store response bodies in files named by a hash of the URL."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def path_for(self, url: str) -> Path:
        digest = hashlib.sha256(url.encode()).hexdigest()
        return self.folder / digest[:2] / digest

    def get(self, url: str, max_age_seconds: float | None = None) -> bytes | None:
        path = self.path_for(url)
        if not path.exists():
            return None
        if max_age_seconds is not None and time.time() - path.stat().st_mtime > max_age_seconds:
            return None
        return path.read_bytes()

    def put(self, url: str, body: bytes) -> None:
        path = self.path_for(url)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(body)
        tmp.replace(path)


class HttpClient:
    def __init__(
        self,
        user_agent: str,
        cache_dir: Path,
        requests_per_second: float = 5.0,
        max_retries: int = 4,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not user_agent.strip():
            raise ValueError("A User-Agent is required. Set SEC_USER_AGENT in your .env file.")
        self.cache = DiskCache(cache_dir)
        self.limiter = RateLimiter(requests_per_second, sleep=sleep)
        self.max_retries = max_retries
        self._sleep = sleep
        self._client = httpx.Client(
            headers={"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"},
            timeout=30.0,
            follow_redirects=True,
            transport=transport,
        )

    def get(self, url: str, max_age_seconds: float | None = None, use_cache: bool = True) -> bytes:
        """Return the body of `url`. Use the cached copy if there is a fresh one.

        max_age_seconds=None means a cached copy never expires. Use that for
        files that never change, such as filed SEC documents.
        """
        if use_cache:
            cached = self.cache.get(url, max_age_seconds)
            if cached is not None:
                return cached
        body = self._fetch(url)
        if use_cache:
            self.cache.put(url, body)
        return body

    def get_text(self, url: str, max_age_seconds: float | None = None) -> str:
        return self.get(url, max_age_seconds).decode("utf-8", errors="replace")

    def _fetch(self, url: str) -> bytes:
        for attempt in range(self.max_retries + 1):
            self.limiter.wait()
            try:
                response = self._client.get(url)
            except httpx.TransportError as error:
                if attempt == self.max_retries:
                    raise
                log.warning("Network error on %s (%s), retrying", url, error)
            else:
                if response.status_code not in RETRY_STATUS:
                    response.raise_for_status()
                    return response.content
                if attempt == self.max_retries:
                    response.raise_for_status()
                log.warning("HTTP %s on %s, retrying", response.status_code, url)
            self._sleep(min(2**attempt, 30))
        raise RuntimeError("unreachable")

    def close(self) -> None:
        self._client.close()
