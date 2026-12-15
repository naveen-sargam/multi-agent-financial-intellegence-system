"""Unit tests for the Data Fetcher Agent."""

from unittest.mock import MagicMock

import pytest

from financial_intel.agents.data_fetcher import fetch_market_data
from financial_intel.models.intent import AnalysisType, ParsedIntent, TimeHorizon
from financial_intel.models.market import MarketDataBundle, QuoteSnapshot


def _make_service(bundle: MarketDataBundle) -> MagicMock:
    svc = MagicMock()
    svc.fetch_bundle.return_value = bundle
    return svc


def _intent(analysis_type: AnalysisType, symbols: list[str] = None, horizon: TimeHorizon = TimeHorizon.ONE_YEAR) -> ParsedIntent:
    return ParsedIntent(
        symbols=symbols or ["AAPL"],
        analysis_type=analysis_type,
        time_horizon=horizon,
        raw_query="test query",
    )


def _simple_bundle() -> MarketDataBundle:
    return MarketDataBundle(
        quotes={"AAPL": QuoteSnapshot(symbol="AAPL", current_price=195.5)}
    )


class TestFetchMarketData:
    def test_returns_bundle(self) -> None:
        bundle = _simple_bundle()
        svc = _make_service(bundle)
        result = fetch_market_data(_intent(AnalysisType.PRICE), service=svc)
        assert result is bundle

    def test_price_type_no_history(self) -> None:
        svc = _make_service(_simple_bundle())
        fetch_market_data(_intent(AnalysisType.PRICE), service=svc)
        _, kwargs = svc.fetch_bundle.call_args
        assert kwargs["include_history"] is False

    def test_trend_type_includes_history(self) -> None:
        svc = _make_service(_simple_bundle())
        fetch_market_data(_intent(AnalysisType.TREND), service=svc)
        _, kwargs = svc.fetch_bundle.call_args
        assert kwargs["include_history"] is True

    def test_compare_type_includes_history_and_fundamentals(self) -> None:
        svc = _make_service(_simple_bundle())
        fetch_market_data(_intent(AnalysisType.COMPARE), service=svc)
        _, kwargs = svc.fetch_bundle.call_args
        assert kwargs["include_history"] is True
        assert kwargs["include_fundamentals"] is True

    def test_fundamentals_type_no_history(self) -> None:
        svc = _make_service(_simple_bundle())
        fetch_market_data(_intent(AnalysisType.FUNDAMENTALS_SUMMARY), service=svc)
        _, kwargs = svc.fetch_bundle.call_args
        assert kwargs["include_history"] is False
        assert kwargs["include_fundamentals"] is True

    def test_time_horizon_passed_as_period(self) -> None:
        svc = _make_service(_simple_bundle())
        fetch_market_data(_intent(AnalysisType.PRICE, horizon=TimeHorizon.SIX_MONTHS), service=svc)
        _, kwargs = svc.fetch_bundle.call_args
        assert kwargs["period"] == "6mo"

    def test_symbols_passed_to_service(self) -> None:
        svc = _make_service(_simple_bundle())
        fetch_market_data(_intent(AnalysisType.COMPARE, symbols=["AAPL", "MSFT"]), service=svc)
        _, kwargs = svc.fetch_bundle.call_args
        assert "AAPL" in kwargs["symbols"]
        assert "MSFT" in kwargs["symbols"]
