"""Unit tests for the Insight Synthesizer Agent."""

from unittest.mock import MagicMock

from financial_intel.agents.insight_synthesizer import (
    _looks_placeholder,
    build_key_metrics,
    synthesize_insight,
)
from financial_intel.models.insight import (
    DISCLAIMER,
    InsightConfidence,
    InvestmentInsight,
    KeyMetric,
)
from financial_intel.models.intent import AnalysisType, ParsedIntent, TimeHorizon
from financial_intel.models.market import MarketDataBundle, QuoteSnapshot


def _make_llm(returns: InvestmentInsight | list[InvestmentInsight]) -> MagicMock:
    chain = MagicMock()
    if isinstance(returns, list):
        chain.invoke.side_effect = returns
    else:
        chain.invoke.return_value = returns
    llm = MagicMock()
    llm.with_structured_output.return_value = chain
    return llm


def _intent() -> ParsedIntent:
    return ParsedIntent(
        symbols=["AAPL"],
        analysis_type=AnalysisType.PRICE,
        time_horizon=TimeHorizon.ONE_YEAR,
        raw_query="What is Apple stock doing?",
    )


def _bundle() -> MarketDataBundle:
    return MarketDataBundle(
        quotes={
            "AAPL": QuoteSnapshot(
                symbol="AAPL",
                current_price=195.5,
                day_change_pct=1.2,
                week_52_high=220.0,
                week_52_low=160.0,
            )
        }
    )


def _base_insight() -> InvestmentInsight:
    return InvestmentInsight(
        symbols=["AAPL"],
        summary="Apple is trading at $195.50 with a modest day gain, near the middle of its 52-week range.",
        key_metrics=[
            KeyMetric(label="Current Price", value="$195.50", symbol="AAPL"),
        ],
        bull_case=[
            "AAPL holds above $190 with a positive day change, suggesting near-term buying interest."
        ],
        bear_case=[
            "AAPL remains well below its 52-week high, so prior sellers may still cap rallies."
        ],
        risks=[
            "AAPL faces valuation and product-cycle risk that can move the stock independently of today's quote."
        ],
        confidence=InsightConfidence.HIGH,
    )


class TestSynthesizeInsight:
    def test_returns_insight(self) -> None:
        llm = _make_llm(_base_insight())
        result = synthesize_insight(_intent(), _bundle(), llm)
        assert isinstance(result, InvestmentInsight)
        assert result.symbols == ["AAPL"]

    def test_disclaimer_always_enforced(self) -> None:
        """Even if the LLM returns a custom disclaimer, the canonical one must win."""
        insight = _base_insight().model_copy(update={"disclaimer": "custom disclaimer"})
        llm = _make_llm(insight)
        result = synthesize_insight(_intent(), _bundle(), llm)
        assert result.disclaimer == DISCLAIMER

    def test_symbols_always_from_intent(self) -> None:
        """Symbols on the result come from intent, not from LLM output."""
        insight = _base_insight().model_copy(update={"symbols": ["WRONG"]})
        llm = _make_llm(insight)
        result = synthesize_insight(_intent(), _bundle(), llm)
        assert result.symbols == ["AAPL"]

    def test_llm_receives_two_messages(self) -> None:
        llm = _make_llm(_base_insight())
        synthesize_insight(_intent(), _bundle(), llm)
        chain = llm.with_structured_output.return_value
        messages = chain.invoke.call_args[0][0]
        assert len(messages) == 2

    def test_confidence_preserved(self) -> None:
        insight = _base_insight().model_copy(update={"confidence": InsightConfidence.LOW})
        llm = _make_llm(insight)
        result = synthesize_insight(_intent(), _bundle(), llm)
        assert result.confidence == InsightConfidence.LOW

    def test_deterministic_key_metrics_override_junk(self) -> None:
        junk = _base_insight().model_copy(
            update={
                "key_metrics": [
                    KeyMetric(label="AAPL", value="Insight for AAPL", symbol="AAPL")
                ]
            }
        )
        llm = _make_llm(junk)
        result = synthesize_insight(_intent(), _bundle(), llm)
        assert result.key_metrics
        assert result.key_metrics[0].label == "Current Price"
        assert "$195.50" in result.key_metrics[0].value

    def test_placeholder_triggers_fallback(self) -> None:
        junk = InvestmentInsight(
            symbols=["AAPL", "MSFT"],
            summary="Insight for AAPL and MSFT",
            key_metrics=[
                KeyMetric(label="AAPL", value="Insight for AAPL", symbol="AAPL"),
                KeyMetric(label="MSFT", value="Insight for MSFT", symbol="MSFT"),
            ],
            bull_case=["AAPL", "MSFT"],
            bear_case=["AAPL", "MSFT"],
            risks=["AAPL", "MSFT"],
        )
        # First call junk, repair also junk → fallback
        llm = _make_llm([junk, junk])
        result = synthesize_insight(_intent(), _bundle(), llm)
        assert not _looks_placeholder(result)
        assert "$195.50" in result.summary or "AAPL" in result.summary
        assert all(len(b) > 12 for b in result.bull_case)


class TestBuildKeyMetrics:
    def test_builds_price_metric(self) -> None:
        metrics = build_key_metrics(_bundle(), ["AAPL"])
        labels = {m.label for m in metrics}
        assert "Current Price" in labels
        assert "Day Change" in labels


def test_sample_closes_is_compact_and_keeps_endpoints() -> None:
    from datetime import date, timedelta

    from financial_intel.agents.insight_synthesizer import _sample_closes
    from financial_intel.models.market import OHLCVBar

    bars = [
        OHLCVBar(
            date=date(2026, 1, 1) + timedelta(days=i),
            open=1, high=2, low=1, close=float(100 + i), volume=10,
        )
        for i in range(120)
    ]
    pts = _sample_closes(bars)
    assert len(pts) == 10
    assert pts[0] == ["2026-01-01", 100.0]
    assert pts[-1][1] == 219.0
    assert _sample_closes([]) == []


def test_as_insight_converts_slim_draft_with_deterministic_fields() -> None:
    from financial_intel.agents.insight_synthesizer import _as_insight
    from financial_intel.models.insight import DISCLAIMER, InsightDraft, KeyMetric
    from financial_intel.models.intent import AnalysisType, ParsedIntent

    intent = ParsedIntent(
        symbols=["AAPL"], analysis_type=AnalysisType.PRICE, raw_query="AAPL price"
    )
    metrics = [KeyMetric(label="Current Price", value="$1.00", symbol="AAPL")]
    draft = InsightDraft(summary="AAPL is up 5% to $1.00.", bull_case=["a b c"])
    out = _as_insight(draft, intent, metrics)
    assert out.symbols == ["AAPL"]
    assert out.key_metrics == metrics
    assert out.disclaimer == DISCLAIMER
