"""Unit tests for MarketDataService — uses mocked yfinance."""

from datetime import date
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from financial_intel.models.market import MarketDataError
from financial_intel.services.market_data import (
    MarketDataService,
    fetch_fundamentals,
    fetch_history,
    fetch_quote,
)


def _mock_ticker(info: dict, history_df: pd.DataFrame | None = None) -> MagicMock:
    ticker = MagicMock()
    ticker.info = info
    ticker.history.return_value = history_df if history_df is not None else pd.DataFrame()
    return ticker


AAPL_INFO = {
    "currentPrice": 195.5,
    "previousClose": 192.3,
    "fiftyTwoWeekHigh": 230.0,
    "fiftyTwoWeekLow": 164.0,
    "volume": 55_000_000,
    "averageVolume": 60_000_000,
    "currency": "USD",
    "longName": "Apple Inc.",
    "sector": "Technology",
    "industry": "Consumer Electronics",
    "marketCap": 3_000_000_000_000,
    "trailingPE": 28.5,
    "forwardPE": 25.0,
    "beta": 1.2,
}


def _make_history_df() -> pd.DataFrame:
    idx = pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03"])
    return pd.DataFrame(
        {
            "Open": [190.0, 191.0, 192.0],
            "High": [192.0, 193.0, 194.0],
            "Low": [189.0, 190.0, 191.0],
            "Close": [191.0, 192.0, 193.0],
            "Volume": [50_000_000, 52_000_000, 48_000_000],
        },
        index=idx,
    )


class TestFetchQuote:
    @patch("financial_intel.services.market_data.yf.Ticker")
    def test_basic_fields(self, mock_ticker_cls: MagicMock) -> None:
        mock_ticker_cls.return_value = _mock_ticker(AAPL_INFO)
        quote = fetch_quote("AAPL")
        assert quote.symbol == "AAPL"
        assert quote.current_price == 195.5
        assert quote.previous_close == 192.3
        assert quote.currency == "USD"

    @patch("financial_intel.services.market_data.yf.Ticker")
    def test_day_change_computed(self, mock_ticker_cls: MagicMock) -> None:
        mock_ticker_cls.return_value = _mock_ticker(AAPL_INFO)
        quote = fetch_quote("AAPL")
        assert quote.day_change is not None
        assert abs(quote.day_change - (195.5 - 192.3)) < 0.01

    @patch("financial_intel.services.market_data.yf.Ticker")
    def test_symbol_normalized_uppercase(self, mock_ticker_cls: MagicMock) -> None:
        mock_ticker_cls.return_value = _mock_ticker(AAPL_INFO)
        quote = fetch_quote("aapl")
        assert quote.symbol == "AAPL"

    @patch("financial_intel.services.market_data.yf.Ticker")
    def test_missing_price_returns_none(self, mock_ticker_cls: MagicMock) -> None:
        mock_ticker_cls.return_value = _mock_ticker({})
        quote = fetch_quote("UNKNOWN")
        assert quote.current_price is None

    @patch("financial_intel.services.market_data.yf.Ticker")
    def test_day_change_none_when_no_close(self, mock_ticker_cls: MagicMock) -> None:
        mock_ticker_cls.return_value = _mock_ticker({"currentPrice": 100.0})
        quote = fetch_quote("TEST")
        assert quote.day_change is None


class TestFetchHistory:
    @patch("financial_intel.services.market_data.yf.Ticker")
    def test_returns_ohlcv_bars(self, mock_ticker_cls: MagicMock) -> None:
        mock_ticker_cls.return_value = _mock_ticker(AAPL_INFO, _make_history_df())
        bars = fetch_history("AAPL", period="3mo")
        assert len(bars) == 3
        assert bars[0].date == date(2024, 1, 1)
        assert bars[0].close == 191.0

    @patch("financial_intel.services.market_data.yf.Ticker")
    def test_empty_history_returns_empty_list(self, mock_ticker_cls: MagicMock) -> None:
        mock_ticker_cls.return_value = _mock_ticker(AAPL_INFO)
        bars = fetch_history("AAPL")
        assert bars == []


class TestFetchFundamentals:
    @patch("financial_intel.services.market_data.yf.Ticker")
    def test_basic_fields(self, mock_ticker_cls: MagicMock) -> None:
        mock_ticker_cls.return_value = _mock_ticker(AAPL_INFO)
        fund = fetch_fundamentals("AAPL")
        assert fund.symbol == "AAPL"
        assert fund.company_name == "Apple Inc."
        assert fund.sector == "Technology"
        assert fund.pe_ratio == 28.5

    @patch("financial_intel.services.market_data.yf.Ticker")
    def test_missing_fields_return_none(self, mock_ticker_cls: MagicMock) -> None:
        mock_ticker_cls.return_value = _mock_ticker({"longName": "Acme Corp"})
        fund = fetch_fundamentals("ACME")
        assert fund.pe_ratio is None
        assert fund.company_name == "Acme Corp"


class TestMarketDataService:
    def _service(self) -> MarketDataService:
        return MarketDataService()

    @patch("financial_intel.services.market_data.yf.Ticker")
    def test_fetch_bundle_success(self, mock_ticker_cls: MagicMock) -> None:
        mock_ticker_cls.return_value = _mock_ticker(AAPL_INFO, _make_history_df())
        bundle = self._service().fetch_bundle(["AAPL"])
        assert "AAPL" in bundle.quotes
        assert "AAPL" in bundle.history
        assert "AAPL" in bundle.fundamentals
        assert bundle.fetch_errors == {}

    @patch("financial_intel.services.market_data.yf.Ticker")
    def test_partial_failure_recorded(self, mock_ticker_cls: MagicMock) -> None:
        def side_effect(symbol: str) -> MagicMock:
            if symbol == "BAD":
                t = MagicMock()
                t.info = {}
                # history raises
                t.history.side_effect = RuntimeError("network error")
                return t
            return _mock_ticker(AAPL_INFO, _make_history_df())

        mock_ticker_cls.side_effect = side_effect
        bundle = self._service().fetch_bundle(["AAPL", "BAD"])
        assert "AAPL" in bundle.quotes

    @patch("financial_intel.services.market_data.yf.Ticker")
    def test_all_symbols_fail_raises_market_data_error(self, mock_ticker_cls: MagicMock) -> None:
        def failing_ticker(symbol: str) -> MagicMock:
            t = MagicMock()
            t.info = None
            t.history.return_value = pd.DataFrame()
            # fetch_quote will raise because info is None → .get fails
            raise RuntimeError("totally broken")

        mock_ticker_cls.side_effect = failing_ticker
        with pytest.raises(MarketDataError):
            self._service().fetch_bundle(["FAKE1", "FAKE2"])

    @patch("financial_intel.services.market_data.yf.Ticker")
    def test_no_history_when_disabled(self, mock_ticker_cls: MagicMock) -> None:
        mock_ticker_cls.return_value = _mock_ticker(AAPL_INFO, _make_history_df())
        bundle = self._service().fetch_bundle(["AAPL"], include_history=False)
        assert bundle.history == {}

    @patch("financial_intel.services.market_data.yf.Ticker")
    def test_no_fundamentals_when_disabled(self, mock_ticker_cls: MagicMock) -> None:
        mock_ticker_cls.return_value = _mock_ticker(AAPL_INFO, _make_history_df())
        bundle = self._service().fetch_bundle(["AAPL"], include_fundamentals=False)
        assert bundle.fundamentals == {}


class TestCachingAndRetries:
    @patch("financial_intel.services.market_data.yf.Ticker")
    def test_info_is_fetched_once_for_quote_and_fundamentals(
        self, mock_ticker_cls: MagicMock
    ) -> None:
        mock_ticker_cls.return_value = _mock_ticker(AAPL_INFO)
        fetch_quote("AAPL")
        fetch_fundamentals("AAPL")
        fetch_quote("aapl")  # case-insensitive key
        assert mock_ticker_cls.call_count == 1

    @patch("financial_intel.services.market_data.yf.Ticker")
    def test_repeat_bundle_requests_hit_cache(self, mock_ticker_cls: MagicMock) -> None:
        mock_ticker_cls.return_value = _mock_ticker(AAPL_INFO, _make_history_df())
        svc = MarketDataService()
        first = svc.fetch_bundle(["AAPL"], period="6mo")
        calls_after_first = mock_ticker_cls.call_count
        second = MarketDataService().fetch_bundle(["AAPL"], period="6mo")  # new instance
        assert mock_ticker_cls.call_count == calls_after_first
        assert second.quotes["AAPL"] == first.quotes["AAPL"]
        assert len(second.history["AAPL"]) == 3

    @patch("financial_intel.services.market_data.yf.Ticker")
    def test_history_cache_is_keyed_by_period(self, mock_ticker_cls: MagicMock) -> None:
        mock_ticker_cls.return_value = _mock_ticker(AAPL_INFO, _make_history_df())
        fetch_history("AAPL", period="1mo")
        fetch_history("AAPL", period="1y")
        assert mock_ticker_cls.return_value.history.call_count == 2
        fetch_history("AAPL", period="1mo")
        assert mock_ticker_cls.return_value.history.call_count == 2

    @patch("financial_intel.services.market_data.yf.Ticker")
    def test_empty_results_are_not_cached(self, mock_ticker_cls: MagicMock) -> None:
        mock_ticker_cls.return_value = _mock_ticker({}, pd.DataFrame())
        fetch_history("ZZZZ")
        fetch_history("ZZZZ")
        assert mock_ticker_cls.return_value.history.call_count == 2

    @patch("financial_intel.services.market_data.yf.Ticker")
    def test_transient_failure_is_retried(self, mock_ticker_cls: MagicMock) -> None:
        good = _mock_ticker(AAPL_INFO)
        mock_ticker_cls.side_effect = [ConnectionError("reset"), ConnectionError("429"), good]
        quote = fetch_quote("AAPL")
        assert quote.current_price == 195.5
        assert mock_ticker_cls.call_count == 3

    @patch("financial_intel.services.market_data.yf.Ticker")
    def test_persistent_failure_raises_after_max_attempts(
        self, mock_ticker_cls: MagicMock
    ) -> None:
        mock_ticker_cls.side_effect = ConnectionError("down")
        with pytest.raises(ConnectionError):
            fetch_quote("AAPL")
        assert mock_ticker_cls.call_count == 3  # default MARKET_DATA_MAX_ATTEMPTS
