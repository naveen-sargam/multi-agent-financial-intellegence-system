"""Market data schemas — output of the Data Fetcher Agent."""

from datetime import date
from typing import Annotated

from pydantic import BaseModel, Field


class QuoteSnapshot(BaseModel):
    """Current price snapshot for a single ticker."""

    symbol: str
    current_price: float | None = None
    previous_close: float | None = None
    day_change: float | None = None
    day_change_pct: float | None = None
    week_52_high: float | None = None
    week_52_low: float | None = None
    volume: int | None = None
    avg_volume: int | None = None
    currency: str = "USD"


class OHLCVBar(BaseModel):
    """Single OHLCV candlestick bar."""

    date: date
    open: float
    high: float
    low: float
    close: float
    volume: int


class FundamentalsData(BaseModel):
    """Key fundamental metrics for a ticker."""

    symbol: str
    company_name: str | None = None
    sector: str | None = None
    industry: str | None = None
    market_cap: float | None = None
    pe_ratio: float | None = None
    forward_pe: float | None = None
    price_to_book: float | None = None
    dividend_yield: float | None = None
    beta: float | None = None
    description: str | None = None


class MarketDataBundle(BaseModel):
    """Aggregated market data for all symbols in the request."""

    quotes: Annotated[
        dict[str, QuoteSnapshot],
        Field(description="Current quote keyed by symbol"),
    ]
    history: Annotated[
        dict[str, list[OHLCVBar]],
        Field(description="OHLCV history keyed by symbol"),
    ] = {}
    fundamentals: Annotated[
        dict[str, FundamentalsData],
        Field(description="Fundamentals keyed by symbol"),
    ] = {}
    fetch_errors: Annotated[
        dict[str, str],
        Field(description="Symbols that failed to fetch, with error messages"),
    ] = {}


class MarketDataError(Exception):
    """Raised when market data cannot be retrieved for all requested symbols."""

    def __init__(self, message: str, errors: dict[str, str]) -> None:
        super().__init__(message)
        self.errors = errors
