"""Unit tests for the Intent Parser Agent."""

from unittest.mock import MagicMock

from financial_intel.agents.intent_parser import parse_intent
from financial_intel.models.intent import AnalysisType, ParsedIntent, TimeHorizon


def _make_llm(returns: ParsedIntent) -> MagicMock:
    """Build a mock LLM whose structured-output chain returns the given value."""
    chain = MagicMock()
    chain.invoke.return_value = returns
    llm = MagicMock()
    llm.with_structured_output.return_value = chain
    return llm


class TestParseIntent:
    def test_basic_price_query(self) -> None:
        expected = ParsedIntent(
            symbols=["AAPL"],
            analysis_type=AnalysisType.PRICE,
            time_horizon=TimeHorizon.ONE_YEAR,
            raw_query="What is the price of Apple?",
        )
        llm = _make_llm(expected)
        result = parse_intent("What is the price of Apple?", llm)
        assert result.symbols == ["AAPL"]
        assert result.analysis_type == AnalysisType.PRICE
        assert result.raw_query == "What is the price of Apple?"

    def test_compare_query_multi_symbol(self) -> None:
        expected = ParsedIntent(
            symbols=["AAPL", "MSFT"],
            analysis_type=AnalysisType.COMPARE,
            time_horizon=TimeHorizon.SIX_MONTHS,
            raw_query="Compare Apple and Microsoft",
        )
        llm = _make_llm(expected)
        result = parse_intent("Compare Apple and Microsoft", llm)
        assert "AAPL" in result.symbols
        assert "MSFT" in result.symbols

    def test_clarification_branch(self) -> None:
        expected = ParsedIntent(
            symbols=[],
            analysis_type=AnalysisType.PRICE,
            time_horizon=TimeHorizon.ONE_YEAR,
            clarification_needed=True,
            clarification_message="Which stock would you like to analyze?",
            confidence=0.1,
            raw_query="Should I invest?",
        )
        llm = _make_llm(expected)
        result = parse_intent("Should I invest?", llm)
        assert result.clarification_needed is True
        assert result.clarification_message is not None

    def test_raw_query_always_set(self) -> None:
        """raw_query should be overwritten to the actual input regardless of LLM output."""
        expected = ParsedIntent(
            symbols=["TSLA"],
            analysis_type=AnalysisType.RISK_ANALYSIS,
            time_horizon=TimeHorizon.ONE_YEAR,
            raw_query="something_different",  # LLM returned a different value
        )
        llm = _make_llm(expected)
        result = parse_intent("What are the risks of Tesla?", llm)
        assert result.raw_query == "What are the risks of Tesla?"

    def test_llm_receives_system_and_human_messages(self) -> None:
        expected = ParsedIntent(
            symbols=["NVDA"],
            analysis_type=AnalysisType.PRICE,
            time_horizon=TimeHorizon.ONE_YEAR,
            raw_query="NVDA price",
        )
        llm = _make_llm(expected)
        parse_intent("NVDA price", llm)
        chain = llm.with_structured_output.return_value
        messages = chain.invoke.call_args[0][0]
        assert len(messages) == 2
