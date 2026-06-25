# CIVIC-002 Rev A — Cost Model
**Date:** 2026-06-25
**Status:** Model only — figures are calculated, not measured. Validate with real usage data after first month.

---

## What costs money

Three line items, in order of materiality:

1. **LLM inference** — summarising bills and agenda items
2. **Hosting** — database, compute, storage
3. **Adapter maintenance** — engineering time (not modelled here; named as a constraint)

This model covers (1) and (2) only.

---

## LLM inference model

### Model choice

`claude-haiku-4-5-20251001` for throughput and cost.
Escalation path: `claude-sonnet-4-6` for bills flagged high-complexity (>5000-word text, cross-references to multiple acts).

As of 2026-06-25 pricing:
- Haiku: $0.80/MTok input, $4.00/MTok output
- Sonnet: $3.00/MTok input, $15.00/MTok output

### Prompt token budget per event

| Layer | Tokens |
|---|---|
| System prompt | ~150 |
| Source text (bill title + status + excerpt) | ~600 |
| Total input | ~750 |
| Summary output | ~80 |

### Federal tier — bills and votes

| Item | Volume/session | Input toks | Output toks | Cost/session |
|---|---|---|---|---|
| New bills introduced | 200 | 200 × 750 = 150k | 200 × 80 = 16k | ~$0.18 |
| Re-summarise on status change (avg 3 changes/bill) | 600 | 600 × 750 = 450k | 600 × 80 = 48k | ~$0.55 |
| Votes (summary optional; outcome is structured data) | 300 | optional | — | $0 |
| **Session total** | | | | **~$0.73** |

A parliamentary session runs 1–4 years. Annual federal inference cost: **$0.20–$0.73/year**.

### Municipal tier — per city, per year

Assumptions: 24 council meetings/year, 30 agenda items/meeting = 720 items/year.

| Item | Volume | Input toks | Output toks | Cost/year |
|---|---|---|---|---|
| Agenda items (first summary) | 720 | 720 × 750 = 540k | 720 × 80 = 58k | **~$0.67** |

**Per-city annual inference: ~$1.** Cheap enough that cost is not the constraint on scaling. Availability of machine-readable data is the constraint.

### Scale scenario: 100 Canadian cities

$1 × 100 = **$100/year** in inference. Still trivial.

### Scale scenario: all 3,700 Canadian municipalities

$1 × 3,700 = **$3,700/year** in inference.
**But this number is meaningless.** The overwhelming majority of Canadian municipalities do not publish machine-readable council data. No data → no inference cost. The real cost of "track all municipalities" is engineering time to build and maintain ~3,700 scrapers, legal review of data licences, and scrape-failure monitoring. That is not a $3,700 problem.

---

## Hosting model

### Minimum viable stack (federal pilot only)

| Component | Service | Monthly cost |
|---|---|---|
| Database | Neon.tech free tier (dev), Neon Starter ($19/mo) for prod | $0–$19 |
| Ingestion compute | AWS Lambda (< 1M requests/month free) | $0 |
| Storage (raw JSON archive) | S3 Standard (< 1 GB for federal) | < $0.03 |
| API / search | Vercel Edge (hobby free for read-only) | $0 |
| **Total** | | **$0–$20/month** |

### Scaled stack (federal + 10 municipal cities)

| Component | Service | Monthly cost |
|---|---|---|
| Database | Neon Scale or Fly.io Postgres | $30–$60 |
| Ingestion + scheduler | Fly.io 256 MB VM | $5 |
| Search | Typesense Cloud (or self-hosted) | $0–$25 |
| CDN/API | Cloudflare Workers (free tier for modest traffic) | $0 |
| **Total** | | **$35–$90/month** |

---

## Total monthly cost summary

| Phase | LLM/month | Hosting/month | Total/month |
|---|---|---|---|
| Federal pilot only | < $0.10 | $0–$20 | **$0–$20** |
| Federal + 10 cities | < $1.00 | $35–$90 | **$36–$91** |
| Federal + 100 cities | < $10 | $60–$150 | **$70–$160** |

---

## What this model does NOT include

- **Engineering time.** Each new source adapter costs 8–40 hours to build and test. Maintenance per adapter: 2–8 hours/month (scrape breakage, schema changes, licence audits). This is the dominant cost at scale.
- **Legal review.** Provincial and municipal data licences vary. Some prohibit commercial use. Review cost per jurisdiction: 2–4 hours.
- **Data loss risk.** If openparliament.ca goes down or changes its API, the federal tier has no fallback. Mitigation cost (building a LEGISinfo direct adapter as backup): 20–40 hours.

---

## Weakest assumption (required by doctrine)

**The model assumes Haiku is accurate enough that escalation to Sonnet is rare (<5% of bills).** If accuracy is unacceptable on Haiku for complex legislation — and complex legislation is exactly the legislation that matters most to users — the per-session cost increases 5–10×. **This must be measured with a human-review sample of 20 Haiku summaries against 20 Sonnet summaries before choosing the production model.**

---

**Change log**
- Rev A — initial model. Federal and municipal tiers. Hosting stack options. No provincial tier modelled.
