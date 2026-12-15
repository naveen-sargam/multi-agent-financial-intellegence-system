"""Analyze endpoints — sync and SSE streaming variants."""

from __future__ import annotations

import time
import uuid
from collections.abc import AsyncGenerator
from typing import Any

import structlog
from fastapi import APIRouter, Depends, Request
from sse_starlette.sse import EventSourceResponse

from financial_intel.api.dependencies import get_pipeline
from financial_intel.api.rate_limit import analyze_limit, limiter
from financial_intel.models.api import (
    AnalyzeRequest,
    AnalyzeResponse,
    StreamEvent,
    StreamEventType,
)

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/api/v1", tags=["analyze"])


def _build_response(query: str, result: dict, trace_id: str, elapsed_ms: float) -> AnalyzeResponse:
    return AnalyzeResponse(
        trace_id=trace_id,
        query=query,
        intent=result.get("intent"),
        market_data=result.get("market_data"),
        insight=result.get("insight"),
        clarification_message=result.get("clarification_message"),
        errors=result.get("errors", []),
        latency_ms=round(elapsed_ms, 2),
    )


def _merge_state(base: dict[str, Any], update: dict[str, Any]) -> dict[str, Any]:
    """Merge a node update into the running graph state."""
    merged = {**base, **update}
    # Prefer longer error lists when both sides carry errors
    if "errors" in update or "errors" in base:
        merged["errors"] = update.get("errors", base.get("errors", []))
    return merged


@router.post("/analyze", response_model=AnalyzeResponse, summary="Run full analysis pipeline")
@limiter.shared_limit(analyze_limit, scope="analyze")
async def analyze(
    request: Request,
    body: AnalyzeRequest,
    pipeline=Depends(get_pipeline),
) -> AnalyzeResponse:
    """Run the three-agent pipeline synchronously and return a full response."""
    trace_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    structlog.contextvars.bind_contextvars(trace_id=trace_id, query=body.query)
    logger.info("analyze.start")
    start = time.perf_counter()
    result = pipeline.invoke({"query": body.query, "errors": []})
    elapsed_ms = (time.perf_counter() - start) * 1000
    logger.info("analyze.complete", latency_ms=round(elapsed_ms, 2))
    return _build_response(body.query, result, trace_id, elapsed_ms)


async def _stream_pipeline(query: str, trace_id: str, pipeline) -> AsyncGenerator[dict, None]:
    """Run the pipeline with inter-node SSE events."""

    def _event(event_type: StreamEventType, data=None, message: str | None = None) -> dict:
        payload = StreamEvent(event=event_type, data=data, message=message)
        return {"event": event_type.value, "data": payload.model_dump_json()}

    yield _event(StreamEventType.STATUS, message="Parsing your query…")

    start = time.perf_counter()
    result: dict[str, Any] = {"query": query, "errors": []}

    # stream_mode="updates" yields {node_name: node_output} — more reliable than
    # astream_events name matching across LangGraph versions.
    try:
        async for update in pipeline.astream(
            {"query": query, "errors": []},
            stream_mode="updates",
        ):
            if not isinstance(update, dict):
                continue

            for node_name, node_output in update.items():
                if not isinstance(node_output, dict):
                    continue

                result = _merge_state(result, node_output)
                logger.info("analyze_stream.node", node=node_name)

                if node_name == "parse_intent":
                    intent = result.get("intent")
                    if intent is not None:
                        if isinstance(intent, dict):
                            needs_clarification = intent.get("clarification_needed", False)
                            symbols = intent.get("symbols") or []
                        else:
                            needs_clarification = bool(
                                getattr(intent, "clarification_needed", False)
                            )
                            symbols = getattr(intent, "symbols", None) or []
                        if needs_clarification:
                            yield _event(
                                StreamEventType.STATUS,
                                message="Clarification needed…",
                            )
                        else:
                            label = ", ".join(symbols) if symbols else "tickers"
                            yield _event(
                                StreamEventType.STATUS,
                                message=f"Fetching data for {label}…",
                            )

                elif node_name == "fetch_data":
                    yield _event(StreamEventType.STATUS, message="Synthesizing insights…")

    except Exception as exc:
        logger.exception("analyze_stream.failed")
        yield _event(StreamEventType.ERROR, message=str(exc))
        yield _event(StreamEventType.DONE, message="Done")
        return

    elapsed_ms = (time.perf_counter() - start) * 1000

    # Finalize carefully: a throw here aborts the SSE socket and the UI shows
    # "Connection lost" even after all status chips succeeded.
    try:
        if result.get("clarification_message"):
            yield _event(
                StreamEventType.CLARIFICATION,
                message=result["clarification_message"],
            )
        elif result.get("insight") is not None:
            # UI only needs the insight — omit bulky market_data from the stream
            # payload (history bars are a common source of serialization failures).
            raw_insight = result["insight"]
            if hasattr(raw_insight, "model_dump"):
                insight_data = raw_insight.model_dump(mode="json")
            else:
                insight_data = raw_insight
            slim = {
                "trace_id": trace_id,
                "query": query,
                "insight": insight_data,
                "latency_ms": round(elapsed_ms, 2),
                "errors": result.get("errors", []),
            }
            yield _event(StreamEventType.INSIGHT, data=slim)
        elif result.get("errors"):
            yield _event(StreamEventType.ERROR, message="; ".join(result["errors"]))
        else:
            yield _event(
                StreamEventType.ERROR,
                message="Pipeline finished without an insight. Check server logs.",
            )
    except Exception as exc:
        logger.exception("analyze_stream.finalize_failed")
        yield _event(StreamEventType.ERROR, message=f"Failed to serialize result: {exc}")

    yield _event(StreamEventType.DONE, message="Done")


@router.post("/analyze/stream", summary="Stream analysis pipeline events via SSE")
@limiter.shared_limit(analyze_limit, scope="analyze")
async def analyze_stream(
    request: Request,
    body: AnalyzeRequest,
    pipeline=Depends(get_pipeline),
) -> EventSourceResponse:
    """Stream agent progress events and the final insight via Server-Sent Events."""
    trace_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    structlog.contextvars.bind_contextvars(trace_id=trace_id, query=body.query)
    logger.info("analyze_stream.start")
    return EventSourceResponse(_stream_pipeline(body.query, trace_id, pipeline))
