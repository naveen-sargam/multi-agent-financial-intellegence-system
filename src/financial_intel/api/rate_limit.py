"""Per-client rate limiting for the analyze endpoints (slowapi).

The limit comes from `RATE_LIMIT_PER_MINUTE` and is read on every request, so
it can be changed without rebuilding the app. Set it to 0 to disable limiting.

Clients are identified by their socket address. Behind a reverse proxy every
request would share the proxy's IP — run uvicorn with
`--proxy-headers --forwarded-allow-ips=<proxy ip>` so the real client IP is used.
"""

from __future__ import annotations

import uuid

from fastapi import Request
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from financial_intel.config import get_settings
from financial_intel.models.api import ErrorResponse

limiter = Limiter(key_func=get_remote_address)

_DISABLED = "1000000/minute"


def analyze_limit() -> str:
    """Limit string for the analyze routes, evaluated per request."""
    per_minute = get_settings().rate_limit_per_minute
    return f"{per_minute}/minute" if per_minute > 0 else _DISABLED


async def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    """Return our standard error body with a Retry-After hint."""
    trace_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    error = ErrorResponse(
        trace_id=trace_id,
        error="Rate limit exceeded",
        detail=f"Too many requests ({exc.detail}). Please wait a moment and try again.",
    )
    return JSONResponse(
        status_code=429,
        content=error.model_dump(),
        headers={"Retry-After": "60"},
    )
