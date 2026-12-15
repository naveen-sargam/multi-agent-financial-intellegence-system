"""Market data schemas — output of the Data Fetcher Agent."""

from datetime import date
from typing import Annotated, Optional

from pydantic import BaseModel, Field


class QuoteSnapshot(BaseModel):
    """Current price snapshot for a single ticker."""

    symbol: str
    current_price: Optional[float] = None
    previous_close: Optional[float] = None
    day_change: Optional[float] = None
    day_change_pct: Optional[float] = None
    week_52_high: Optional[float] = None
    week_52_low: Optional[float] = None
    volume: Optional[int] = None
    avg_volume: Optional[int] = None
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
    company_name: Optional[str] = None
    sector: Optional[str] = None
    industry: Optional[str] = None
    market_cap: Optional[float] = None
    pe_ratio: Optional[float] = None
    forward_pe: Optional[float] = None
    price_to_book: Optional[float] = None
    dividend_yield: Optional[float] = None
    beta: Optional[float] = None
    description: Optional[str] = None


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
