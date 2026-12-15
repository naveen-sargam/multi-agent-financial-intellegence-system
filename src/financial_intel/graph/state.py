"""LangGraph shared state definition."""

from __future__ import annotations

from typing_extensions import TypedDict

from financial_intel.models.insight import InvestmentInsight
from financial_intel.models.intent import ParsedIntent
from financial_intel.models.market import MarketDataBundle


class GraphState(TypedDict, total=False):
    """Shared state passed between graph nodes.

    All fields are optional — they are populated incrementally as the graph
    advances through its nodes.
    """

    query: str
    intent: ParsedIntent | None
    market_data: MarketDataBundle | None
    insight: InvestmentInsight | None
    clarification_message: str | None
    errors: list[str]
