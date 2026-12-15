"""Integration tests that hit the real yfinance API.

Run with: pytest -m integration
Or: RUN_INTEGRATION=1 pytest tests/integration/
These are intentionally excluded from CI to keep it fast.
"""

import os

import pytest

from financial_intel.services.market_data import MarketDataService

pytestmark = pytest.mark.integration

if not os.getenv("RUN_INTEGRATION"):
    pytest.skip("Set RUN_INTEGRATION=1 to run integration tests", allow_module_level=True)


class TestMarketDataServiceIntegration:
    def test_fetch_aapl_bundle(self) -> None:
        service = MarketDataService()
        bundle = service.fetch_bundle(["AAPL"], period="1mo")
        assert "AAPL" in bundle.quotes
        assert bundle.quotes["AAPL"].current_price is not None

    def test_fetch_multiple_symbols(self) -> None:
        service = MarketDataService()
        bundle = service.fetch_bundle(["AAPL", "MSFT"], period="1mo")
        assert len(bundle.quotes) == 2
