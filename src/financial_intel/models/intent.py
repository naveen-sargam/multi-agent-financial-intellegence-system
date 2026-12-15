"""Parsed intent schema — output of the Intent Parser Agent."""

from enum import Enum
from typing import Annotated, Optional

from pydantic import BaseModel, Field


class AnalysisType(str, Enum):
    PRICE = "price"
    COMPARE = "compare"
    TREND = "trend"
    FUNDAMENTALS_SUMMARY = "fundamentals_summary"
    RISK_ANALYSIS = "risk_analysis"


class TimeHorizon(str, Enum):
    DAY = "1d"
    WEEK = "1wk"
    MONTH = "1mo"
    THREE_MONTHS = "3mo"
    SIX_MONTHS = "6mo"
    ONE_YEAR = "1y"
    TWO_YEARS = "2y"
    FIVE_YEARS = "5y"


class ParsedIntent(BaseModel):
    """Structured result produced by the Intent Parser Agent."""

    symbols: Annotated[
        list[str],
        Field(description="Uppercase ticker symbols extracted or resolved from the query, e.g. ['AAPL', 'MSFT']"),
    ]
    analysis_type: Annotated[
        AnalysisType,
        Field(description="The type of analysis the user is requesting"),
    ]
    time_horizon: Annotated[
        TimeHorizon,
        Field(description="Requested time horizon for price/trend data"),
    ] = TimeHorizon.ONE_YEAR
    clarification_needed: Annotated[
        bool,
        Field(description="True when the query is too ambiguous to proceed without asking the user"),
    ] = False
    clarification_message: Annotated[
        Optional[str],
        Field(description="Message to return to the user when clarification is needed"),
    ] = None
    confidence: Annotated[
        float,
        Field(ge=0.0, le=1.0, description="Parser confidence in the resolved intent (0–1)"),
    ] = 1.0
    raw_query: str = Field(description="Original user query, preserved for tracing")
