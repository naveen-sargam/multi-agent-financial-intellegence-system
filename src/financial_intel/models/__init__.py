"""Pydantic v2 schemas — the typed contracts between agents and API."""

from .intent import AnalysisType, ParsedIntent, TimeHorizon
from .market import MarketDataBundle, QuoteSnapshot, OHLCVBar, FundamentalsData, MarketDataError
from .insight import InvestmentInsight, InsightConfidence
from .api import AnalyzeRequest, AnalyzeResponse, ErrorResponse, StreamEvent, StreamEventType

__all__ = [
    "AnalysisType",
    "ParsedIntent",
    "TimeHorizon",
    "MarketDataBundle",
    "QuoteSnapshot",
    "OHLCVBar",
    "FundamentalsData",
    "MarketDataError",
    "InvestmentInsight",
    "InsightConfidence",
    "AnalyzeRequest",
    "AnalyzeResponse",
    "ErrorResponse",
    "StreamEvent",
    "StreamEventType",
]
