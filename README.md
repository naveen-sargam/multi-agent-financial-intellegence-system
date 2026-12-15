# Multi-Agent Financial Intelligence System

A production-ready pipeline of three specialized AI agents that parse user intent, fetch live market data, and synthesize investment insights — orchestrated by [LangGraph](https://github.com/langchain-ai/langgraph) and served via [FastAPI](https://fastapi.tiangolo.com/).

```
User query
    │
    ▼
┌─────────────────────┐
│  Intent Parser Agent │  ← LLM (structured output)
│  "Apple" → AAPL     │
└──────────┬──────────┘
           │ ParsedIntent
           ▼
┌─────────────────────┐
│  Data Fetcher Agent  │  ← Deterministic (yfinance)
│  Quotes + OHLCV     │    No hallucinated prices
└──────────┬──────────┘
           │ MarketDataBundle
           ▼
┌─────────────────────┐
│  Insight Synthesizer │  ← LLM (grounded on real data)
│  Bull/bear/risks    │
└─────────────────────┘
           │ InvestmentInsight
           ▼
    FastAPI + SSE chat UI
```

---

## Features

- **Three-agent LangGraph pipeline** with explicit state machine, conditional edges (clarification / failure branches), and node-level streaming over SSE
- **Typed Pydantic v2 contracts** between every agent — `ParsedIntent → MarketDataBundle → InvestmentInsight`
- **Deterministic data layer** (yfinance) intentionally separated from LLM agents to prevent hallucinated financial figures — with an in-process TTL cache and retry/backoff so flaky or throttled Yahoo calls don't break analyses
- **Async FastAPI** with OpenAPI docs, SSE `/analyze/stream` endpoint, `X-Request-ID` tracing, and per-IP rate limiting via `slowapi` (HTTP 429 + `Retry-After`)
- **Structured JSON logging** with `structlog` and request-scoped context
- **Minimal dark chat UI** served as static files — no build step required
- **Docker** multi-stage build with non-root user; `docker compose` setup (Redis optional)
- **43 pytest tests** (unit + graph integration) with mocked LLM and market dependencies
- **GitHub Actions CI** — ruff, mypy, pytest with coverage on Python 3.10 & 3.11

---

## Architecture

```mermaid
flowchart LR
  User[User_UI_or_API] --> API[FastAPI]
  API --> Graph[LangGraph_Pipeline]
  subgraph agents [Three_Agents]
    A1[IntentParser]
    A2[DataFetcher]
    A3[InsightSynthesizer]
  end
  Graph --> A1 --> A2 --> A3
  A2 --> Market[yfinance_MarketService]
  A3 --> API
```

### LangGraph state machine

```mermaid
stateDiagram-v2
  [*] --> parse_intent
  parse_intent --> clarify: clarification_needed
  parse_intent --> fetch_data: intent_ok
  clarify --> [*]
  fetch_data --> synthesize: data_ok
  fetch_data --> fail: data_error
  synthesize --> [*]
  fail --> [*]
```

---

## Project structure

```
src/financial_intel/
├── main.py                  # FastAPI factory, lifespan, static mount
├── config.py                # pydantic-settings (12-factor config)
├── logging_config.py        # structlog JSON setup
├── agents/
│   ├── llm_factory.py       # Build OpenAI or Anthropic chat model
│   ├── intent_parser.py     # Agent 1 — parse query to ParsedIntent
│   ├── data_fetcher.py      # Agent 2 — fetch MarketDataBundle
│   └── insight_synthesizer.py  # Agent 3 — produce InvestmentInsight
├── graph/
│   ├── state.py             # GraphState TypedDict
│   └── pipeline.py          # LangGraph graph builder
├── models/
│   ├── intent.py            # ParsedIntent, AnalysisType, TimeHorizon
│   ├── market.py            # MarketDataBundle, QuoteSnapshot, OHLCVBar
│   ├── insight.py           # InvestmentInsight, InsightConfidence
│   └── api.py               # AnalyzeRequest/Response, StreamEvent
├── prompts/
│   ├── intent_parser.py     # System + user prompt for Agent 1
│   └── insight_synthesizer.py  # System + user prompt for Agent 3
├── services/
│   └── market_data.py       # MarketDataService (yfinance wrapper)
├── api/
│   ├── dependencies.py      # Pipeline singleton + DI
│   ├── middleware.py         # Logging + trace ID middleware
│   └── routes/analyze.py    # POST /api/v1/analyze + /analyze/stream
└── static/                  # Chat UI (index.html, styles.css, app.js)
```

---

## Quick start

### Prerequisites

- Python 3.10+
- A local LLM via [Ollama](https://ollama.com) **or** an OpenAI / Anthropic API key

### Option A — Ollama (no cloud API key)

```bash
# Install Ollama, then pull a model that supports tool/JSON calling
ollama pull qwen3.5:4b

cp .env.example .env   # defaults to LLM_PROVIDER=ollama, LLM_MODEL=qwen3.5:4b
pip install -e .
uvicorn financial_intel.main:app --reload
```

### Option B — OpenAI or Anthropic

```bash
cp .env.example .env
# Set LLM_PROVIDER=openai and OPENAI_API_KEY=sk-...
#   or LLM_PROVIDER=anthropic and ANTHROPIC_API_KEY=...
# Set LLM_MODEL accordingly (e.g. gpt-4o-mini / claude-3-5-haiku-latest)

pip install -e .
uvicorn financial_intel.main:app --reload
```

Open [http://localhost:8000](http://localhost:8000) for the chat UI, or [http://localhost:8000/docs](http://localhost:8000/docs) for the Swagger interface.

### Docker

```bash
cp .env.example .env        # optional — set LLM_PROVIDER / keys / model
docker compose up --build
```

Notes:

- **Ollama on your machine:** inside the container `localhost` is the container itself, so compose points
  `OLLAMA_BASE_URL` at `http://host.docker.internal:11434/v1` automatically. Override it with
  `DOCKER_OLLAMA_BASE_URL` if your Ollama lives elsewhere.
- **Image:** multi-stage, runtime dependencies only (no dev tools), runs as a non-root user, and has a
  `/health` healthcheck.
- **Redis** is optional and not used by the app yet: `docker compose --profile redis up`.
- **CI** (`.github/workflows/ci.yml`) runs ruff + unit tests on Python 3.10 and 3.12, then builds the Docker
  image and smoke-tests the running container.

---

## API reference

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/v1/analyze` | Synchronous full pipeline run |
| `POST` | `/api/v1/analyze/stream` | SSE stream of agent steps + final insight |
| `GET` | `/health` | Liveness check |
| `GET` | `/docs` | OpenAPI / Swagger UI |

**Request body:**
```json
{ "query": "Compare AAPL and MSFT over the last 6 months" }
```

**Response:**
```json
{
  "trace_id": "uuid",
  "query": "Compare AAPL and MSFT...",
  "intent": { "symbols": ["AAPL", "MSFT"], "analysis_type": "compare", ... },
  "market_data": { "quotes": { ... }, "fundamentals": { ... } },
  "insight": { "summary": "...", "bull_case": [...], "bear_case": [...], ... },
  "latency_ms": 3200
}
```

---

## Running tests

```bash
# Unit tests only (no external services, runs in CI)
pytest tests/unit/ -v

# Unit + pipeline integration tests (mocked LLM + market data)
pytest tests/ -v -m "not integration"

# Real yfinance integration tests (hits the internet)
RUN_INTEGRATION=1 pytest tests/integration/test_market_data_integration.py -v
```

---

## Configuration

All settings are read from environment variables (or `.env` via `python-dotenv`):

| Variable | Default | Description |
|----------|---------|-------------|
| `LLM_PROVIDER` | `ollama` | `ollama`, `openai`, or `anthropic` |
| `LLM_MODEL` | `qwen3.5:4b` | Model name for all agents |
| `OLLAMA_BASE_URL` | `http://localhost:11434/v1` | Ollama OpenAI-compatible endpoint |
| `OPENAI_API_KEY` | — | Required when using OpenAI |
| `ANTHROPIC_API_KEY` | — | Required when using Anthropic |
| `OPENAI_BASE_URL` | *(empty)* | Optional OpenAI-compatible gateway (Groq, OpenRouter, LM Studio, …) |
| `LOG_LEVEL` | `INFO` | Logging level |
| `RATE_LIMIT_PER_MINUTE` | `20` | Max analyze requests per minute per client IP, shared by `/analyze` and `/analyze/stream` (`0` disables) |
| `MARKET_CACHE_INFO_TTL_SECONDS` | `60` | How long quotes / fundamentals are cached |
| `MARKET_CACHE_HISTORY_TTL_SECONDS` | `900` | How long OHLCV history is cached |
| `MARKET_CACHE_MAX_ENTRIES` | `512` | Max entries per in-memory cache |
| `MARKET_DATA_MAX_ATTEMPTS` | `3` | yfinance attempts per call (`1` = no retries) |
| `MARKET_DATA_RETRY_BACKOFF_SECONDS` | `0.5` | Base delay; doubles each retry, with jitter |
| `REDIS_URL` | *(empty)* | Reserved for a shared cache across workers — not used yet |

> Behind a reverse proxy, run uvicorn with `--proxy-headers --forwarded-allow-ips=<proxy ip>` so rate limiting sees real client IPs instead of the proxy's.

---

## Demo queries

Try these in the chat UI or via `curl`:

```bash
curl -s -X POST http://localhost:8000/api/v1/analyze \
  -H "Content-Type: application/json" \
  -d '{"query": "What is the current price and 52-week range for NVDA?"}' | jq .insight.summary
```

1. `"What is the current price and 52-week range for NVDA?"`
2. `"Compare AAPL and MSFT performance over the last 6 months"`
3. `"Summarize key risks for investing in TSLA right now"`
4. `"Give me a fundamentals summary for Amazon"` — tests ticker resolution
5. `"Should I invest?"` — triggers the clarification branch

---

## Design decisions worth mentioning in interviews

**Why is the Data Fetcher not an LLM call?**
Financial figures must be deterministic. Using an LLM for numbers would risk hallucinated prices. The yfinance service is a clearly-bounded, swappable interface — replacing it with Polygon or Finnhub requires only a new `MarketDataService` implementation.

**Why LangGraph instead of plain function calls?**
LangGraph makes the conditional routing explicit (clarification → early exit, fetch failure → fail node) and produces an inspectable state object. It also enables streaming graph events over SSE with `astream_events`, which powers the real-time UI.

**Why separate prompts into their own module?**
Prompts are first-class artefacts that change independently of agent logic. Keeping them in `prompts/` makes them easy to version, A/B test, and review without reading implementation code.

---

## Resume bullets

- Designed a 3-agent LangGraph pipeline with typed Pydantic v2 handoffs between intent parsing, market data retrieval, and investment insight synthesis
- Built async FastAPI service with OpenAPI, SSE streaming, structured JSON logging, request tracing, and Dockerized deployment
- Separated deterministic data layer (yfinance) from LLM agents to prevent hallucinated financial figures — a conscious architectural boundary
- Added 43 pytest tests covering unit, graph integration, and API layers using mocked LLM/market dependencies and CI via GitHub Actions

---

## Disclaimer

This system is for educational and demonstration purposes only. Generated insights do not constitute financial advice. Always consult a qualified financial advisor before making investment decisions.
