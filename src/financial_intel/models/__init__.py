"""Pydantic v2 schemas — the typed contracts between agents and API."""

from .api import AnalyzeRequest, AnalyzeResponse, ErrorResponse, StreamEvent, StreamEventType
from .insight import InsightConfidence, InvestmentInsight
from .intent import AnalysisType, ParsedIntent, TimeHorizon
from .market import FundamentalsData, MarketDataBundle, MarketDataError, OHLCVBar, QuoteSnapshot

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
