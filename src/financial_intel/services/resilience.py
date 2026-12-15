"""Small, dependency-free helpers for talking to flaky upstream APIs.

* `TTLCache` — thread-safe in-memory cache with per-entry expiry and a size cap.
* `retry_call` — retry with exponential backoff + jitter.

yfinance scrapes Yahoo endpoints that throttle and time out intermittently, so
the market data service uses both: cache to avoid repeat calls, retry to ride
out transient failures.
"""

from __future__ import annotations

import logging
import random
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from typing import Generic, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")

# Indirection so tests can disable real sleeping.
_sleep: Callable[[float], None] = time.sleep


class TTLCache(Generic[T]):
    """Thread-safe LRU-ish cache whose entries expire after a TTL.

    Only values passed to `set` are stored; callers decide what is cacheable
    (e.g. never cache empty or failed results).
    """

    def __init__(
        self,
        maxsize: int = 512,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._maxsize = maxsize
        self._clock = clock
        self._data: OrderedDict[object, tuple[float, T]] = OrderedDict()
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0

    def get(self, key: object) -> tuple[bool, T | None]:
        """Return `(hit, value)`. Expired entries are evicted on access."""
        with self._lock:
            entry = self._data.get(key)
            if entry is not None:
                expires_at, value = entry
                if expires_at > self._clock():
                    self._data.move_to_end(key)
                    self.hits += 1
                    return True, value
                del self._data[key]
            self.misses += 1
            return False, None

    def set(self, key: object, value: T, ttl: float) -> None:
        if ttl <= 0:
            return
        with self._lock:
            self._data[key] = (self._clock() + ttl, value)
            self._data.move_to_end(key)
            while len(self._data) > self._maxsize:
                self._data.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
            self.hits = 0
            self.misses = 0

    def __len__(self) -> int:
        with self._lock:
            return len(self._data)


def retry_call(
    fn: Callable[[], T],
    *,
    attempts: int = 3,
    backoff: float = 0.5,
    max_backoff: float = 8.0,
    non_retryable: tuple[type[BaseException], ...] = (ValueError, KeyError, TypeError),
    label: str = "call",
) -> T:
    """Call `fn`, retrying on exceptions with exponential backoff and jitter.

    Exceptions in `non_retryable` (programming / bad-input errors) are raised
    immediately. After the final attempt the last exception is re-raised.
    """
    attempts = max(1, attempts)
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except non_retryable:
            raise
        except Exception as exc:
            if attempt >= attempts:
                logger.warning("%s failed after %d attempts: %s", label, attempts, exc)
                raise
            delay = min(max_backoff, backoff * (2 ** (attempt - 1)))
            delay *= 0.5 + random.random()  # jitter: 50%–150% of the base delay
            logger.info(
                "%s failed (attempt %d/%d): %s — retrying in %.2fs",
                label, attempt, attempts, exc, delay,
            )
            _sleep(delay)
    raise RuntimeError("unreachable")  # pragma: no cover
