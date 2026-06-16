# Architecture — Mutual Fund FAQ Assistant

This document describes the system architecture for the **Mutual Fund FAQ Assistant**, a facts-only, RAG-based Q&A system for HDFC Mutual Fund schemes. It is derived from [ProblemStatement.md](./ProblemStatement.md).

---

## 1. Design Goals

| Goal | Description |
|------|-------------|
| **Accuracy over intelligence** | Prefer verifiable retrieved facts over speculative LLM output |
| **Source-backed answers** | Every factual response cites exactly one source URL |
| **Compliance-first** | Refuse advisory, comparative, and performance-calculation queries |
| **Lightweight** | Minimal components suitable for a demo / MVP scope |
| **Privacy-safe** | Stateless Q&A; no collection of PAN, Aadhaar, account, OTP, email, or phone data |
| **Transparent** | Short answers with a visible disclaimer and last-updated footer |

---

## 2. High-Level Architecture

```mermaid
flowchart TB
    subgraph UI["Presentation Layer"]
        WEB["Web UI<br/>Chat + Disclaimer + Examples"]
    end

    subgraph API["Application Layer"]
        GATE["API Gateway / Chat Endpoint"]
        QC["Query Classifier<br/>(Advisory vs Factual)"]
        REF["Refusal Handler"]
        RAG["RAG Orchestrator"]
        FMT["Response Formatter<br/>(3 sentences, 1 link, footer)"]
    end

    subgraph DATA["Data Layer"]
        VDB["Vector Store<br/>(Embeddings Index)"]
        META["Document Metadata Store"]
        CORPUS["Curated Corpus<br/>17 Groww URLs"]
    end

    subgraph INGEST["Ingestion (Offline)"]
        SCHED["Daily Scheduler"]
        PIPE["Ingestion Pipeline<br/>Fetch → Chunk → Embed → Index"]
    end

    subgraph EXT["External Services"]
        LLM["LLM<br/>(Generation + Classification)"]
        EMB["Embedding Model"]
    end

    WEB --> GATE
    GATE --> QC
    QC -->|Advisory / Non-factual| REF
    QC -->|Factual| RAG
    RAG --> EMB
    RAG --> VDB
    RAG --> META
    RAG --> LLM
    RAG --> FMT
    REF --> FMT
    FMT --> WEB

    CORPUS -.->|Daily trigger| SCHED
    SCHED --> PIPE
    PIPE --> VDB
    PIPE --> META
```

### Architecture Style

- **Offline ingestion, online query** — Corpus is crawled/parsed and indexed ahead of time; runtime only retrieves and generates.
- **Daily scheduled refresh** — A scheduler triggers the ingestion pipeline once every 24 hours to keep NAV, AUM, fund manager, and scheme facts current.
- **Pipeline with guardrails** — Query classification and response formatting run before and after LLM generation.
- **Stateless API** — No user sessions or PII persistence required.

---

## 3. System Components

### 3.1 Presentation Layer — Web UI

A minimal single-page chat interface.

| Element | Purpose |
|---------|---------|
| Welcome message | Explains facts-only scope and HDFC scheme coverage |
| Chat input | Accepts user questions |
| Example questions (×3) | Pre-filled prompts (scheme fact, fund manager, exit load) |
| Disclaimer banner | **"Facts-only. No investment advice."** — always visible |
| Response panel | Shows answer, single citation link, and footer date |

**Example questions (suggested):**

1. *What is the expense ratio of HDFC Overnight Fund Direct Growth?*
2. *Who manages HDFC Mid Cap Fund Direct Growth?*
3. *What is the exit load on HDFC Liquid Fund Direct Growth?*

---

### 3.2 Application Layer

#### API Gateway / Chat Endpoint

- **Endpoint:** `POST /api/chat`
- **Input:** `{ "question": "string" }`
- **Output:** `{ "answer": "string", "source_url": "string", "last_updated": "YYYY-MM-DD", "type": "answer" | "refusal" }`
- **Behavior:** Validates input length, rejects requests containing PII patterns (PAN, Aadhaar, phone, email), forwards to pipeline.

#### Query Classifier

Runs **before** retrieval to route the request.

| Class | Examples | Action |
|-------|----------|--------|
| **Factual** | Expense ratio, exit load, min SIP, benchmark, fund manager name | Proceed to RAG |
| **Advisory** | "Should I invest?", "Which fund is better?" | Refusal handler |
| **Performance comparison** | "Compare returns of Fund A vs Fund B" | Refusal or factsheet link only |
| **Out of scope** | Unrelated topic, unsupported AMC/scheme | Polite refusal with scope explanation |

**Implementation options:**

- Rule-based keyword/pattern matching (fast, deterministic)
- LLM-based classification with a strict system prompt (more flexible)
- Hybrid: rules first, LLM fallback for edge cases

#### Refusal Handler

Returns a fixed-template polite response when classification detects non-factual intent.

**Refusal response structure:**

1. Acknowledge the question
2. State the facts-only limitation
3. Provide one educational link (e.g., [AMFI](https://www.amfiindia.com/) or [SEBI](https://www.sebi.gov.in/))

No retrieval or generation is performed for refusals.

#### RAG Orchestrator

Core pipeline for factual queries:

```
User Question
    → Query preprocessing (normalize scheme names, expand abbreviations)
    → Embedding generation
    → Vector similarity search (top-k chunks)
    → Metadata filtering (scheme name, section type: fund_management | scheme_details | amc_overview)
    → Context assembly
    → LLM generation (grounded on retrieved chunks only)
    → Response formatter
```

#### Response Formatter

Enforces output contract from the problem statement:

| Rule | Enforcement |
|------|-------------|
| Max 3 sentences | Truncate or re-prompt LLM if exceeded |
| Exactly 1 citation | Select highest-relevance source URL from retrieved chunk metadata |
| Footer | Append `Last updated from sources: <date>` from document metadata |

---

### 3.3 Data Layer

#### Curated Corpus

**AMC:** HDFC Mutual Fund  
**Size:** 17 unique Groww URLs (16 scheme pages + 1 AMC overview)

| Category | Count | Content Types |
|----------|-------|---------------|
| Equity | 8 | NAV, expense ratio, risk, benchmark, holdings, fund management |
| Hybrid & Thematic | 2 | Same as above |
| Debt & Liquid | 6 | Same as above |
| AMC Overview | 1 | AMC-level facts (AUM rank, incorporation date, contact) |

Full URL list is maintained in [ProblemStatement.md](./ProblemStatement.md#1-corpus-definition).

#### Document Metadata Store

Each ingested document/chunk carries structured metadata for filtering and citation:

```json
{
  "doc_id": "hdfc-overnight-fund-direct-growth",
  "source_url": "https://groww.in/mutual-funds/hdfc-overnight-fund-direct-growth",
  "scheme_name": "HDFC Overnight Fund Direct Growth",
  "amc": "HDFC Mutual Fund",
  "category": "Debt",
  "sub_category": "Overnight",
  "section": "fund_management | expense_ratio | exit_load | minimum_investment | benchmark | risk | holdings | amc_overview",
  "last_updated": "2026-06-14",
  "chunk_index": 3
}
```

#### Vector Store

Stores chunk embeddings for semantic retrieval.

| Property | Recommended Value |
|----------|-------------------|
| Index type | Flat or HNSW (for small corpus, flat is sufficient) |
| Embedding dimensions | Depends on model (e.g., 384–1536) |
| Top-k retrieval | 3–5 chunks |
| Similarity metric | Cosine similarity |

For 17 pages, an in-process store (FAISS, Chroma, or similar) is sufficient; no distributed DB is required.

---

### 3.4 Offline Ingestion & Daily Scheduler

Runs outside the chat request path. A **scheduler** fires the ingestion pipeline **once daily**, ensuring NAV, AUM, expense ratio, and fund management data stay current without manual intervention.

| Component | Role |
|-----------|------|
| **Daily Scheduler** | Triggers ingestion at a fixed off-peak time (e.g., 02:00 IST) |
| **Ingestion Pipeline** | Fetch → parse → chunk → embed → persist index (see [§4](#4-data-ingestion-pipeline-offline)) |
| **Ingestion Job Log** | Records run status, per-URL success/failure, and timestamp of last successful refresh |

The chat API is unaffected during ingestion — it continues serving queries from the last successfully persisted index until the new index is written.

---

## 4. Data Ingestion Pipeline (Offline)

Runs separately from the chat API. A **daily scheduler** triggers the full ingestion pipeline automatically; manual runs remain supported for local development and on-demand refreshes.

```mermaid
flowchart LR
    SCHED["Daily Scheduler"] -->|Trigger| RUN["Ingestion Job"]
    URLS["17 Groww URLs"] --> RUN
    RUN --> FETCH["Fetcher / Parser"]
    FETCH --> CLEAN["Text Extraction & Cleaning"]
    CLEAN --> CHUNK["Section-Aware Chunking"]
    CHUNK --> META["Metadata Tagging"]
    META --> EMBED["Embedding Generation"]
    EMBED --> INDEX["Vector Index Build"]
    INDEX --> STORE["Persist Index + Metadata"]
    STORE --> VDB["Vector Store"]
    STORE --> META_STORE["Metadata Store"]
```

### 4.1 Fetcher / Parser

- Fetch HTML from each Groww URL (or use pre-scraped markdown snapshots).
- Strip navigation, ads, and unrelated page chrome.
- Preserve structured sections: scheme overview, minimum investments, exit load, fund management, benchmark, holdings.

### 4.2 Section-Aware Chunking

Generic fixed-size chunking loses context for fund management blocks. Prefer **section-based chunks**:

| Section | Chunk Strategy | Example Content |
|---------|----------------|-----------------|
| `scheme_details` | One chunk per fact group | Expense ratio, NAV, AUM, min SIP |
| `fund_management` | One chunk per fund manager | Name, tenure, education, experience, other schemes |
| `exit_load_tax` | Single chunk | Exit load, stamp duty, tax implications |
| `benchmark_risk` | Single chunk | Benchmark index, riskometer |
| `amc_overview` | Single chunk | AMC rank, total AUM, launch date |

**Suggested chunk size:** 200–500 tokens with section headers prepended for retrieval clarity.

### 4.3 Re-indexing Strategy

| Trigger | Action |
|---------|--------|
| Initial setup | Full ingest of all 17 URLs |
| **Daily scheduler** | Automatic full pipeline run every 24 hours; re-fetch, diff, and update changed chunks |
| Manual update | Re-run ingest for a single URL or full corpus on demand |

Store `last_updated` per document from page content or ingest timestamp.

### 4.4 Daily Scheduler

A dedicated scheduler component triggers the ingestion pipeline **once every day** to keep the vector index and metadata in sync with the latest Groww page content.

| Property | Detail |
|----------|--------|
| **Frequency** | Daily (every 24 hours) |
| **Default run time** | Off-peak hours (e.g., 02:00 IST) to minimize load overlap with chat traffic |
| **Scope** | All 17 corpus URLs — fetch, parse, chunk, embed, and rebuild/update index |
| **Failure handling** | Log errors per URL; retain previous index if a run fails; retry on next scheduled cycle or manual trigger |
| **Chat impact** | Ingestion runs offline; chat API reads the latest successfully persisted index — no downtime required |

**Implementation options:**

| Option | Use case |
|--------|----------|
| **cron** (Linux/macOS) | Simple VM or bare-metal deployment |
| **APScheduler** (Python) | In-process scheduler co-located with the app server |
| **Cloud scheduler** (AWS EventBridge, GCP Cloud Scheduler, Azure Logic Apps) | Managed cloud deployment |
| **Kubernetes CronJob** | Container orchestration environments |

**Scheduler flow:**

```mermaid
sequenceDiagram
    participant S as Daily Scheduler
    participant I as Ingestion Pipeline
    participant C as Corpus (17 URLs)
    participant V as Vector Store
    participant M as Metadata Store

    S->>I: Trigger daily job
    loop Each URL
        I->>C: Fetch & parse
        I->>I: Chunk + tag metadata
    end
    I->>I: Generate embeddings
    I->>V: Update vector index
    I->>M: Update metadata + last_updated
    I-->>S: Job complete / log status
```

**Suggested entry point:** `ingestion/run_ingestion.py` — invoked by the scheduler as a single orchestration script.

---

## 5. RAG Query Flow (Runtime)

```mermaid
sequenceDiagram
    participant U as User
    participant UI as Web UI
    participant API as Chat API
    participant QC as Query Classifier
    participant RAG as RAG Orchestrator
    participant VS as Vector Store
    participant LLM as LLM
    participant FMT as Formatter

    U->>UI: Ask question
    UI->>API: POST /api/chat
    API->>QC: Classify query

    alt Advisory / non-factual
        QC->>FMT: Refusal template
        FMT->>UI: Polite refusal + educational link
    else Factual
        QC->>RAG: Forward question
        RAG->>RAG: Preprocess & embed query
        RAG->>VS: Similarity search (top-k)
        VS-->>RAG: Ranked chunks + metadata
        RAG->>LLM: Generate answer (grounded context only)
        LLM-->>RAG: Draft answer
        RAG->>FMT: Apply 3-sentence / 1-link rules
        FMT->>UI: Final answer + citation + footer
    end
```

### 5.1 Query Preprocessing

- Normalize scheme names (e.g., "HDFC overnight" → "HDFC Overnight Fund Direct Growth").
- Map aliases: "expense ratio" / "TER", "fund manager" / "who manages".
- Extract scheme entity if present; use as metadata filter during retrieval.

### 5.2 Retrieval Strategy

1. **Metadata pre-filter** — If scheme name detected, restrict search to that scheme's chunks.
2. **Semantic search** — Embed question, retrieve top-k by cosine similarity.
3. **Section boost** — Boost chunks whose `section` matches query intent (e.g., `fund_management` for manager queries).
4. **Re-rank** — Optional cross-encoder or keyword overlap re-rank for top results.

### 5.3 Generation Prompt (Grounded)

The LLM receives:

- System prompt enforcing facts-only, no advice, max 3 sentences.
- Retrieved context chunks (only).
- User question.

**Hard constraints in prompt:**

- Answer only from provided context.
- If context is insufficient, say so — do not hallucinate.
- Do not compare funds or compute returns.
- Do not include more than one URL.

### 5.4 Post-Generation Validation

| Check | Action on failure |
|-------|-------------------|
| Sentence count > 3 | Truncate or re-generate |
| No source URL in context | Return "information not found" response |
| Advisory language detected | Route to refusal handler |
| Performance comparison detected | Replace with factsheet link only |

---

## 6. Query Types & Handling Matrix

| Query Type | Example | Handler | Response |
|------------|---------|---------|----------|
| Scheme fact | "What is the min SIP for HDFC Liquid Fund?" | RAG | Factual answer + 1 Groww URL |
| Fund management | "Who manages HDFC Mid Cap Fund?" | RAG (section: fund_management) | Manager name, tenure + 1 URL |
| Fund management | "What other funds does Swapnil Jangam manage?" | RAG (section: fund_management) | List from context + 1 URL |
| Advisory | "Should I invest in HDFC Small Cap?" | Refusal | Polite decline + AMFI/SEBI link |
| Comparison | "Which is better: Mid Cap or Small Cap?" | Refusal | Polite decline + educational link |
| Performance | "What returns did HDFC Overnight give last year?" | Refusal or link-only | Link to scheme page; no return calculation |
| Out of corpus | "Tell me about SBI Bluechip Fund" | Refusal | Scope explanation (HDFC only) |
| PII detected | "My PAN is ABCDE1234F, check my fund" | Block | Do not process; privacy warning |

---

## 7. Response Contract

Every **factual** response must conform to:

```
[Answer — max 3 sentences, grounded in retrieved context]

Source: https://groww.in/mutual-funds/<scheme-slug>

Last updated from sources: 2026-06-14
```

Every **refusal** response must conform to:

```
[Polite explanation — facts-only limitation, no advice]

Learn more: https://www.amfiindia.com/  (or SEBI equivalent)

Last updated from sources: 2026-06-14
```

---

## 8. Technology Stack (Recommended)

Lightweight defaults suitable for MVP:

| Layer | Option A (Python) | Option B (Node.js) |
|-------|-------------------|---------------------|
| **UI** | Streamlit or simple React/Vite SPA | React/Vite SPA |
| **API** | FastAPI | Express / Fastify |
| **Embeddings** | `sentence-transformers` (local) | Same |
| **Vector store** | ChromaDB or FAISS (local) | Same |
| **LLM** | Groq (`llama-3.3-70b-versatile`) / local Ollama | Same |
| **Ingestion** | BeautifulSoup / Playwright + Python scripts | Cheerio / Puppeteer |
| **Config** | `.env` for API keys | Same |

No database server is required for MVP — file-based vector index and JSON metadata are sufficient for 17 URLs.

---

## 9. Project Structure (Suggested)

```
Mutual_fund_MS/
├── ProblemStatement.md
├── Architecture.md
├── README.md
├── data/
│   ├── corpus_urls.json          # 17 URLs with scheme metadata
│   ├── raw/                      # Scraped HTML / markdown per URL
│   ├── processed/                # Cleaned text + chunks
│   └── index/                    # Vector index + metadata JSON
├── ingestion/
│   ├── fetch.py                  # Download / parse Groww pages
│   ├── chunk.py                  # Section-aware chunking
│   ├── index_build.py            # Embed + build vector store
│   ├── run_ingestion.py          # End-to-end ingestion orchestrator (scheduler entry point)
│   └── scheduler.py              # Daily scheduler config (APScheduler / cron wrapper)
├── app/
│   ├── main.py                   # FastAPI / Streamlit entry
│   ├── classifier.py             # Query classification
│   ├── rag.py                    # Retrieval + generation orchestration
│   ├── formatter.py              # 3-sentence / citation / footer enforcement
│   └── refusal.py                # Refusal templates
├── ui/
│   └── chat.html                 # Minimal chat UI (if not using Streamlit)
├── prompts/
│   ├── system.txt                # Facts-only generation prompt
│   └── classify.txt              # Query classification prompt
└── tests/
    ├── test_classifier.py
    ├── test_rag.py
    └── test_formatter.py
```

---

## 10. Deployment Architecture

```mermaid
flowchart TB
    subgraph Client
        BROWSER["Browser"]
    end

    subgraph Server["Single Host (Local / Cloud VM)"]
        APP["App Server<br/>API + UI"]
        INDEX["Local Vector Index<br/>+ Metadata Files"]
        SCHED["Daily Scheduler"]
        INGEST["Ingestion Pipeline"]
    end

    subgraph External
        LLM_API["LLM API"]
        EMB_API["Embedding API<br/>(optional)"]
    end

    BROWSER --> APP
    APP --> INDEX
    APP --> LLM_API
    APP --> EMB_API
    SCHED -->|Daily trigger| INGEST
    INGEST --> INDEX
```

| Environment | Description |
|-------------|-------------|
| **Local dev** | Run ingestion once manually; scheduler optional for testing |
| **Demo deploy** | Single container (Docker) with scheduler + pre-built index |
| **Production** | Daily scheduler enabled; monitoring and rate limiting on chat API |

No user data is stored at rest. Logs should redact any accidental PII in user input.

---

## 11. Security & Privacy

| Requirement | Implementation |
|-------------|----------------|
| No PAN / Aadhaar | Regex block on input; reject before processing |
| No account / OTP / email / phone | Regex block; reject before processing |
| No session storage | Stateless API; no cookies for user identity |
| No advisory output | Classifier + post-generation advisory-language check |
| Source transparency | Hard-require citation URL in every factual response |
| API key safety | Environment variables only; never commit secrets |

---

## 12. Non-Functional Requirements

| Attribute | Target |
|-----------|--------|
| **Latency** | < 5 s per query (including LLM call) |
| **Corpus size** | 17 URLs, ~100–200 chunks total |
| **Availability** | Single-instance MVP; no HA required |
| **Accuracy** | Answers must match retrieved context; no unsourced claims |
| **Maintainability** | Daily scheduler auto-refreshes corpus; manual re-run supported for ad-hoc updates |

---

## 13. Known Limitations

1. **Groww as source** — Pages are used as reference product context, not official AMC/AMFI/SEBI documents. Production use should migrate to official sources.
2. **Corpus freshness** — NAV and AUM change daily; answers reflect the last successful scheduled ingest (up to 24 hours stale if a run fails).
3. **Single AMC** — Only HDFC Mutual Fund schemes in the 17-URL list are supported.
4. **No ELSS in corpus** — ELSS lock-in queries cannot be answered unless an ELSS scheme URL is added.
5. **No statement download guides** — Current corpus lacks dedicated statement/tax download guide pages.
6. **Fund manager overlap** — Managers listed across multiple schemes may require cross-scheme retrieval for "other funds managed" queries.
7. **Performance queries** — System must refuse or redirect; it does not compute returns.

---

## 14. Success Criteria Mapping

| Success Criterion | Architectural Enabler |
|-------------------|----------------------|
| Accurate factual retrieval | Section-aware chunking + metadata filtering + grounded generation |
| Fund management answers | Dedicated `fund_management` chunks per manager |
| Facts-only responses | Query classifier + constrained LLM prompt + post-validation |
| Valid source citations | Metadata store with `source_url` per chunk; formatter enforces single link |
| Advisory refusal | Refusal handler bypasses RAG entirely |
| Clean minimal UI | Single-page chat with disclaimer and 3 example questions |

---

## 15. Future Enhancements

- Replace Groww URLs with official [HDFC Fund](https://www.hdfcfund.com/) factsheets, KIM, and SID documents.
- Add AMFI and SEBI guidance pages for regulatory and educational refusals.
- Ingestion run alerting (notify on scheduler failure or partial URL failures).
- Hybrid retrieval (BM25 + vector) for exact scheme name matching.
- Confidence scoring — abstain when retrieval similarity is below threshold.
- Analytics on query types (no PII) to expand corpus coverage.

---

## 16. Summary

The Mutual Fund FAQ Assistant is a **lightweight, compliance-oriented RAG system** built around a **17-URL HDFC corpus**. A **daily scheduler** triggers an offline ingestion pipeline that produces section-aware chunks with rich metadata; a runtime pipeline classifies queries, retrieves grounded context, generates concise answers, and enforces a strict response contract. Advisory and out-of-scope queries are refused without retrieval. The architecture prioritizes **trust, transparency, and source-backed accuracy** over open-ended conversational ability.
