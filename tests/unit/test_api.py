"""Unit tests for the FastAPI analyze endpoints.

The pipeline singleton is replaced with a mock so no LLM or market calls occur.
"""

from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from financial_intel.api import dependencies
from financial_intel.models.insight import InsightConfidence, InvestmentInsight
from financial_intel.models.intent import AnalysisType, ParsedIntent, TimeHorizon
from financial_intel.models.market import MarketDataBundle, QuoteSnapshot


def _make_pipeline(result: dict) -> MagicMock:
    pipeline = MagicMock()
    pipeline.invoke.return_value = result
    return pipeline


def _full_result() -> dict:
    return {
        "intent": ParsedIntent(
            symbols=["AAPL"],
            analysis_type=AnalysisType.PRICE,
            time_horizon=TimeHorizon.ONE_YEAR,
            raw_query="AAPL price",
        ),
        "market_data": MarketDataBundle(
            quotes={"AAPL": QuoteSnapshot(symbol="AAPL", current_price=195.5)}
        ),
        "insight": InvestmentInsight(
            symbols=["AAPL"],
            summary="Apple is trading at $195.50.",
            confidence=InsightConfidence.HIGH,
        ),
        "errors": [],
    }


def _clarification_result() -> dict:
    return {
        "intent": ParsedIntent(
            symbols=[],
            analysis_type=AnalysisType.PRICE,
            time_horizon=TimeHorizon.ONE_YEAR,
            clarification_needed=True,
            clarification_message="Which stock would you like to analyze?",
            confidence=0.1,
            raw_query="invest?",
        ),
        "clarification_message": "Which stock would you like to analyze?",
        "errors": [],
    }


@pytest.fixture
def client() -> TestClient:
    """Create a TestClient with the pipeline dependency overridden.

    `init_dependencies` is patched to a no-op so tests run without real LLM credentials.
    """
    from unittest.mock import patch

    from financial_intel.main import create_app

    with patch("financial_intel.main.init_dependencies"):
        application = create_app()
        dependencies.override_pipeline(_make_pipeline(_full_result()))
        with TestClient(application, raise_server_exceptions=True) as c:
            yield c


class TestHealthEndpoint:
    def test_health_ok(self, client: TestClient) -> None:
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"


class TestAnalyzeEndpoint:
    def test_returns_200_with_insight(self, client: TestClient) -> None:
        dependencies.override_pipeline(_make_pipeline(_full_result()))
        resp = client.post("/api/v1/analyze", json={"query": "What is AAPL price?"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["insight"] is not None
        assert body["trace_id"] is not None
        assert body["latency_ms"] >= 0

    def test_clarification_response(self, client: TestClient) -> None:
        dependencies.override_pipeline(_make_pipeline(_clarification_result()))
        resp = client.post("/api/v1/analyze", json={"query": "invest?"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["clarification_message"] is not None
        assert body["insight"] is None

    def test_request_id_header_echoed(self, client: TestClient) -> None:
        dependencies.override_pipeline(_make_pipeline(_full_result()))
        resp = client.post(
            "/api/v1/analyze",
            json={"query": "AAPL price"},
            headers={"X-Request-ID": "test-trace-123"},
        )
        assert resp.headers.get("X-Request-ID") == "test-trace-123"

    def test_short_query_rejected(self, client: TestClient) -> None:
        resp = client.post("/api/v1/analyze", json={"query": "ab"})
        assert resp.status_code == 422

    def test_missing_query_rejected(self, client: TestClient) -> None:
        resp = client.post("/api/v1/analyze", json={})
        assert resp.status_code == 422
