"""Deterministic market data service backed by yfinance.

This layer is intentionally NOT an LLM agent — numbers must come from a
deterministic source to prevent hallucinated prices.
"""

from __future__ import annotations

import logging
from typing import Optional

import yfinance as yf

from financial_intel.models.market import (
    FundamentalsData,
    MarketDataBundle,
    MarketDataError,
    OHLCVBar,
    QuoteSnapshot,
)

logger = logging.getLogger(__name__)

# yfinance info keys mapped to our schema
_INFO_MAP = {
    "currentPrice": "current_price",
    "previousClose": "previous_close",
    "fiftyTwoWeekHigh": "week_52_high",
    "fiftyTwoWeekLow": "week_52_low",
    "volume": "volume",
    "averageVolume": "avg_volume",
    "currency": "currency",
}

_FUND_MAP = {
    "longName": "company_name",
    "sector": "sector",
    "industry": "industry",
    "marketCap": "market_cap",
    "trailingPE": "pe_ratio",
    "forwardPE": "forward_pe",
    "priceToBook": "price_to_book",
    "dividendYield": "dividend_yield",
    "beta": "beta",
    "longBusinessSummary": "description",
}


def _safe_float(value: object) -> Optional[float]:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _safe_int(value: object) -> Optional[int]:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def fetch_quote(symbol: str) -> QuoteSnapshot:
    """Fetch the latest quote for a single symbol."""
    ticker = yf.Ticker(symbol)
    info = ticker.info or {}

    day_change: Optional[float] = None
    day_change_pct: Optional[float] = None
    current = _safe_float(info.get("currentPrice") or info.get("regularMarketPrice"))
    prev = _safe_float(info.get("previousClose") or info.get("regularMarketPreviousClose"))
    if current is not None and prev is not None and prev != 0:
        day_change = round(current - prev, 4)
        day_change_pct = round((day_change / prev) * 100, 4)

    return QuoteSnapshot(
        symbol=symbol.upper(),
        current_price=current,
        previous_close=prev,
        day_change=day_change,
        day_change_pct=day_change_pct,
        week_52_high=_safe_float(info.get("fiftyTwoWeekHigh")),
        week_52_low=_safe_float(info.get("fiftyTwoWeekLow")),
        volume=_safe_int(info.get("volume") or info.get("regularMarketVolume")),
        avg_volume=_safe_int(info.get("averageVolume")),
        currency=str(info.get("currency", "USD")),
    )


def fetch_history(symbol: str, period: str = "1y") -> list[OHLCVBar]:
    """Fetch OHLCV history for a symbol over the given period."""
    ticker = yf.Ticker(symbol)
    df = ticker.history(period=period, auto_adjust=True)
    if df.empty:
        return []

    bars: list[OHLCVBar] = []
    for ts, row in df.iterrows():
        try:
            bars.append(
                OHLCVBar(
                    date=ts.date(),  # type: ignore[union-attr]
                    open=float(row["Open"]),
                    high=float(row["High"]),
                    low=float(row["Low"]),
                    close=float(row["Close"]),
                    volume=int(row["Volume"]),
                )
            )
        except (KeyError, TypeError, ValueError):
            continue
    return bars


def fetch_fundamentals(symbol: str) -> FundamentalsData:
    """Fetch fundamental data for a symbol."""
    ticker = yf.Ticker(symbol)
    info = ticker.info or {}

    kwargs: dict[str, object] = {"symbol": symbol.upper()}
    for yf_key, schema_key in _FUND_MAP.items():
        raw = info.get(yf_key)
        if raw is not None:
            if schema_key in ("market_cap", "pe_ratio", "forward_pe", "price_to_book", "dividend_yield", "beta"):
                kwargs[schema_key] = _safe_float(raw)
            else:
                kwargs[schema_key] = str(raw)
    return FundamentalsData(**kwargs)


class MarketDataService:
    """High-level service for fetching all data needed by the pipeline.

    Keeps yfinance calls in one place so the interface can be swapped
    (e.g. Polygon, Finnhub) without touching agent code.
    """

    def fetch_bundle(
        self,
        symbols: list[str],
        period: str = "1y",
        include_history: bool = True,
        include_fundamentals: bool = True,
    ) -> MarketDataBundle:
        """Fetch quotes, optional history, and optional fundamentals for all symbols.

        Partial failures are recorded in `bundle.fetch_errors`; a
        `MarketDataError` is raised only if **every** symbol fails.
        """
        quotes: dict[str, QuoteSnapshot] = {}
        history: dict[str, list[OHLCVBar]] = {}
        fundamentals: dict[str, FundamentalsData] = {}
        errors: dict[str, str] = {}

        for symbol in symbols:
            sym = symbol.upper()
            try:
                quotes[sym] = fetch_quote(sym)
            except Exception as exc:
                logger.warning("Failed to fetch quote for %s: %s", sym, exc)
                errors[sym] = str(exc)
                continue

            if include_history:
                try:
                    history[sym] = fetch_history(sym, period=period)
                except Exception as exc:
                    logger.warning("Failed to fetch history for %s: %s", sym, exc)
                    errors.setdefault(sym, str(exc))

            if include_fundamentals:
                try:
                    fundamentals[sym] = fetch_fundamentals(sym)
                except Exception as exc:
                    logger.warning("Failed to fetch fundamentals for %s: %s", sym, exc)

        if not quotes and symbols:
            raise MarketDataError(
                f"Could not fetch data for any of the requested symbols: {symbols}",
                errors=errors,
            )

        return MarketDataBundle(
            quotes=quotes,
            history=history,
            fundamentals=fundamentals,
            fetch_errors=errors,
        )
