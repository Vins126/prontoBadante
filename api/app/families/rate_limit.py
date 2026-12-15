"""Small in-process sliding-window rate limiter for the public family endpoints.

The MVP has no Redis and no rate-limit table in the shared contract, so this is
intentionally process-local. It protects a single API process; a multi-replica
deployment would need a shared limiter at the proxy or in the database.
"""

import threading
import time
from collections import deque


class SlidingWindowRateLimiter:
    """Allow at most ``limit`` attempts per key in each rolling window."""

    def __init__(self, *, limit: int = 10, window_seconds: float = 3600.0) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._attempts: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str, *, now: float | None = None) -> bool:
        """Record an attempt for ``key`` and return whether it is within the limit."""
        current = time.monotonic() if now is None else now
        cutoff = current - self.window_seconds
        with self._lock:
            attempts = self._attempts.setdefault(key, deque())
            while attempts and attempts[0] <= cutoff:
                attempts.popleft()
            if len(attempts) >= self.limit:
                return False
            attempts.append(current)
            if len(self._attempts) > 10_000:
                self._prune_expired(cutoff)
            return True

    def retry_after_seconds(self, key: str, *, now: float | None = None) -> int:
        """Seconds until the oldest attempt for ``key`` leaves the window."""
        current = time.monotonic() if now is None else now
        with self._lock:
            attempts = self._attempts.get(key)
            if not attempts:
                return 0
            return max(1, int(attempts[0] + self.window_seconds - current) + 1)

    def clear(self) -> None:
        """Forget all attempts. Used by tests to isolate cases."""
        with self._lock:
            self._attempts.clear()

    def _prune_expired(self, cutoff: float) -> None:
        expired = [
            key
            for key, attempts in self._attempts.items()
            if not attempts or attempts[-1] <= cutoff
        ]
        for key in expired:
            del self._attempts[key]
