"""Data Fetcher Agent.

This agent is a thin wrapper around the deterministic `MarketDataService`.
It is intentionally NOT an LLM call — financial figures must come from a
real data source to prevent hallucination.
"""

from __future__ import annotations

import logging

from financial_intel.models.intent import AnalysisType, ParsedIntent
from financial_intel.models.market import MarketDataBundle
from financial_intel.services.market_data import MarketDataService

logger = logging.getLogger(__name__)

# Analysis types that benefit from OHLCV history
_HISTORY_TYPES = {AnalysisType.TREND, AnalysisType.COMPARE}

# Analysis types that need fundamentals
_FUNDAMENTALS_TYPES = {
    AnalysisType.FUNDAMENTALS_SUMMARY,
    AnalysisType.RISK_ANALYSIS,
    AnalysisType.COMPARE,
}


def fetch_market_data(
    intent: ParsedIntent,
    service: MarketDataService | None = None,
) -> MarketDataBundle:
    """Fetch market data for the symbols in the parsed intent.

    Args:
        intent: Structured intent from the Intent Parser Agent.
        service: Optional `MarketDataService` override (useful for tests).

    Returns:
        A `MarketDataBundle` with quotes, optional history, and fundamentals.
    """
    svc = service or MarketDataService()
    include_history = intent.analysis_type in _HISTORY_TYPES
    include_fundamentals = intent.analysis_type in _FUNDAMENTALS_TYPES

    logger.debug(
        "Fetching market data for %s | type=%s | period=%s | history=%s | fundamentals=%s",
        intent.symbols,
        intent.analysis_type,
        intent.time_horizon,
        include_history,
        include_fundamentals,
    )

    return svc.fetch_bundle(
        symbols=intent.symbols,
        period=intent.time_horizon.value,
        include_history=include_history,
        include_fundamentals=include_fundamentals,
    )
