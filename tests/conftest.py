"""Shared pytest fixtures."""

from datetime import date

import pytest

from financial_intel.api.rate_limit import limiter
from financial_intel.models.intent import AnalysisType, ParsedIntent, TimeHorizon
from financial_intel.models.market import (
    FundamentalsData,
    MarketDataBundle,
    OHLCVBar,
    QuoteSnapshot,
)
from financial_intel.models.insight import InvestmentInsight, InsightConfidence
from financial_intel.services import resilience
from financial_intel.services.market_data import clear_market_data_cache


@pytest.fixture(autouse=True)
def _isolate_global_state(monkeypatch: pytest.MonkeyPatch):
    """Keep process-wide caches / limiter counters from leaking between tests."""
    clear_market_data_cache()
    limiter.reset()
    monkeypatch.setattr(resilience, "_sleep", lambda _s: None)  # no real backoff waits
    yield
    clear_market_data_cache()
    limiter.reset()


@pytest.fixture
def sample_intent() -> ParsedIntent:
    return ParsedIntent(
        symbols=["AAPL"],
        analysis_type=AnalysisType.PRICE,
        time_horizon=TimeHorizon.ONE_YEAR,
        raw_query="What is the current price of Apple?",
    )


@pytest.fixture
def compare_intent() -> ParsedIntent:
    return ParsedIntent(
        symbols=["AAPL", "MSFT"],
        analysis_type=AnalysisType.COMPARE,
        time_horizon=TimeHorizon.SIX_MONTHS,
        raw_query="Compare AAPL and MSFT over the last 6 months",
    )


@pytest.fixture
def ambiguous_intent() -> ParsedIntent:
    return ParsedIntent(
        symbols=[],
        analysis_type=AnalysisType.PRICE,
        time_horizon=TimeHorizon.ONE_YEAR,
        clarification_needed=True,
        clarification_message="Could you specify which stock you'd like to analyze?",
        confidence=0.2,
        raw_query="Should I invest?",
    )


@pytest.fixture
def sample_quote() -> QuoteSnapshot:
    return QuoteSnapshot(
        symbol="AAPL",
        current_price=195.50,
        previous_close=192.30,
        day_change=3.20,
        day_change_pct=1.66,
        week_52_high=230.00,
        week_52_low=164.00,
        volume=55_000_000,
        avg_volume=60_000_000,
        currency="USD",
    )


@pytest.fixture
def sample_ohlcv() -> list[OHLCVBar]:
    return [
        OHLCVBar(date=date(2024, 1, i + 1), open=190.0 + i, high=192.0 + i, low=189.0 + i, close=191.0 + i, volume=50_000_000)
        for i in range(5)
    ]


@pytest.fixture
def sample_fundamentals() -> FundamentalsData:
    return FundamentalsData(
        symbol="AAPL",
        company_name="Apple Inc.",
        sector="Technology",
        industry="Consumer Electronics",
        market_cap=3_000_000_000_000,
        pe_ratio=28.5,
        forward_pe=25.0,
        beta=1.2,
    )


@pytest.fixture
def sample_bundle(sample_quote: QuoteSnapshot, sample_ohlcv: list[OHLCVBar], sample_fundamentals: FundamentalsData) -> MarketDataBundle:
    return MarketDataBundle(
        quotes={"AAPL": sample_quote},
        history={"AAPL": sample_ohlcv},
        fundamentals={"AAPL": sample_fundamentals},
    )


@pytest.fixture
def sample_insight() -> InvestmentInsight:
    return InvestmentInsight(
        symbols=["AAPL"],
        summary="Apple Inc. is trading at $195.50, up 1.66% today.",
        key_metrics=[],
        bull_case=["Strong services revenue growth"],
        bear_case=["High valuation relative to peers"],
        risks=["Slowing iPhone upgrade cycles"],
        confidence=InsightConfidence.MEDIUM,
    )
