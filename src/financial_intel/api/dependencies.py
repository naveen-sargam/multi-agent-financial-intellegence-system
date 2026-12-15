"""FastAPI dependency injection — shared singletons."""

from __future__ import annotations

from typing import Any

from langchain_core.language_models import BaseChatModel

from financial_intel.agents.llm_factory import build_llm
from financial_intel.graph.pipeline import build_pipeline
from financial_intel.services.market_data import MarketDataService

# Singletons created once at startup via lifespan
_llm: BaseChatModel | None = None
_service: MarketDataService | None = None
_pipeline: Any = None  # compiled LangGraph


def init_dependencies() -> None:
    global _llm, _service, _pipeline
    _llm = build_llm()
    _service = MarketDataService()
    _pipeline = build_pipeline(_llm, service=_service)


def get_pipeline() -> Any:
    if _pipeline is None:
        raise RuntimeError("Pipeline not initialised — call init_dependencies() first")
    return _pipeline


def override_pipeline(pipeline: Any) -> None:
    """Replace the pipeline singleton — used in tests."""
    global _pipeline
    _pipeline = pipeline
