# Multi-stage build — final image is lean and runs as non-root
FROM python:3.10-slim AS builder

WORKDIR /build

# Install build tools and dependencies into a prefix
COPY pyproject.toml .
RUN pip install --upgrade pip && \
    pip install --prefix=/install ".[dev]" --no-cache-dir

# ─────────────────────────────────────────────────────────────────
FROM python:3.10-slim AS runtime

# Create non-root user
RUN addgroup --system app && adduser --system --ingroup app app

WORKDIR /app

# Copy installed packages from builder
COPY --from=builder /install /usr/local

# Copy application source
COPY src/ ./src/

# Ensure the package is importable
ENV PYTHONPATH=/app/src \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"

CMD ["uvicorn", "financial_intel.main:app", "--host", "0.0.0.0", "--port", "8000"]
