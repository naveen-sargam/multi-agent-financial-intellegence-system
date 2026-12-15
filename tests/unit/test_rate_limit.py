"""Rate limiting on the analyze endpoints."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from financial_intel.api import dependencies
from financial_intel.api.rate_limit import analyze_limit
from financial_intel.config import get_settings
from financial_intel.models.insight import InvestmentInsight


def _pipeline() -> MagicMock:
    pipeline = MagicMock()
    pipeline.invoke.return_value = {
        "insight": InvestmentInsight(symbols=["AAPL"], summary="ok"),
        "errors": [],
    }
    return pipeline


@pytest.fixture
def limited_client(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "3")
    get_settings.cache_clear()
    from financial_intel.main import create_app

    with patch("financial_intel.main.init_dependencies"):
        app = create_app()
        dependencies.override_pipeline(_pipeline())
        with TestClient(app) as client:
            yield client
    get_settings.cache_clear()


def test_limit_string_follows_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "7")
    get_settings.cache_clear()
    assert analyze_limit() == "7/minute"
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "0")
    get_settings.cache_clear()
    assert analyze_limit().endswith("/minute") and int(analyze_limit().split("/")[0]) > 10_000
    get_settings.cache_clear()


def test_requests_over_the_limit_get_429(limited_client: TestClient) -> None:
    for _ in range(3):
        assert limited_client.post("/api/v1/analyze", json={"query": "AAPL price"}).status_code == 200

    resp = limited_client.post("/api/v1/analyze", json={"query": "AAPL price"})
    assert resp.status_code == 429
    assert resp.headers["Retry-After"] == "60"
    body = resp.json()
    assert body["error"] == "Rate limit exceeded"
    assert body["trace_id"]


def test_stream_endpoint_shares_the_limit(limited_client: TestClient) -> None:
    for _ in range(3):
        limited_client.post("/api/v1/analyze", json={"query": "AAPL price"})
    resp = limited_client.post("/api/v1/analyze/stream", json={"query": "AAPL price"})
    assert resp.status_code == 429


def test_health_and_ui_are_not_rate_limited(limited_client: TestClient) -> None:
    for _ in range(10):
        assert limited_client.get("/health").status_code == 200
        assert limited_client.get("/").status_code == 200
