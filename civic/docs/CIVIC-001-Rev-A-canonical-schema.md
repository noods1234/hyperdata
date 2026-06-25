# CIVIC-001 Rev A — Canonical Event Schema
**Date:** 2026-06-25
**Status:** Draft — pending live API probe validation
**Schema file:** `civic/schemas/canonical_event.json` (JSON Schema draft-07)

---

## Purpose

One schema to hold legislative events from every supported Canadian source. The
schema is the interface contract between ingestion adapters (source-specific)
and everything downstream (storage, search, enrichment, presentation).

A source is "write one adapter, never rearchitect."

---

## Design decisions

### Unit of representation: the event, not the document

A bill is not one thing — it is a sequence of events (introduced, first reading,
vote, royal assent). Modelling events rather than documents lets timelines be
built correctly and lets the UI answer "what happened today?" across all levels.

### `data_gap` is a first-class event type

When a municipality does not publish recorded votes, the absence must render
as a visible statement — not as silence. A `data_gap` event with `gap_type:
votes_not_recorded` tells the user: "Council held a vote. We do not have the
breakdown because this municipality does not publish it." This is a civil-rights
guardrail, not a cosmetic choice.

### `enrichments` is a separate, nullable layer

Ingestion and enrichment are deliberately separate. The raw canonical event is
complete without enrichments. This allows:
- Enrichments to fail, retry, or be regenerated without re-ingesting
- Auditing the raw event independently of the AI summary
- Storing model_id + generated_at alongside every summary for provenance

### `source_clause_quoted` is required in every enrichment

A plain-language summary of a bill's *effect* must be accompanied by the
verbatim source text it was derived from. This is not a UI preference — it is
enforced by the schema's `required` constraint on `source_clause_quoted`. The
intent: one wrong summary, widely shared, damages the project's credibility as
a public good.

### Bilingual by structure, not by convention

Federal sources provide `name.en` and `name.fr`. The schema captures this as
`title` (English primary) and `title_fr` (French). This is asymmetric but
honest — many provincial and municipal sources are English-only, and pretending
otherwise creates empty fields that look like missing data.

---

## Supported event types

| Type | Source | Notes |
|---|---|---|
| `bill_introduced` | openparliament_ca | First reading or introduction |
| `bill_reading` | openparliament_ca | 2nd/3rd reading stages |
| `bill_amended` | openparliament_ca | Committee stage amendments |
| `bill_passed` | openparliament_ca | Passed both chambers |
| `bill_royal_assent` | openparliament_ca | Became law |
| `vote_recorded` | openparliament_ca | Division in HoC or Senate |
| `debate_statement` | openparliament_ca | Single Hansard contribution — deferred |
| `committee_meeting` | legistar | Meeting-level record |
| `council_agenda_item` | legistar, civicweb | Per-item record |
| `council_vote` | legistar | Requires votes module purchase |
| `data_gap` | any | Explicit absence marker |

---

## Known gaps and open questions

1. **Provincial events not yet modelled.** The `province_territory` field is
   reserved; no provincial adapter exists. Each province requires its own
   adapter because there is no common API.

2. **`debate_statement` is deferred.** openparliament.ca exposes Hansard via
   `/debates/` with a different pagination pattern and much higher volume.
   Modelling individual statements as events produces O(10k) events per session.
   Decide on a roll-up strategy before implementing.

3. **`actors` for votes requires a second API call.** The openparliament.ca
   `/votes/{id}/` endpoint does not embed individual MP ballots; they are at
   `/votes/{id}/ballots/`. Actor resolution for vote events is a deferred
   enrichment step, not part of the base transform.

4. **`census_subdivision_id` format.** Statistics Canada UIDs are 7 digits but
   the encoding varies (zero-padded vs not). The schema enforces `^\d{7}$` —
   verify this against the StatsCan boundary file before populating.

---

## Weakest assumption (required by doctrine)

The schema assumes that "event" is the right unit of granularity for all
levels. For debates this may be wrong — a single sitting day has hundreds of
statements, each trivially small. Storing these as individual events may produce
unusable noise. **This assumption must be tested with real debate data before
the debates adapter is built.**

---

**Change log**
- Rev A — initial schema. Covers federal bills + votes + municipal events. Provincial and debate gaps documented.
