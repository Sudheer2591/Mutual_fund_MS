# HDFC Mutual Fund FAQ Assistant

A **facts-only** Retrieval-Augmented Generation (RAG) chatbot for **HDFC Mutual Fund** schemes. It answers objective questions (expense ratio, fund managers, exit load, benchmark, etc.) using curated Groww source pages — never investment advice.

**Facts-only. No investment advice.**

---

## Prerequisites

| Requirement | Version / notes |
|-------------|-----------------|
| Python | 3.12+ recommended (3.11+ supported) |
| pip | Latest |
| Groq API key | Required for LLM answers ([console.groq.com](https://console.groq.com)) |
| Network | Required for first-time ingestion (Groww fetch) |
| Docker (optional) | Docker Engine 24+ and Docker Compose v2 |

---

## Installation

### Local setup

```bash
git clone https://github.com/sudheerpadmannagari/Mutual_fund_MS.git
cd Mutual_fund_MS

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
# Edit .env and set GROQ_API_KEY=your-key-here
```

### Docker setup

```bash
git clone https://github.com/sudheerpadmannagari/Mutual_fund_MS.git
cd Mutual_fund_MS

cp .env.example .env
# Edit .env and set GROQ_API_KEY=your-key-here

docker compose up --build -d
```

Open **http://localhost:8000** for the chat UI.

On first start, the container runs ingestion and builds the vector index automatically (may take several minutes). Monitor with:

```bash
docker compose logs -f mf-assistant
curl http://localhost:8000/health
```

---

## Environment variables

Copy `.env.example` to `.env` and configure:

| Variable | Default | Description |
|----------|---------|-------------|
| `GROQ_API_KEY` | — | **Required.** Groq API key for LLM generation |
| `GROQ_MODEL` | `llama-3.3-70b-versatile` | Groq chat model |
| `LLM_PROVIDER` | `groq` | `groq` or `ollama` |
| `SENTENCE_TRANSFORMER_MODEL` | `all-MiniLM-L6-v2` | Local embedding model |
| `TOP_K` | `5` | Retrieval chunk count |
| `MAX_SENTENCES` | `3` | Max sentences per answer |
| `API_HOST` / `API_PORT` | `0.0.0.0` / `8000` | Server bind address |
| `MAX_QUESTION_LENGTH` | `1000` | Max characters per question |
| `RATE_LIMIT_ENABLED` | `true` | Enable `/api/chat` rate limiting |
| `RATE_LIMIT_PER_MINUTE` | `30` | Requests per IP per minute |
| `SCHEDULER_ENABLED` | `true` | Daily corpus refresh with API |
| `SCHEDULER_HOUR` | `10` | Scheduler hour (24h, IST) |
| `SCHEDULER_MINUTE` | `0` | Scheduler minute |
| `SCHEDULER_TIMEZONE` | `Asia/Kolkata` | Scheduler timezone |

---

## First-time ingestion

Before chatting locally, fetch Groww pages, chunk them, and build the vector index:

```bash
# Full pipeline: fetch → chunk → index
python ingestion/run_ingestion.py --force --with-index

# Or step by step:
python ingestion/run_ingestion.py --force
python ingestion/index_build.py --atomic
```

Ingestion writes:

- `data/raw/` — parsed JSON per URL
- `data/processed/` — section-tagged chunks
- `data/index/` — ChromaDB vector store

---

## Starting the API and UI

```bash
python -m app.main
```

| Endpoint | Method | Description |
|----------|--------|-------------|
| `http://localhost:8000/` | GET | Chat UI |
| `http://localhost:8000/health` | GET | Health + index status |
| `http://localhost:8000/api/chat` | POST | Chat API |

### API example

```bash
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"question": "What is the expense ratio of HDFC Overnight Fund Direct Growth?"}'
```

Response shape:

```json
{
  "answer": "…\n\nLast updated from sources: 2026-06-14",
  "source_url": "https://groww.in/mutual-funds/hdfc-overnight-fund-direct-growth",
  "last_updated": "2026-06-14",
  "type": "answer"
}
```

Response types: `answer`, `refusal`, `pii_block`, `not_found`, `error`.

---

## Daily scheduler

The app refreshes corpus data daily so NAV, AUM, and fund manager details stay current.

| Step | Action |
|------|--------|
| 1 | APScheduler fires daily at **10:00 IST** (configurable) |
| 2 | `run_ingestion.py --force` re-fetches all 17 Groww URLs |
| 3 | New index is built in `data/index_staging/` |
| 4 | On success, staging is **atomically swapped** into `data/index/` |
| 5 | Previous index kept in `data/index_previous/` as backup |
| 6 | On failure, live index is untouched — chat keeps serving |

The scheduler starts automatically with the API when `SCHEDULER_ENABLED=true`.

### Manual scheduler commands

```bash
python ingestion/scheduler.py --run-now    # ingest + atomic index rebuild now
python ingestion/scheduler.py --daemon     # standalone scheduler process
```

### Cron alternative

```cron
# Daily at 10:00 IST
0 10 * * * cd /path/to/Mutual_fund_MS && .venv/bin/python ingestion/scheduler.py --run-now >> logs/scheduler.log 2>&1
```

Set `SCHEDULER_ENABLED=false` when using cron to avoid duplicate runs.

---

## Selected AMC and corpus

**AMC:** [HDFC Mutual Fund](https://groww.in/mutual-funds/amc/hdfc-mutual-funds)

**Corpus:** 17 Groww URLs (16 Direct Growth schemes + 1 AMC overview page)

| # | Scheme | Category |
|---|--------|----------|
| 1 | [HDFC Mid Cap Fund Direct Growth](https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth) | Equity / Mid Cap |
| 2 | [HDFC Large and Mid Cap Fund Direct Growth](https://groww.in/mutual-funds/hdfc-large-and-mid-cap-fund-direct-growth) | Equity / Large & Mid Cap |
| 3 | [HDFC Small Cap Fund Direct Growth](https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth) | Equity / Small Cap |
| 4 | [HDFC Large Cap Fund Direct Growth](https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth) | Equity / Large Cap |
| 5 | [HDFC Flexi Cap Direct Plan Growth](https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth) | Equity / Flexi Cap |
| 6 | [HDFC Nifty Smallcap 250 Index Fund Direct Growth](https://groww.in/mutual-funds/hdfc-nifty-smallcap-250-index-fund-direct-growth) | Equity / Index |
| 7 | [HDFC Housing Opportunities Fund Direct Growth](https://groww.in/mutual-funds/hdfc-housing-opportunities-fund-direct-growth) | Equity / Thematic |
| 8 | [HDFC Equity Savings Fund Direct Growth](https://groww.in/mutual-funds/hdfc-equity-savings-fund-direct-growth) | Hybrid / Equity Savings |
| 9 | [HDFC Arbitrage Fund Direct Growth](https://groww.in/mutual-funds/hdfc-arbitrage-fund-direct-growth) | Hybrid / Arbitrage |
| 10 | [HDFC Monthly Income Plan — Long Term Plan Direct Growth](https://groww.in/mutual-funds/hdfc-monthly-i-come-plan-long-term-plan-direct-growth) | Hybrid / MIP |
| 11 | [HDFC Liquid Fund Direct Growth](https://groww.in/mutual-funds/hdfc-liquid-fund-direct-growth) | Debt / Liquid |
| 12 | [HDFC Money Market Fund Direct Growth](https://groww.in/mutual-funds/hdfc-money-market-fund-direct-growth) | Debt / Money Market |
| 13 | [HDFC Ultra Short Term Fund Direct Growth](https://groww.in/mutual-funds/hdfc-ultra-short-term-fund-direct-growth) | Debt / Ultra Short |
| 14 | [HDFC Banking and PSU Debt Fund Direct Growth](https://groww.in/mutual-funds/hdfc-banking-and-psu-debt-fund-direct-growth) | Debt / Banking & PSU |
| 15 | [HDFC Income Fund Direct Growth](https://groww.in/mutual-funds/hdfc-i-come-fund-direct-growth) | Debt / Income |
| 16 | [HDFC Overnight Fund Direct Growth](https://groww.in/mutual-funds/hdfc-overnight-fund-direct-growth) | Debt / Overnight |
| 17 | [HDFC Mutual Fund (AMC overview)](https://groww.in/mutual-funds/amc/hdfc-mutual-funds) | AMC |

Full manifest: [`data/corpus_urls.json`](data/corpus_urls.json)

---

## Architecture

High-level RAG pipeline:

```
User question
    → PII guard → Query classifier (factual / advisory / performance / …)
    → [factual] Preprocess + embed → ChromaDB retrieval (top-k, section boost)
    → Groq LLM (grounded, max 3 sentences) → Formatter + citation
    → JSON response + Groww source URL
```

**Stack:** Python · FastAPI · ChromaDB · sentence-transformers · Groq · APScheduler · vanilla HTML/JS UI

Detailed design: [Architecture.md](Architecture.md)

### Project layout

```
Mutual_fund_MS/
├── app/              # RAG pipeline, API, classifier, retrieval
├── ingestion/        # Fetch, chunk, index build, scheduler
├── prompts/          # LLM system + classify prompts
├── ui/               # Chat UI (chat.html, style.css)
├── data/             # Corpus manifest, raw/processed/index artifacts
├── tests/            # Unit, integration, golden Q&A tests
├── Dockerfile
└── docker-compose.yml
```

---

## Known limitations

1. **Groww sources only** — Not official HDFC/AMFI/SEBI documents; page structure changes can break ingestion.
2. **No ELSS / tax-saver schemes** — ELSS lock-in questions are refused.
3. **Direct Growth only** — Regular plan, IDCW, and dividend options are out of scope.
4. **No statement download guides** — Capital gains statements and account guides are not in the corpus.
5. **Up to 24h staleness** — Data refreshes once daily via scheduler; intraday NAV changes may lag.
6. **No performance calculations** — Return/CAGR questions receive a link-only refusal.
7. **HDFC only** — Questions about other AMCs (SBI, ICICI, etc.) are refused.
8. **Groq dependency** — Factual answers require a valid `GROQ_API_KEY` (or Ollama fallback).

---

## Testing

```bash
pytest tests/ -v                              # full suite + coverage (≥80%)
pytest tests/test_golden_qa.py -v             # golden Q&A compliance
pytest tests/ -m "not integration"            # skip live Groww fetches
```

Manual QA: [docs/QA_CHECKLIST.md](docs/QA_CHECKLIST.md)

---

## Docker reference

```bash
docker compose up --build -d       # start
docker compose logs -f             # logs
docker compose down                # stop
docker compose down -v             # stop + remove data volume
```

The `mf-data` volume persists `data/raw`, `data/processed`, and `data/index` across restarts.

---

## Disclaimer

**Facts-only. No investment advice.**

This assistant provides factual information retrieved from published Groww source pages for HDFC Mutual Fund schemes. It does not provide investment recommendations, portfolio advice, performance opinions, or personalized financial guidance. Always verify facts on official AMC/AMFI/SEBI sources before making financial decisions.
