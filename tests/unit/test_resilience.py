"""Tests for the TTL cache and retry helpers."""

from __future__ import annotations

import pytest

from financial_intel.services.resilience import TTLCache, retry_call


class _Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class TestTTLCache:
    def test_hit_then_expire(self) -> None:
        clock = _Clock()
        cache: TTLCache[str] = TTLCache(clock=clock)
        cache.set("k", "v", ttl=10)
        assert cache.get("k") == (True, "v")
        clock.now += 10.1
        assert cache.get("k") == (False, None)
        assert len(cache) == 0  # expired entry evicted on access

    def test_miss_for_unknown_key(self) -> None:
        cache: TTLCache[int] = TTLCache()
        assert cache.get("nope") == (False, None)

    def test_zero_ttl_is_not_stored(self) -> None:
        cache: TTLCache[int] = TTLCache()
        cache.set("k", 1, ttl=0)
        assert cache.get("k") == (False, None)

    def test_evicts_least_recently_used_when_full(self) -> None:
        cache: TTLCache[int] = TTLCache(maxsize=2)
        cache.set("a", 1, ttl=60)
        cache.set("b", 2, ttl=60)
        cache.get("a")  # touch a -> b is now the LRU entry
        cache.set("c", 3, ttl=60)
        assert cache.get("b")[0] is False
        assert cache.get("a")[0] is True
        assert cache.get("c")[0] is True

    def test_counts_hits_and_misses(self) -> None:
        cache: TTLCache[int] = TTLCache()
        cache.set("a", 1, ttl=60)
        cache.get("a")
        cache.get("zzz")
        assert (cache.hits, cache.misses) == (1, 1)


class TestRetryCall:
    def test_returns_first_success_without_retrying(self) -> None:
        calls = []
        assert retry_call(lambda: calls.append(1) or "ok", attempts=3) == "ok"
        assert len(calls) == 1

    def test_retries_then_succeeds(self) -> None:
        state = {"n": 0}

        def flaky() -> str:
            state["n"] += 1
            if state["n"] < 3:
                raise ConnectionError("boom")
            return "ok"

        assert retry_call(flaky, attempts=3) == "ok"
        assert state["n"] == 3

    def test_raises_last_error_after_exhausting_attempts(self) -> None:
        state = {"n": 0}

        def always_fails() -> None:
            state["n"] += 1
            raise ConnectionError(f"fail {state['n']}")

        with pytest.raises(ConnectionError, match="fail 3"):
            retry_call(always_fails, attempts=3)
        assert state["n"] == 3

    def test_non_retryable_errors_raise_immediately(self) -> None:
        state = {"n": 0}

        def bad_input() -> None:
            state["n"] += 1
            raise ValueError("bad")

        with pytest.raises(ValueError):
            retry_call(bad_input, attempts=5)
        assert state["n"] == 1

    def test_backoff_grows_exponentially(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from financial_intel.services import resilience

        delays: list[float] = []
        monkeypatch.setattr(resilience, "_sleep", delays.append)
        monkeypatch.setattr(resilience.random, "random", lambda: 0.5)  # jitter factor 1.0

        with pytest.raises(ConnectionError):
            retry_call(lambda: (_ for _ in ()).throw(ConnectionError("x")), attempts=4, backoff=1.0)
        assert delays == [1.0, 2.0, 4.0]

    def test_single_attempt_means_no_retry(self) -> None:
        state = {"n": 0}

        def fail() -> None:
            state["n"] += 1
            raise ConnectionError("x")

        with pytest.raises(ConnectionError):
            retry_call(fail, attempts=1)
        assert state["n"] == 1
