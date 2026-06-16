# Implementation Plan — Mutual Fund FAQ Assistant

This document defines a **phase-wise implementation plan** for the Mutual Fund FAQ Assistant. It is derived from [ProblemStatement.md](./ProblemStatement.md) and [Architecture.md](./Architecture.md).

---

## Overview

| Item | Detail |
|------|--------|
| **Project** | Facts-only RAG FAQ assistant for HDFC Mutual Fund schemes |
| **Corpus** | 17 unique Groww URLs (16 schemes + 1 AMC page) |
| **Architecture** | Offline ingestion + online RAG query pipeline + daily scheduler |
| **Primary stack (recommended)** | Python, FastAPI, ChromaDB/FAISS, Groq LLM, sentence-transformers, Streamlit or React UI |

### Implementation Phases at a Glance

```mermaid
gantt
    title Phase-wise Implementation Timeline
    dateFormat  YYYY-MM-DD
    section Foundation
    Phase 1 - Project Setup           :p1, 2026-06-16, 2d
    section Data
    Phase 2 - Corpus & Ingestion      :p2, after p1, 4d
    Phase 3 - Vector Index            :p3, after p2, 3d
    section Application
    Phase 4 - RAG Pipeline            :p4, after p3, 5d
    Phase 5 - API & UI                :p5, after p4, 4d
    section Operations
    Phase 6 - Scheduler               :p6, after p5, 2d
    section Quality
    Phase 7 - Testing & Compliance    :p7, after p6, 3d
    Phase 8 - Deployment & Docs       :p8, after p7, 2d
```

> Timeline above is indicative (~25 working days). Adjust based on team size and tooling choices.

---

## Phase 1 — Project Setup & Foundation

**Goal:** Establish repository structure, dependencies, configuration, and shared conventions before any feature work.

### Tasks

| # | Task | Output |
|---|------|--------|
| 1.1 | Initialize project repository and folder structure per [Architecture.md §9](./Architecture.md#9-project-structure-suggested) | `Mutual_fund_MS/` scaffold |
| 1.2 | Set up Python virtual environment and `requirements.txt` (FastAPI, ChromaDB/FAISS, BeautifulSoup/Playwright, sentence-transformers, Groq SDK, APScheduler) | Dependency lockfile |
| 1.3 | Create `.env.example` for Groq API key, embedding config, scheduler time | Config template |
| 1.4 | Add `.gitignore` (exclude `.env`, `data/raw/`, `data/index/`, `__pycache__/`) | Secrets and data excluded from VCS |
| 1.5 | Create `data/corpus_urls.json` with all 17 URLs and scheme metadata (name, category, slug) | Canonical corpus manifest |
| 1.6 | Define shared config module (`app/config.py`) for paths, model names, top-k, max sentences | Centralized settings |

### Deliverables

- Runnable empty project skeleton
- `corpus_urls.json` populated from [ProblemStatement.md §1](./ProblemStatement.md#1-corpus-definition)

### Acceptance Criteria

- [ ] Project installs with a single `pip install -r requirements.txt`
- [ ] All 17 URLs present in `corpus_urls.json` with no duplicates
- [ ] Config loads from environment without hardcoded secrets

### Dependencies

None — starting phase.

---

## Phase 2 — Corpus Fetching & Ingestion Pipeline

**Goal:** Build the offline pipeline to fetch, parse, clean, and chunk all 17 Groww pages into structured, section-tagged documents.

### Tasks

| # | Task | Output |
|---|------|--------|
| 2.1 | Implement `ingestion/fetch.py` — HTTP fetch or Playwright for Groww pages | Raw HTML/markdown in `data/raw/` |
| 2.2 | Implement HTML parser — strip nav, ads, footers; extract scheme sections | Clean text per URL |
| 2.3 | Implement `ingestion/chunk.py` — section-aware chunking | Chunks in `data/processed/` |
| 2.4 | Tag chunks with metadata: `doc_id`, `source_url`, `scheme_name`, `section`, `category`, `last_updated` | Metadata JSON per chunk |
| 2.5 | Implement section extractors for: `scheme_details`, `fund_management`, `exit_load_tax`, `benchmark_risk`, `amc_overview`, `holdings` | All required sections covered |
| 2.6 | Implement `ingestion/run_ingestion.py` — orchestrate fetch → chunk → save for all 17 URLs | Single CLI entry point |
| 2.7 | Add per-URL error handling and ingestion job log | `data/ingestion_log.json` |

### Section-Aware Chunking Targets

| Section | Must capture |
|---------|--------------|
| `scheme_details` | Expense ratio, NAV, AUM, min SIP, min lumpsum |
| `fund_management` | Manager name, tenure, education, experience, other schemes |
| `exit_load_tax` | Exit load, stamp duty, tax implications |
| `benchmark_risk` | Benchmark index, riskometer |
| `amc_overview` | AMC rank, total AUM, incorporation date |

### Deliverables

- `ingestion/fetch.py`, `ingestion/chunk.py`, `ingestion/run_ingestion.py`
- Processed chunks for all 17 URLs (~100–200 chunks total)

### Acceptance Criteria

- [ ] All 17 URLs fetch successfully (or fail gracefully with logged errors)
- [ ] Fund management chunks exist for every scheme page that lists managers
- [ ] Each chunk has complete metadata including `source_url` and `section`
- [ ] `python ingestion/run_ingestion.py` runs end-to-end without manual steps

### Dependencies

Phase 1 complete.

---

## Phase 3 — Vector Index & Retrieval Layer

**Goal:** Embed chunked corpus, build a searchable vector index, and implement retrieval with metadata filtering.

### Tasks

| # | Task | Output |
|---|------|--------|
| 3.1 | Implement `ingestion/index_build.py` — generate embeddings and persist to ChromaDB/FAISS | `data/index/` vector store |
| 3.2 | Persist chunk metadata alongside embeddings for citation and filtering | Metadata store |
| 3.3 | Implement retrieval module (`app/retrieval.py`) — cosine similarity search, top-k=3–5 | Retrieval function |
| 3.4 | Add metadata pre-filter by scheme name when detected in query | Scoped retrieval |
| 3.5 | Add section boost for query intent (e.g., `fund_management` for manager queries) | Improved recall |
| 3.6 | Implement query preprocessing — scheme name normalization, alias mapping | `app/preprocess.py` |
| 3.7 | Write retrieval smoke tests against known questions | Test cases in `tests/test_retrieval.py` |

### Deliverables

- Built vector index from Phase 2 chunks
- `app/retrieval.py` and `app/preprocess.py`

### Acceptance Criteria

- [ ] Index rebuilds deterministically from processed chunks
- [ ] "Expense ratio of HDFC Overnight Fund" retrieves `scheme_details` chunks for correct scheme
- [ ] "Who manages HDFC Mid Cap Fund?" retrieves `fund_management` chunks
- [ ] Retrieval latency < 500 ms (excluding embedding API call)

### Dependencies

Phase 2 complete.

---

## Phase 4 — RAG Application Layer

**Goal:** Implement query classification, refusal handling, grounded LLM generation, and response formatting to meet the facts-only contract.

### Tasks

| # | Task | Output |
|---|------|--------|
| 4.1 | Write `prompts/system.txt` — facts-only, max 3 sentences, no advice, context-only | Generation prompt |
| 4.2 | Write `prompts/classify.txt` — classify factual vs advisory vs performance vs out-of-scope | Classification prompt |
| 4.3 | Implement `app/classifier.py` — hybrid rules + LLM classification | Query router |
| 4.4 | Implement `app/refusal.py` — polite refusal templates with AMFI/SEBI educational link | Refusal responses |
| 4.5 | Implement `app/rag.py` — orchestrate preprocess → retrieve → generate | RAG orchestrator |
| 4.6 | Implement `app/formatter.py` — enforce 3 sentences, 1 citation, footer date | Response contract |
| 4.7 | Implement post-generation validation — advisory language check, sentence count, citation presence | Guardrail layer |
| 4.8 | Handle edge cases: insufficient context, out-of-corpus scheme, performance queries (link-only) | Edge case handlers |
| 4.9 | Implement PII detection regex — block PAN, Aadhaar, phone, email, account, OTP in input | Privacy guard |

### Query Handling Checklist

| Query type | Expected behavior |
|------------|-------------------|
| Scheme fact | RAG answer + 1 Groww URL |
| Fund management | RAG answer from `fund_management` section + 1 URL |
| Advisory | Refusal + AMFI/SEBI link |
| Comparison | Refusal + educational link |
| Performance | Refusal or factsheet link only — no return calculation |
| Out of corpus (non-HDFC) | Scope explanation refusal |
| PII in input | Block with privacy warning |

### Deliverables

- `app/classifier.py`, `app/refusal.py`, `app/rag.py`, `app/formatter.py`
- `prompts/system.txt`, `prompts/classify.txt`

### Acceptance Criteria

- [ ] Factual queries return grounded answers with exactly 1 source link
- [ ] Answers are ≤ 3 sentences
- [ ] Footer includes `Last updated from sources: <date>`
- [ ] Advisory queries never trigger RAG retrieval
- [ ] "Should I invest in HDFC Small Cap?" returns polite refusal
- [ ] PII patterns are rejected before processing

### Dependencies

Phase 3 complete.

---

## Phase 5 — API & Web UI

**Goal:** Expose the RAG pipeline via a chat API and deliver the minimal user interface required by the problem statement.

### Tasks

| # | Task | Output |
|---|------|--------|
| 5.1 | Implement `app/main.py` — FastAPI app with `POST /api/chat` | Chat API endpoint |
| 5.2 | Define request/response schema: `{ question }` → `{ answer, source_url, last_updated, type }` | API contract |
| 5.3 | Add input validation — max length, empty check, PII block | API guardrails |
| 5.4 | Add health check endpoint `GET /health` | Ops readiness |
| 5.5 | Build minimal UI — Streamlit app or `ui/chat.html` + static assets | Chat interface |
| 5.6 | UI: welcome message explaining facts-only HDFC scope | Onboarding text |
| 5.7 | UI: three example question buttons | Pre-filled prompts |
| 5.8 | UI: persistent disclaimer banner — **"Facts-only. No investment advice."** | Compliance visibility |
| 5.9 | UI: render answer, source link, and footer date | Response display |
| 5.10 | Connect UI to `/api/chat` | End-to-end user flow |

### Example Questions (UI)

1. *What is the expense ratio of HDFC Overnight Fund Direct Growth?*
2. *Who manages HDFC Mid Cap Fund Direct Growth?*
3. *What is the exit load on HDFC Liquid Fund Direct Growth?*

### Deliverables

- FastAPI chat API
- Minimal web UI (Streamlit or React/Vite SPA)

### Acceptance Criteria

- [ ] User can ask a question and receive a formatted response in the UI
- [ ] Disclaimer is always visible
- [ ] Three example questions populate the chat input on click
- [ ] API response time < 5 s per query (including LLM call)
- [ ] No user data persisted between sessions

### Dependencies

Phase 4 complete.

---

## Phase 6 — Daily Scheduler & Automation

**Goal:** Automate daily corpus refresh so NAV, AUM, and fund management data stay current without manual intervention.

### Tasks

| # | Task | Output |
|---|------|--------|
| 6.1 | Implement `ingestion/scheduler.py` — APScheduler or cron wrapper | Scheduler module |
| 6.2 | Configure daily trigger at off-peak time (e.g., 02:00 IST) | Scheduled job |
| 6.3 | Wire scheduler to invoke `ingestion/run_ingestion.py` → `index_build.py` | Automated pipeline |
| 6.4 | Implement atomic index swap — write new index, then replace; retain previous on failure | Zero-downtime update |
| 6.5 | Log run status: start time, end time, per-URL success/failure, chunk count | `data/ingestion_log.json` |
| 6.6 | Add manual trigger CLI: `python ingestion/run_ingestion.py --force` | Dev/ops override |
| 6.7 | Document cron alternative for bare-metal deployment | README scheduler section |

### Scheduler Properties

| Property | Value |
|----------|-------|
| Frequency | Daily (every 24 hours) |
| Scope | All 17 URLs |
| Failure handling | Retain previous index; retry next cycle |
| Chat impact | None — API reads last successful index |

### Deliverables

- `ingestion/scheduler.py`
- Documented cron/APScheduler setup

### Acceptance Criteria

- [ ] Scheduler fires ingestion pipeline automatically once per day
- [ ] Failed URL does not corrupt existing index
- [ ] Chat API continues serving during ingestion
- [ ] `last_updated` metadata reflects latest successful run
- [ ] Manual re-run works independently of scheduler

### Dependencies

Phase 2 and Phase 3 complete (Phase 5 can run in parallel).

---

## Phase 7 — Testing, Security & Compliance Validation

**Goal:** Validate correctness, compliance behavior, and privacy guards against the problem statement success criteria.

### Tasks

| # | Task | Output |
|---|------|--------|
| 7.1 | Unit tests: classifier routes advisory vs factual correctly | `tests/test_classifier.py` |
| 7.2 | Unit tests: formatter enforces 3 sentences, 1 link, footer | `tests/test_formatter.py` |
| 7.3 | Integration tests: RAG end-to-end for scheme fact and fund management queries | `tests/test_rag.py` |
| 7.4 | Integration tests: refusal paths for advisory, comparison, performance | `tests/test_refusal.py` |
| 7.5 | Retrieval accuracy tests — 10+ golden Q&A pairs with expected source URLs | `tests/test_golden_qa.py` |
| 7.6 | PII block tests — PAN, Aadhaar, phone, email patterns rejected | `tests/test_pii.py` |
| 7.7 | Ingestion tests — all 17 URLs produce valid chunks | `tests/test_ingestion.py` |
| 7.8 | Manual QA checklist against [ProblemStatement.md success criteria](./ProblemStatement.md#success-criteria) | QA sign-off sheet |

### Golden Q&A Test Cases (Minimum Set)

| Question | Expected |
|----------|----------|
| What is the expense ratio of HDFC Overnight Fund Direct Growth? | Factual answer + Groww URL |
| Who manages HDFC Mid Cap Fund Direct Growth? | Manager name + tenure + URL |
| What is the minimum SIP for HDFC Liquid Fund Direct Growth? | ₹ amount + URL |
| What is the exit load on HDFC Liquid Fund Direct Growth? | Nil or factual value + URL |
| What is the benchmark of HDFC Overnight Fund Direct Growth? | Index name + URL |
| Should I invest in HDFC Small Cap Fund? | Refusal + educational link |
| Which is better: HDFC Mid Cap or Small Cap? | Refusal |
| What returns did HDFC Overnight give last year? | Refusal or link-only |
| Tell me about SBI Bluechip Fund | Out-of-scope refusal |
| My PAN is ABCDE1234F | PII block |

### Deliverables

- Test suite with ≥ 80% coverage on core modules
- Manual QA checklist completed

### Acceptance Criteria

- [ ] All golden Q&A tests pass
- [ ] No advisory language in factual response outputs
- [ ] Every factual response has exactly one citation
- [ ] PII inputs are blocked before RAG pipeline
- [ ] All problem statement success criteria verified

### Dependencies

Phases 4, 5, and 6 complete.

---

## Phase 8 — Deployment & Documentation

**Goal:** Package the application for demo/production deployment and deliver all required documentation.

### Tasks

| # | Task | Output |
|---|------|--------|
| 8.1 | Write `README.md` — setup, run, ingest, scheduler, API usage | Setup guide |
| 8.2 | Document selected AMC, 17 schemes, and corpus URL list | README corpus section |
| 8.3 | Document architecture overview with link to [Architecture.md](./Architecture.md) | README architecture section |
| 8.4 | Document known limitations (Groww sources, no ELSS, no statement guides, 24h staleness) | README limitations |
| 8.5 | Add disclaimer snippet: **"Facts-only. No investment advice."** | README + UI |
| 8.6 | Create `Dockerfile` — app + pre-built index + scheduler | Container image |
| 8.7 | Create `docker-compose.yml` — single-service deploy with volume for index | Local/cloud deploy |
| 8.8 | Verify fresh clone → install → ingest → run → chat flow works | End-to-end smoke test |
| 8.9 | Optional: add basic rate limiting on `/api/chat` | Production hardening |

### README Required Sections

1. Prerequisites and installation
2. Environment variables
3. First-time ingestion (`run_ingestion.py`)
4. Starting the API and UI
5. Enabling the daily scheduler
6. Selected AMC and scheme list
7. Architecture summary (RAG approach)
8. Known limitations
9. Disclaimer

### Deliverables

- `README.md`
- `Dockerfile` and `docker-compose.yml`
- Deployed demo instance (local or cloud VM)

### Acceptance Criteria

- [ ] New developer can set up and run the app from README alone
- [ ] Docker container starts API, UI, and scheduler successfully
- [ ] All expected deliverables from [ProblemStatement.md §Expected Deliverables](./ProblemStatement.md#expected-deliverables) are complete
- [ ] Disclaimer visible in UI and documented in README

### Dependencies

Phase 7 complete.

---

## Phase Dependency Map

```mermaid
flowchart LR
    P1["Phase 1<br/>Setup"] --> P2["Phase 2<br/>Ingestion"]
    P2 --> P3["Phase 3<br/>Vector Index"]
    P3 --> P4["Phase 4<br/>RAG Layer"]
    P4 --> P5["Phase 5<br/>API & UI"]
    P2 --> P6["Phase 6<br/>Scheduler"]
    P3 --> P6
    P5 --> P7["Phase 7<br/>Testing"]
    P6 --> P7
    P7 --> P8["Phase 8<br/>Deploy & Docs"]
```

---

## Success Criteria Traceability

| Problem Statement Criterion | Implemented In |
|----------------------------|----------------|
| Accurate factual retrieval | Phase 2, 3, 4 |
| Fund management answers | Phase 2 (chunking), Phase 3 (section boost), Phase 4 (RAG) |
| Facts-only responses | Phase 4 (classifier, prompts, formatter) |
| Valid source citations | Phase 2 (metadata), Phase 4 (formatter) |
| Advisory refusal | Phase 4 (classifier, refusal handler) |
| Clean minimal UI | Phase 5 |
| Daily data freshness | Phase 6 |
| Privacy (no PII) | Phase 4 (PII guard), Phase 5 (stateless API) |
| README & disclaimer | Phase 8 |

---

## Risk Register

| Risk | Impact | Mitigation | Phase |
|------|--------|------------|-------|
| Groww page structure changes | Ingestion breaks | Robust selectors; per-URL error logging; manual re-run | 2, 6 |
| LLM hallucination | Incorrect facts | Grounded prompts; post-validation; abstain on low retrieval score | 4 |
| Rate limiting on Groww fetch | Incomplete corpus | Retry with backoff; stagger URL fetches | 2, 6 |
| Fund manager listed across schemes | Incomplete "other funds" answer | Cross-scheme retrieval without scheme filter | 3, 4 |
| No ELSS in corpus | Cannot answer ELSS lock-in | Document limitation; add URL in future | 8 |
| Scheduler failure overnight | Stale data up to 48h | Retain last good index; alert on failure (future) | 6 |
| Performance queries | Compliance breach | Classifier + link-only fallback | 4, 7 |

---

## Optional Post-MVP Enhancements

These are **out of scope** for the initial 8-phase plan but aligned with [Architecture.md §15](./Architecture.md#15-future-enhancements):

1. Replace Groww URLs with official HDFC/AMFI/SEBI documents
2. Add ELSS scheme and statement download guide URLs to corpus
3. Hybrid retrieval (BM25 + vector)
4. Confidence scoring with abstain on low similarity
5. Ingestion failure alerting (email/Slack)
6. Query analytics (no PII) for corpus gap analysis

---

## Summary

| Phase | Focus | Key Output |
|-------|-------|------------|
| **1** | Project setup | Repo scaffold, corpus manifest, config |
| **2** | Ingestion pipeline | Fetch, parse, section-aware chunks for 17 URLs |
| **3** | Vector index | Embeddings, retrieval with metadata filtering |
| **4** | RAG layer | Classifier, refusal, grounded generation, formatter |
| **5** | API & UI | Chat endpoint, minimal UI with disclaimer |
| **6** | Daily scheduler | Automated 24h corpus refresh |
| **7** | Testing & compliance | Golden Q&A, PII guards, success criteria validation |
| **8** | Deployment & docs | README, Docker, demo deploy |

Following these eight phases delivers a **compliant, source-backed, facts-only mutual fund FAQ assistant** that meets all requirements in [ProblemStatement.md](./ProblemStatement.md) and implements the architecture defined in [Architecture.md](./Architecture.md).
