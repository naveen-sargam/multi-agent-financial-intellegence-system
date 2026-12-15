"""API request/response schemas."""

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

from .insight import InvestmentInsight
from .intent import ParsedIntent
from .market import MarketDataBundle


class AnalyzeRequest(BaseModel):
    query: str = Field(
        min_length=3,
        max_length=500,
        examples=["Compare AAPL and MSFT over the last 6 months"],
    )


class AnalyzeResponse(BaseModel):
    trace_id: str
    query: str
    intent: ParsedIntent | None = None
    market_data: MarketDataBundle | None = None
    insight: InvestmentInsight | None = None
    clarification_message: str | None = None
    errors: list[str] = []
    latency_ms: float


class ErrorResponse(BaseModel):
    trace_id: str
    error: str
    detail: str | None = None


class StreamEventType(str, Enum):
    STATUS = "status"
    INTENT = "intent"
    MARKET_DATA = "market_data"
    INSIGHT = "insight"
    CLARIFICATION = "clarification"
    ERROR = "error"
    DONE = "done"


class StreamEvent(BaseModel):
    event: StreamEventType
    data: Any = None
    message: str | None = None
