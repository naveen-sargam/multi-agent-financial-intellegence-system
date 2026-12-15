"""Insight Synthesizer Agent.

Combines the parsed intent and market data bundle into a structured
investment insight using an LLM grounded entirely on the provided data.
"""

from __future__ import annotations

import json
import logging
import re

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from financial_intel.models.insight import (
    DISCLAIMER,
    InsightConfidence,
    InsightDraft,
    InvestmentInsight,
    KeyMetric,
)
from financial_intel.models.intent import ParsedIntent
from financial_intel.models.market import MarketDataBundle, OHLCVBar, QuoteSnapshot
from financial_intel.prompts.insight_synthesizer import (
    REPAIR_PROMPT,
    SYSTEM_PROMPT,
    USER_TEMPLATE,
)

logger = logging.getLogger(__name__)

# Keep prompts small (local models are slow on long prompts): send a coarse,
# evenly-sampled close series instead of every OHLCV bar. Exact period
# return / range figures are computed deterministically elsewhere.
_MAX_HISTORY_POINTS = 10
_TICKER_ONLY = re.compile(r"^[A-Z]{1,5}$")


def _sample_closes(bars: list[OHLCVBar]) -> list[list]:
    """Evenly sample up to N (date, close) points, always keeping first and last."""
    if not bars:
        return []
    if len(bars) <= _MAX_HISTORY_POINTS:
        picked = bars
    else:
        step = (len(bars) - 1) / (_MAX_HISTORY_POINTS - 1)
        picked = [bars[round(i * step)] for i in range(_MAX_HISTORY_POINTS)]
    return [[b.date.isoformat(), round(b.close, 2)] for b in picked]


def _trim_bundle_for_prompt(bundle: MarketDataBundle) -> dict:
    """Serialize the bundle to a compact dict suitable for the prompt."""
    data: dict = {
        "quotes": {sym: q.model_dump(mode="json") for sym, q in bundle.quotes.items()},
        "fundamentals": {
            sym: f.model_dump(mode="json") for sym, f in bundle.fundamentals.items()
        },
    }
    if bundle.history:
        data["history"] = {
            sym: _sample_closes(bars) for sym, bars in bundle.history.items()
        }
    if bundle.fetch_errors:
        data["fetch_errors"] = bundle.fetch_errors
    return data


def _period_return_pct(bars: list[OHLCVBar]) -> float | None:
    if len(bars) < 2:
        return None
    start, end = bars[0].close, bars[-1].close
    if not start:
        return None
    return ((end - start) / start) * 100.0


def _fmt_price(value: float | None) -> str | None:
    if value is None:
        return None
    return f"${value:,.2f}"


def _fmt_pct(value: float | None) -> str | None:
    if value is None:
        return None
    sign = "+" if value >= 0 else ""
    return f"{sign}{value:.2f}%"


def build_key_metrics(bundle: MarketDataBundle, symbols: list[str]) -> list[KeyMetric]:
    """Derive display metrics deterministically from market data (no LLM)."""
    metrics: list[KeyMetric] = []
    for sym in symbols:
        quote: QuoteSnapshot | None = bundle.quotes.get(sym)
        if quote:
            if quote.current_price is not None:
                metrics.append(
                    KeyMetric(
                        label="Current Price",
                        value=_fmt_price(quote.current_price) or "—",
                        symbol=sym,
                    )
                )
            if quote.day_change_pct is not None:
                metrics.append(
                    KeyMetric(
                        label="Day Change",
                        value=_fmt_pct(quote.day_change_pct) or "—",
                        symbol=sym,
                    )
                )
            if quote.week_52_high is not None and quote.week_52_low is not None:
                metrics.append(
                    KeyMetric(
                        label="52-Week Range",
                        value=f"{_fmt_price(quote.week_52_low)} – {_fmt_price(quote.week_52_high)}",
                        symbol=sym,
                    )
                )

        bars = bundle.history.get(sym) or []
        ret = _period_return_pct(bars)
        if ret is not None:
            metrics.append(
                KeyMetric(
                    label="Period Return",
                    value=_fmt_pct(ret) or "—",
                    symbol=sym,
                )
            )

        fund = bundle.fundamentals.get(sym)
        if fund and fund.pe_ratio is not None:
            metrics.append(
                KeyMetric(label="P/E Ratio", value=f"{fund.pe_ratio:.2f}", symbol=sym)
            )
        if fund and fund.market_cap is not None:
            cap = fund.market_cap
            if cap >= 1e12:
                cap_s = f"${cap / 1e12:.2f}T"
            elif cap >= 1e9:
                cap_s = f"${cap / 1e9:.2f}B"
            else:
                cap_s = f"${cap:,.0f}"
            metrics.append(KeyMetric(label="Market Cap", value=cap_s, symbol=sym))

    return metrics[:10]


def build_highlights(bundle: MarketDataBundle, symbols: list[str]) -> list[dict]:
    """Human-readable highlight rows for the LLM prompt."""
    rows: list[dict] = []
    for m in build_key_metrics(bundle, symbols):
        rows.append({"symbol": m.symbol, "metric": m.label, "value": m.value})
    return rows


def _looks_placeholder(insight: InvestmentInsight) -> bool:
    """Detect shallow / ticker-only structured output from weak local models."""
    if len(insight.summary.strip()) < 40:
        return True
    if _TICKER_ONLY.match(insight.summary.strip()):
        return True
    if "insight for" in insight.summary.strip().lower() and len(insight.summary) < 80:
        return True

    for field in (insight.bull_case, insight.bear_case, insight.risks):
        if not field:
            return True
        if all(_TICKER_ONLY.match(item.strip()) or len(item.strip()) < 12 for item in field):
            return True

    for m in insight.key_metrics:
        if _TICKER_ONLY.match(m.label.strip()) or _TICKER_ONLY.match(m.value.strip()):
            return True
        if m.value.lower().startswith("insight for"):
            return True

    return False


def _fallback_insight(
    intent: ParsedIntent,
    bundle: MarketDataBundle,
    metrics: list[KeyMetric],
) -> InvestmentInsight:
    """Deterministic insight when the LLM returns unusable structured output."""
    parts: list[str] = []
    bull: list[str] = []
    bear: list[str] = []
    risks: list[str] = []

    for sym in intent.symbols:
        quote = bundle.quotes.get(sym)
        bars = bundle.history.get(sym) or []
        ret = _period_return_pct(bars)
        price_s = _fmt_price(quote.current_price) if quote else None
        ret_s = _fmt_pct(ret)

        bit = f"{sym}"
        if price_s:
            bit += f" trades near {price_s}"
        if ret_s:
            bit += f" with a period return of {ret_s}"
        bit += "."
        parts.append(bit)

        if ret is not None and ret >= 0:
            bull.append(
                f"{sym} posted a positive period return of {ret_s}, indicating upward price momentum in the window."
            )
            bear.append(
                f"{sym}'s recent run-up of {ret_s} may leave less upside if momentum fades."
            )
        elif ret is not None:
            bull.append(
                f"{sym} is down {ret_s} over the period, which could offer a lower entry vs recent highs."
            )
            bear.append(
                f"{sym} declined {ret_s} over the period, signaling weak recent price action."
            )
        else:
            bull.append(f"{sym} has available quote data for further fundamental review.")
            bear.append(f"{sym} lacks a clear period-return signal from the fetched history.")

        fund = bundle.fundamentals.get(sym)
        if fund and fund.pe_ratio is not None:
            risks.append(
                f"{sym} trades at a P/E of {fund.pe_ratio:.2f}; valuation multiples can compress if growth slows."
            )
        else:
            risks.append(
                f"{sym} remains exposed to sector and macro shocks that can move the stock independently of recent price action."
            )

        if quote and quote.week_52_high and quote.current_price:
            dist = ((quote.current_price / quote.week_52_high) - 1.0) * 100.0
            risks.append(
                f"{sym} is {_fmt_pct(dist)} vs its 52-week high, so drawdown risk relative to the peak remains relevant."
            )

    summary = " ".join(parts)
    summary += (
        " Figures below are taken directly from the fetched quotes, history, and fundamentals; "
        "this is an objective data summary, not investment advice."
    )

    return InvestmentInsight(
        symbols=list(intent.symbols),
        summary=summary,
        key_metrics=metrics or build_key_metrics(bundle, intent.symbols),
        bull_case=bull[:4] or ["Insufficient data to form a bull case."],
        bear_case=bear[:4] or ["Insufficient data to form a bear case."],
        risks=risks[:4] or ["Market and company-specific risks apply."],
        confidence=InsightConfidence.MEDIUM if metrics else InsightConfidence.LOW,
        disclaimer=DISCLAIMER,
    )


def _as_insight(
    raw: object, intent: ParsedIntent, metrics: list[KeyMetric]
) -> InvestmentInsight:
    """Normalise model output (slim draft or full insight) into an InvestmentInsight."""
    if isinstance(raw, InsightDraft):
        return InvestmentInsight(
            symbols=list(intent.symbols),
            summary=raw.summary,
            key_metrics=metrics,
            bull_case=raw.bull_case,
            bear_case=raw.bear_case,
            risks=raw.risks,
            confidence=raw.confidence,
            disclaimer=DISCLAIMER,
        )
    if isinstance(raw, InvestmentInsight):
        return raw
    raise ValueError(f"Insight synthesizer returned unexpected type: {type(raw)}")


def synthesize_insight(
    intent: ParsedIntent,
    bundle: MarketDataBundle,
    llm: BaseChatModel,
) -> InvestmentInsight:
    """Produce a structured investment insight from intent and market data.

    Args:
        intent: Structured intent produced by the Intent Parser Agent.
        bundle: Market data fetched by the Data Fetcher Agent.
        llm: Pre-configured LangChain chat model.

    Returns:
        A fully populated `InvestmentInsight` with the standard disclaimer.
    """
    structured_llm = llm.with_structured_output(InsightDraft)
    metrics = build_key_metrics(bundle, intent.symbols)
    highlights = build_highlights(bundle, intent.symbols)

    intent_json = json.dumps(intent.model_dump(mode="json"))
    market_data_json = json.dumps(_trim_bundle_for_prompt(bundle), default=str)
    highlights_json = json.dumps(highlights)
    symbols_str = ", ".join(intent.symbols)

    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(
            content=USER_TEMPLATE.format(
                intent_json=intent_json,
                highlights_json=highlights_json,
                market_data_json=market_data_json,
                symbols=symbols_str,
            )
        ),
    ]

    logger.debug("Synthesizing insight for symbols: %s", intent.symbols)
    result = _as_insight(structured_llm.invoke(messages), intent, metrics)

    result = result.model_copy(
        update={
            "disclaimer": DISCLAIMER,
            "symbols": intent.symbols,
            # Prefer deterministic metrics when the model returns junk or nothing
            "key_metrics": metrics or result.key_metrics,
        }
    )

    if _looks_placeholder(result):
        logger.warning(
            "Insight looked like placeholder output; requesting repair for %s",
            intent.symbols,
        )
        repair_messages = messages + [
            HumanMessage(
                content=REPAIR_PROMPT.format(
                    previous_json=json.dumps(result.model_dump(mode="json"), indent=2)
                )
            )
        ]
        try:
            repaired = _as_insight(structured_llm.invoke(repair_messages), intent, metrics)
            if not _looks_placeholder(
                repaired.model_copy(
                    update={"key_metrics": metrics or repaired.key_metrics}
                )
            ):
                result = repaired.model_copy(
                    update={
                        "disclaimer": DISCLAIMER,
                        "symbols": intent.symbols,
                        "key_metrics": metrics or repaired.key_metrics,
                    }
                )
            else:
                logger.warning("Repair still weak; using data-backed fallback insight")
                result = _fallback_insight(intent, bundle, metrics)
        except Exception:
            logger.exception("Insight repair failed; using data-backed fallback")
            result = _fallback_insight(intent, bundle, metrics)

    if _looks_placeholder(result):
        result = _fallback_insight(intent, bundle, metrics)

    return result
