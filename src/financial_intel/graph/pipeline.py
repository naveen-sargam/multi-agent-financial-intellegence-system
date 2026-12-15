"""LangGraph pipeline — the three-agent financial intelligence workflow.

Graph topology:
  parse_intent → (clarification_needed?) → clarify → END
                                         ↓ no
                                      fetch_data → (error?) → fail → END
                                                 ↓ ok
                                              synthesize → END
"""

from __future__ import annotations

import logging
from typing import Literal

from langchain_core.language_models import BaseChatModel
from langgraph.graph import END, StateGraph

from financial_intel.agents.data_fetcher import fetch_market_data
from financial_intel.agents.insight_synthesizer import synthesize_insight
from financial_intel.agents.intent_parser import parse_intent
from financial_intel.models.market import MarketDataError
from financial_intel.services.market_data import MarketDataService

from .state import GraphState

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Node functions
# ---------------------------------------------------------------------------


def _node_parse_intent(state: GraphState, llm: BaseChatModel) -> GraphState:
    logger.info("Node: parse_intent | query=%s", state.get("query"))
    try:
        intent = parse_intent(state["query"], llm)
        return {**state, "intent": intent}
    except Exception as exc:
        logger.error("Intent parsing failed: %s", exc)
        return {**state, "errors": state.get("errors", []) + [f"Intent parsing failed: {exc}"]}


def _node_clarify(state: GraphState) -> GraphState:
    logger.info("Node: clarify")
    intent = state.get("intent")
    msg = intent.clarification_message if intent else "Could you please clarify your query?"
    return {**state, "clarification_message": msg}


def _node_fetch_data(state: GraphState, service: MarketDataService) -> GraphState:
    intent = state["intent"]
    logger.info("Node: fetch_data | symbols=%s", intent.symbols)  # type: ignore[union-attr]
    try:
        bundle = fetch_market_data(intent, service=service)  # type: ignore[arg-type]
        return {**state, "market_data": bundle}
    except MarketDataError as exc:
        logger.error("Market data fetch failed: %s", exc)
        return {**state, "errors": state.get("errors", []) + [str(exc)]}
    except Exception as exc:
        logger.error("Unexpected fetch error: %s", exc)
        return {**state, "errors": state.get("errors", []) + [f"Data fetch failed: {exc}"]}


def _node_synthesize(state: GraphState, llm: BaseChatModel) -> GraphState:
    intent = state["intent"]
    bundle = state["market_data"]
    logger.info("Node: synthesize | symbols=%s", intent.symbols)  # type: ignore[union-attr]
    try:
        insight = synthesize_insight(intent, bundle, llm)  # type: ignore[arg-type]
        return {**state, "insight": insight}
    except Exception as exc:
        logger.error("Insight synthesis failed: %s", exc)
        return {**state, "errors": state.get("errors", []) + [f"Synthesis failed: {exc}"]}


def _node_fail(state: GraphState) -> GraphState:
    logger.warning("Node: fail | errors=%s", state.get("errors"))
    return state


# ---------------------------------------------------------------------------
# Routing functions
# ---------------------------------------------------------------------------


def _route_after_parse(state: GraphState) -> Literal["clarify", "fetch_data", "fail"]:
    errors = state.get("errors", [])
    if errors:
        return "fail"
    intent = state.get("intent")
    if intent and intent.clarification_needed:
        return "clarify"
    return "fetch_data"


def _route_after_fetch(state: GraphState) -> Literal["synthesize", "fail"]:
    if state.get("errors") or not state.get("market_data"):
        return "fail"
    return "synthesize"


# ---------------------------------------------------------------------------
# Graph builder
# ---------------------------------------------------------------------------


def build_pipeline(llm: BaseChatModel, service: MarketDataService | None = None) -> StateGraph:
    """Build and compile the financial intelligence LangGraph pipeline.

    Args:
        llm: LangChain chat model used by intent parser and synthesizer.
        service: MarketDataService used by the data fetcher (injectable for tests).

    Returns:
        A compiled LangGraph `StateGraph` ready to invoke.
    """
    svc = service or MarketDataService()

    graph = StateGraph(GraphState)

    # Bind dependencies via closures so nodes remain plain functions
    graph.add_node("parse_intent", lambda s: _node_parse_intent(s, llm))
    graph.add_node("clarify", _node_clarify)
    graph.add_node("fetch_data", lambda s: _node_fetch_data(s, svc))
    graph.add_node("synthesize", lambda s: _node_synthesize(s, llm))
    graph.add_node("fail", _node_fail)

    graph.set_entry_point("parse_intent")

    graph.add_conditional_edges(
        "parse_intent",
        _route_after_parse,
        {"clarify": "clarify", "fetch_data": "fetch_data", "fail": "fail"},
    )
    graph.add_conditional_edges(
        "fetch_data",
        _route_after_fetch,
        {"synthesize": "synthesize", "fail": "fail"},
    )

    graph.add_edge("clarify", END)
    graph.add_edge("synthesize", END)
    graph.add_edge("fail", END)

    return graph.compile()
