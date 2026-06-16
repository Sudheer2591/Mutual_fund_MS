# Mutual Fund FAQ Assistant (Facts-Only Q&A)

## Overview

The objective of this project is to build a **facts-only FAQ assistant** for mutual fund schemes, using **Groww** as the reference product context. The assistant will answer objective, verifiable queries related to mutual funds by retrieving information exclusively from official public sources, such as AMC (Asset Management Company) websites, AMFI, and SEBI.

The system must strictly avoid providing investment advice, opinions, or recommendations. Every response must include a single, clear source link and adhere to defined constraints around clarity, accuracy, and compliance.

## Objective

Design and implement a lightweight **Retrieval-Augmented Generation (RAG)**-based assistant that:

- Answers factual queries about mutual fund schemes and fund management details
- Uses a curated corpus of official documents
- Provides concise, source-backed responses

## Target Users

- Retail investors comparing mutual fund schemes
- Customer support and content teams handling repetitive mutual fund queries

## Scope of Work

### 1. Corpus Definition

**Selected AMC:** [HDFC Mutual Fund](https://groww.in/mutual-funds/amc/hdfc-mutual-funds)

The corpus is limited to **17 unique Groww scheme and AMC pages** (no duplicate URLs). Sources are used as the reference product context for factual scheme data, including **fund management** details published on each scheme page (fund manager name, tenure, education, experience, and other schemes managed).

#### Equity Funds (8)

| # | Scheme | URL |
|---|--------|-----|
| 1 | HDFC Mid Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |
| 2 | HDFC Large and Mid Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-large-and-mid-cap-fund-direct-growth |
| 3 | HDFC Small Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth |
| 4 | HDFC Large Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| 5 | HDFC Flexi Cap Direct Plan Growth | https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth |
| 6 | HDFC Nifty Smallcap 250 Index Fund Direct Growth | https://groww.in/mutual-funds/hdfc-nifty-smallcap-250-index-fund-direct-growth |
| 7 | HDFC Housing Opportunities Fund Direct Growth | https://groww.in/mutual-funds/hdfc-housing-opportunities-fund-direct-growth |
| 8 | HDFC Equity Savings Fund Direct Growth | https://groww.in/mutual-funds/hdfc-equity-savings-fund-direct-growth |

#### Hybrid & Thematic Funds (2)

| # | Scheme | URL |
|---|--------|-----|
| 9 | HDFC Arbitrage Fund Direct Growth | https://groww.in/mutual-funds/hdfc-arbitrage-fund-direct-growth |
| 10 | HDFC Monthly Income Plan — Long Term Plan Direct Growth | https://groww.in/mutual-funds/hdfc-monthly-i-come-plan-long-term-plan-direct-growth |

#### Debt & Liquid Funds (6)

| # | Scheme | URL |
|---|--------|-----|
| 11 | HDFC Liquid Fund Direct Growth | https://groww.in/mutual-funds/hdfc-liquid-fund-direct-growth |
| 12 | HDFC Money Market Fund Direct Growth | https://groww.in/mutual-funds/hdfc-money-market-fund-direct-growth |
| 13 | HDFC Ultra Short Term Fund Direct Growth | https://groww.in/mutual-funds/hdfc-ultra-short-term-fund-direct-growth |
| 14 | HDFC Banking and PSU Debt Fund Direct Growth | https://groww.in/mutual-funds/hdfc-banking-and-psu-debt-fund-direct-growth |
| 15 | HDFC Income Fund Direct Growth | https://groww.in/mutual-funds/hdfc-i-come-fund-direct-growth |
| 16 | HDFC Overnight Fund Direct Growth | https://groww.in/mutual-funds/hdfc-overnight-fund-direct-growth |

#### AMC Overview (1)

| # | Page | URL |
|---|------|-----|
| 17 | HDFC Mutual Fund (AMC) | https://groww.in/mutual-funds/amc/hdfc-mutual-funds |

### 2. FAQ Assistant Requirements

The assistant must answer **facts-only** queries, such as:

**Scheme details**

- Expense ratio of a scheme
- Exit load details
- Minimum SIP amount
- ELSS lock-in period
- Riskometer classification
- Benchmark index
- Process to download statements or capital gains reports

**Fund management**

- Who manages a given scheme
- Fund manager tenure (start date / current period)
- Fund manager education and professional qualifications
- Fund manager prior work experience
- Other schemes managed by the same fund manager

Each response must ensure:

| Requirement | Detail |
|-------------|--------|
| Length | Maximum of **3 sentences** |
| Citation | Exactly **one** source link |
| Footer | `Last updated from sources: <date>` |

### 3. Refusal Handling

The assistant must refuse non-factual or advisory queries, such as:

- *"Should I invest in this fund?"*
- *"Which fund is better?"*

Refusal responses should:

- Be polite and clearly worded
- Reinforce the facts-only limitation
- Provide a relevant educational link (e.g., AMFI or SEBI resource)

### 4. User Interface (Minimal)

The solution should include a simple interface with:

- A welcome message
- Three example questions
- A visible disclaimer: **"Facts-only. No investment advice."**

## Constraints

### Data and Sources

- Use only official public sources (AMC, AMFI, SEBI)
- Do not use third-party blogs or aggregator websites

### Privacy and Security

Do not collect, store, or process:

- PAN or Aadhaar numbers
- Account numbers
- OTPs
- Email addresses or phone numbers

### Content Restrictions

- No investment advice or recommendations
- No performance comparisons or return calculations
- For performance-related queries, provide a link to the official factsheet only

### Transparency

- Responses must be short, factual, and verifiable
- Every answer must include a source link and last updated date

## Expected Deliverables

### README Document

- Setup instructions
- Selected AMC and schemes
- Architecture overview (RAG approach)
- Known limitations

### Disclaimer Snippet

> Facts-only. No investment advice.

## Success Criteria

- Accurate retrieval of factual mutual fund and fund management information
- Strict adherence to facts-only responses
- Consistent inclusion of valid source citations
- Proper refusal of advisory queries
- Clean, minimal, and user-friendly interface

## Summary

The goal is to build a **trustworthy, transparent, and compliant** mutual fund FAQ assistant that prioritizes accuracy over intelligence. The system should ensure that users receive only verified, source-backed financial information, without any advisory bias or speculative content.
