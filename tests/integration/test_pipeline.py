"""Integration tests for the LangGraph pipeline.

All LLM calls and market data fetches are mocked so no external services are hit.
"""

from unittest.mock import MagicMock

import pytest

from financial_intel.agents.data_fetcher import fetch_market_data
from financial_intel.agents.insight_synthesizer import synthesize_insight
from financial_intel.agents.intent_parser import parse_intent
from financial_intel.graph.pipeline import build_pipeline
from financial_intel.models.insight import InsightConfidence, InvestmentInsight
from financial_intel.models.intent import AnalysisType, ParsedIntent, TimeHorizon
from financial_intel.models.market import MarketDataBundle, QuoteSnapshot


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _mock_llm_for(intents: list[ParsedIntent], insights: list[InvestmentInsight]) -> MagicMock:
    """Build a mock LLM whose structured-output chain cycles through provided return values."""
    intent_iter = iter(intents)
    insight_iter = iter(insights)

    intent_chain = MagicMock()
    intent_chain.invoke.side_effect = lambda _: next(intent_iter)

    insight_chain = MagicMock()
    insight_chain.invoke.side_effect = lambda _: next(insight_iter)

    llm = MagicMock()

    def structured_output_factory(schema):  # type: ignore[no-untyped-def]
        if schema is ParsedIntent:
            return intent_chain
        return insight_chain

    llm.with_structured_output.side_effect = structured_output_factory
    return llm


def _simple_intent(clarification: bool = False) -> ParsedIntent:
    return ParsedIntent(
        symbols=[] if clarification else ["AAPL"],
        analysis_type=AnalysisType.PRICE,
        time_horizon=TimeHorizon.ONE_YEAR,
        clarification_needed=clarification,
        clarification_message="Which stock?" if clarification else None,
        confidence=0.2 if clarification else 0.95,
        raw_query="test query",
    )


def _simple_bundle() -> MarketDataBundle:
    return MarketDataBundle(
        quotes={"AAPL": QuoteSnapshot(symbol="AAPL", current_price=195.5)}
    )


def _simple_insight() -> InvestmentInsight:
    return InvestmentInsight(
        symbols=["AAPL"],
        summary="Apple is trading at $195.50.",
        confidence=InsightConfidence.HIGH,
    )


def _mock_service(bundle: MarketDataBundle) -> MagicMock:
    svc = MagicMock()
    svc.fetch_bundle.return_value = bundle
    return svc


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestPipelineHappyPath:
    def test_full_pipeline_returns_insight(self) -> None:
        llm = _mock_llm_for([_simple_intent()], [_simple_insight()])
        svc = _mock_service(_simple_bundle())
        pipeline = build_pipeline(llm, service=svc)

        result = pipeline.invoke({"query": "What is AAPL price?"})

        assert result["intent"] is not None
        assert result["market_data"] is not None
        assert result["insight"] is not None
        assert result["insight"].symbols == ["AAPL"]
        assert not result.get("errors")

    def test_insight_contains_correct_symbol(self) -> None:
        llm = _mock_llm_for([_simple_intent()], [_simple_insight()])
        svc = _mock_service(_simple_bundle())
        pipeline = build_pipeline(llm, service=svc)
        result = pipeline.invoke({"query": "AAPL price"})
        assert "AAPL" in result["insight"].symbols


class TestClarificationBranch:
    def test_clarification_query_skips_data_fetch(self) -> None:
        llm = _mock_llm_for([_simple_intent(clarification=True)], [])
        svc = _mock_service(_simple_bundle())
        pipeline = build_pipeline(llm, service=svc)

        result = pipeline.invoke({"query": "Should I invest?"})

        assert result.get("clarification_message") is not None
        assert result.get("market_data") is None
        assert result.get("insight") is None
        svc.fetch_bundle.assert_not_called()


class TestFailureBranch:
    def test_market_data_error_lands_in_errors(self) -> None:
        from financial_intel.models.market import MarketDataError

        llm = _mock_llm_for([_simple_intent()], [])
        svc = MagicMock()
        svc.fetch_bundle.side_effect = MarketDataError("all fetches failed", errors={"AAPL": "timeout"})
        pipeline = build_pipeline(llm, service=svc)

        result = pipeline.invoke({"query": "AAPL price"})

        assert result.get("insight") is None
        assert len(result.get("errors", [])) > 0

    def test_intent_parse_error_lands_in_errors(self) -> None:
        llm = MagicMock()
        chain = MagicMock()
        chain.invoke.side_effect = RuntimeError("LLM timeout")
        llm.with_structured_output.return_value = chain

        svc = _mock_service(_simple_bundle())
        pipeline = build_pipeline(llm, service=svc)

        result = pipeline.invoke({"query": "AAPL price"})

        assert result.get("insight") is None
        assert len(result.get("errors", [])) > 0
        svc.fetch_bundle.assert_not_called()
