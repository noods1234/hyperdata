# CIVIC-003 Rev A — Pilot Jurisdiction Selection
**Date:** 2026-06-25
**Status:** Decision — federal tier confirmed; municipal tier blocked pending platform verification

---

## Decision

**Pilot 1 (confirmed):** Federal Canada via openparliament.ca — bills and votes.
**Pilot 2 (blocked):** Municipal — no Canadian Legistar client confirmed. See §4.

---

## 1. Federal tier: openparliament.ca

### Why this source first

- Documented JSON API with published field names. No scraping required.
- CC BY-SA 3.0 licence — permissive for this use.
- Covers all bills and votes since the 36th Parliament (1994).
- Bilingual (en/fr) natively — the only tier where this is true.
- The most politically significant tier for national issues.

### Confirmed API endpoints (from documentation; not live-probed — see §5)

| Resource | Endpoint | Key fields |
|---|---|---|
| Bills | `GET /bills/?format=json` | session, number, name.en, name.fr, introduced, status_code, legisinfo_id, sponsor_politician_url |
| Votes | `GET /votes/?format=json` | date, description.en/fr, result, yea_total, nay_total, paired_total |
| Politicians | `GET /politicians/?format=json` | name, url, current_party, current_riding |
| Debates | `GET /debates/?format=json` | date, heading, url — statement-level via /debates/{date}/{slug}/ |

Pagination: `meta.next` field on list responses. Consistent pattern across all resources.

### Supplementary: LEGISinfo (parl.ca)

- Provides bill full text and committee stage information not in openparliament.ca
- Available as XML and JSON feeds at `ourcommons.ca/en/open-data`
- Open Government Licence — Canada (OGL-Canada 2.0)
- Treat as secondary source; openparliament.ca has better normalisation

### Federal pilot scope

Phase 1: bills + votes for the 44th and 45th Parliaments.
Out of scope for Phase 1: debates (volume/granularity problem, see CIVIC-001), committee transcripts.

---

## 2. Municipal platform landscape

### Platforms active in Canadian municipalities

| Platform | API availability | Canadian footprint | Notes |
|---|---|---|---|
| Legistar (Granicus) | REST API documented at webapi.legistar.com | Confirmed US-heavy; Canadian clients not publicly listed | Votes module is optional/purchased separately |
| CivicWeb (iCompass) | None (scrape-only) | Common in Ontario — Simcoe County, Haliburton, Collingwood and others documented | No open data API; HTML scraping only |
| eSCRIBE | None publicly documented | Used in some BC and Ontario municipalities | Minutes as PDF/Word; no machine-readable agenda API |
| PrimeGov | None publicly documented | Limited Canadian presence | US-primary |
| Bespoke / custom | Varies | Major cities (Toronto, Montréal, Calgary, Ottawa) have custom portals | Toronto Open Data has some council data as static exports |

### Why Legistar is the preferred municipal target (if a client is confirmed)

It is the only municipal platform with a documented, public REST API. Every other platform above requires HTML scraping, which is brittle, legally grayer, and higher-maintenance. "One adapter" for Legistar gives access to every client — if Canadian clients exist.

### Why the municipal pilot is currently blocked

**No public list of Canadian Legistar client slugs exists.** The Legistar API requires a {client} slug in every URL. Granicus does not publish which municipalities use the API publicly vs. internally. Known US examples: seattle, chicago, mesa, nyc. Canadian equivalents are not confirmed in public documentation or open-source projects.

**Action required before unblocking:**
1. Contact Granicus/Legistar sales or support to identify Canadian API-accessible clients.
   OR
2. Test candidate slugs (e.g. `toronto`, `ottawa`, `vancouver`, `calgary`) against `webapi.legistar.com/v1/{slug}/bodies` — a 200 response confirms a public client.
   This test requires a network environment where the endpoint is not blocked.

**Fallback option if no Canadian Legistar client exists:**
- Toronto Open Data portal (`open.toronto.ca`) publishes council meeting data as JSON datasets.
  Dataset: "City Council Votes" is available. This is static export (not live API) but it proves the canonical schema works for municipal data.
- Build a Toronto static-export adapter as Pilot 2 instead.

---

## 3. Provincial tier: not in scope for Rev A

Every province has a different legislative website and data format. BC has BCLAWS (some open data). Ontario has e-Laws (HTML, no open API). Québec has Assemblée nationale XML feeds. None is "write one adapter."

The provincial tier is a future phase, after the federal wedge is proven and the canonical schema is validated in production.

---

## 4. Recommended next action (priority order)

1. **Run the federal adapter against a live openparliament.ca endpoint** in a permissioned environment. Record the actual response for the current session's bills. Note any field names that differ from the documented schema.

2. **Verify Canadian Legistar clients** by testing candidate slugs against the bodies endpoint. Requires network access to webapi.legistar.com.

3. **If no Legistar client:** Build a Toronto static-export adapter using the "City Council Votes" dataset from open.toronto.ca. This unblocks the municipal schema validation without requiring Legistar access.

4. **Human-review the first 20 Haiku summaries** against the 20 corresponding Sonnet summaries for federal bills. This validates the cost model's key assumption (see CIVIC-002).

---

## 5. Proof status declaration (required by doctrine)

| Claim | Status |
|---|---|
| openparliament.ca API exists and returns JSON with documented fields | ASSUMED — live probe blocked by egress policy in current environment |
| Legistar REST API is publicly accessible at webapi.legistar.com | ASSUMED — probe blocked |
| Any Canadian municipality has a public Legistar client | UNPROVEN — no evidence found in public documentation or open-source projects |
| Toronto Open Data "City Council Votes" dataset exists | ASSUMED — documented on open.toronto.ca; not downloaded |
| CivicWeb has no public API | ASSUMED from documentation and absence of any open-source API client |

None of these assumptions should be treated as fact until proven by a live request in a permissioned environment.

---

## Weakest assumption

The entire federal pilot rests on openparliament.ca remaining operational and its API contract being stable. It is a volunteer-run project maintained by one person (Michael Mulley). If it goes offline, the fallback is building a direct LEGISinfo adapter — possible but adds 3–6 weeks of work. **This single-point-of-failure should be mitigated by implementing the LEGISinfo adapter in parallel with Phase 2, not Phase 3.**

---

**Change log**
- Rev A — initial pilot selection. Federal confirmed; municipal blocked; provincial deferred.
