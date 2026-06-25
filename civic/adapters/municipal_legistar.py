"""
Adapter: Legistar / Granicus (municipal)

Source docs: https://webapi.legistar.com/Help
Licence: per-municipality open data licence (varies; must check before deployment)
Rate limit: not published; use 2 req/s.

PROOF STATUS: Schema derived from official Legistar API Help pages (webapi.legistar.com/Help).
Live endpoint probe blocked by session egress policy.
Canadian client names are NOT confirmed — the {client} slug must be verified
per-municipality before running this adapter. See CIVIC-003 pilot selection doc.

IMPORTANT CONSTRAINT: Legistar is primarily a US product. Confirmed Canadian
municipalities using the public REST API endpoint are not documented publicly.
Do not assume any Canadian city has a Legistar client key without verifying.
"""

from __future__ import annotations

import time
from typing import Any, Iterator

try:
    import requests
    _HAS_REQUESTS = True
except ImportError:
    _HAS_REQUESTS = False

from .base import BaseAdapter

_BASE_URL = "https://webapi.legistar.com/v1"
_DEFAULT_TIMEOUT = 15


class LegistarAdapter(BaseAdapter):

    MANIFEST = {
        "platform": "legistar",
        "adapter_version": "0.1.0",
        "jurisdiction_level": "municipal",
        "supports_recorded_votes": True,   # IF the municipality has purchased the votes module
        "supports_attendance": False,
        "supports_full_text": False,       # documents are linked PDFs
        "supports_bilingual": False,       # Legistar is English-only
        "rate_limit_rps": 2.0,
        "data_licence": "VARIES",          # must verify per-municipality
        "known_gaps": ["votes_not_recorded"],  # votes module is optional; many clients don't have it
    }

    def __init__(self, client: str, jurisdiction_meta: dict[str, Any],
                 config: dict[str, Any] | None = None) -> None:
        """
        client: Legistar client slug, e.g. 'seattle', 'chicago'.
                For Canadian municipalities this must be confirmed by the operator.
        jurisdiction_meta: {"name": "City of X", "province_territory": "CA-ON",
                            "census_subdivision_id": "NNNNNNN"}
        """
        super().__init__(config)
        if not _HAS_REQUESTS:
            raise RuntimeError("requests library required: pip install requests")
        self.client = client
        self.jurisdiction_meta = jurisdiction_meta
        self._session = requests.Session()
        self._session.headers.update({
            "Accept": "application/json",
            "User-Agent": "civic-app/0.1 (+https://github.com/noods1234/hyperdata)",
        })

    # ── fetch ─────────────────────────────────────────────────────────────────

    def fetch(self, resource: str = "events", **params: Any) -> Iterator[dict[str, Any]]:
        """
        Paginate Legistar OData endpoint.
        resource: 'events' | 'matters' | 'persons' | 'bodies'
        params: OData filter/top/skip, e.g. top=100, filter="EventDate gt datetime'2024-01-01'"
        """
        top = params.pop("top", 100)
        skip = 0
        odata_filter = params.pop("filter", None)

        while True:
            url = f"{_BASE_URL}/{self.client}/{resource}"
            query: dict[str, Any] = {"$top": top, "$skip": skip}
            if odata_filter:
                query["$filter"] = odata_filter

            resp = self._session.get(url, params=query, timeout=_DEFAULT_TIMEOUT)
            resp.raise_for_status()
            items: list[dict[str, Any]] = resp.json()
            if not items:
                break
            for item in items:
                yield item
            if len(items) < top:
                break
            skip += top
            time.sleep(1.0 / self.MANIFEST["rate_limit_rps"])

    def fetch_event_votes(self, event_item_id: int) -> list[dict[str, Any]]:
        """Fetch individual votes for a specific agenda item."""
        url = f"{_BASE_URL}/{self.client}/eventitems/{event_item_id}/votes"
        resp = self._session.get(url, timeout=_DEFAULT_TIMEOUT)
        resp.raise_for_status()
        return resp.json()

    # ── transform ─────────────────────────────────────────────────────────────

    def transform(self, raw: dict[str, Any]) -> dict[str, Any]:
        if "EventId" in raw:
            return self._transform_event(raw)
        if "MatterId" in raw:
            return self._transform_matter(raw)
        raise ValueError(f"Unrecognised Legistar payload shape: {list(raw.keys())}")

    def _transform_event(self, raw: dict[str, Any]) -> dict[str, Any]:
        event_id: int = raw["EventId"]
        body_name: str = raw.get("EventBodyName", "")
        event_date: str = raw.get("EventDate", "")
        location: str = raw.get("EventLocation", "")
        agenda_url: str | None = raw.get("EventAgendaFile")
        minutes_url: str | None = raw.get("EventMinutesFile")

        occurred_at = _parse_legistar_date(event_date)

        links: list[dict[str, Any]] = []
        if agenda_url:
            links.append({"rel": "agenda", "href": agenda_url})
        if minutes_url:
            links.append({"rel": "minutes", "href": minutes_url})

        return {
            "schema_version": "1.0.0",
            "id": self.make_id("legistar", f"{self.client}/events/{event_id}"),
            "source": {
                "platform": "legistar",
                "url": raw.get("EventInSiteURL", f"{_BASE_URL}/{self.client}/events/{event_id}"),
                "fetched_at": self.now_utc(),
                "raw": raw,
                "adapter_version": self.MANIFEST["adapter_version"],
            },
            "jurisdiction": {
                "level": "municipal",
                "name": self.jurisdiction_meta["name"],
                "country": "CA",
                **{k: v for k, v in self.jurisdiction_meta.items()
                   if k in ("province_territory", "census_subdivision_id")},
            },
            "event_type": "committee_meeting",
            "occurred_at": occurred_at,
            "occurred_at_precision": "day",
            "title": f"{body_name} — {occurred_at[:10]}",
            "body": {
                "name": body_name,
                "body_type": _infer_body_type(body_name),
            },
            "actors": [],  # populated by a separate pass against /persons/
            "outcome": None,
            "bill_ref": None,
            "links": links,
            "data_gap": None,
            "enrichments": None,
        }

    def _transform_matter(self, raw: dict[str, Any]) -> dict[str, Any]:
        matter_id: int = raw["MatterId"]
        title: str = raw.get("MatterTitle", "")
        matter_type: str = raw.get("MatterTypeName", "")
        status: str = raw.get("MatterStatusName", "")
        file_number: str = raw.get("MatterFile", "")

        return {
            "schema_version": "1.0.0",
            "id": self.make_id("legistar", f"{self.client}/matters/{matter_id}"),
            "source": {
                "platform": "legistar",
                "url": raw.get("MatterAgendaUrl", f"{_BASE_URL}/{self.client}/matters/{matter_id}"),
                "fetched_at": self.now_utc(),
                "raw": raw,
                "adapter_version": self.MANIFEST["adapter_version"],
            },
            "jurisdiction": {
                "level": "municipal",
                "name": self.jurisdiction_meta["name"],
                "country": "CA",
                **{k: v for k, v in self.jurisdiction_meta.items()
                   if k in ("province_territory", "census_subdivision_id")},
            },
            "event_type": "council_agenda_item",
            "occurred_at": _parse_legistar_date(raw.get("MatterIntroDate", "")),
            "occurred_at_precision": "day",
            "title": title,
            "body": {"name": self.jurisdiction_meta["name"], "body_type": "council"},
            "actors": [{"role": "sponsor", "source_id": str(raw["MatterSponsorId"])}]
                      if raw.get("MatterSponsorId") else [],
            "outcome": {"result": _legistar_status_to_outcome(status), "recorded_vote": False},
            "bill_ref": {"number": file_number} if file_number else None,
            "links": [],
            "data_gap": None,
            "enrichments": None,
        }

    def make_data_gap(self, gap_type: str, description: str,
                      period_start: str | None = None,
                      period_end: str | None = None) -> dict[str, Any]:
        """
        Produce a data_gap event for this jurisdiction.
        Call this when the votes module is not available or data is absent.
        """
        return {
            "schema_version": "1.0.0",
            "id": self.make_id("legistar", f"{self.client}/gap/{self.stable_hash({'gap_type': gap_type})}"),
            "source": {
                "platform": "legistar",
                "url": f"{_BASE_URL}/{self.client}",
                "fetched_at": self.now_utc(),
                "raw": {},
                "adapter_version": self.MANIFEST["adapter_version"],
            },
            "jurisdiction": {
                "level": "municipal",
                "name": self.jurisdiction_meta["name"],
                "country": "CA",
                **{k: v for k, v in self.jurisdiction_meta.items()
                   if k in ("province_territory", "census_subdivision_id")},
            },
            "event_type": "data_gap",
            "occurred_at": self.now_utc(),
            "occurred_at_precision": "day",
            "title": f"Data gap: {gap_type.replace('_', ' ')} — {self.jurisdiction_meta['name']}",
            "body": {"name": self.jurisdiction_meta["name"], "body_type": "council"},
            "actors": [],
            "outcome": None,
            "bill_ref": None,
            "links": [],
            "data_gap": {
                "gap_type": gap_type,
                "description": description,
                **({"affects_period_start": period_start} if period_start else {}),
                **({"affects_period_end": period_end} if period_end else {}),
            },
            "enrichments": None,
        }


# ── private helpers ────────────────────────────────────────────────────────────

def _parse_legistar_date(raw_date: str) -> str:
    """
    Legistar returns dates as ISO 8601 with local offset, e.g.
    '2026-01-15T14:00:00-05:00'. Normalise to UTC Z suffix.
    Falls back to epoch if unparseable.
    """
    if not raw_date:
        return "1970-01-01T00:00:00Z"
    try:
        from datetime import datetime as dt
        parsed = dt.fromisoformat(raw_date.replace("Z", "+00:00"))
        return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    except Exception:
        return raw_date


def _infer_body_type(body_name: str) -> str:
    name = body_name.lower()
    if "council" in name:
        return "council"
    if "committee" in name:
        return "committee"
    if "board" in name:
        return "board"
    return "council"


def _legistar_status_to_outcome(status: str) -> str:
    s = status.lower()
    if "passed" in s or "approved" in s or "adopted" in s:
        return "passed"
    if "failed" in s or "defeated" in s or "rejected" in s:
        return "defeated"
    if "withdrawn" in s or "tabled" in s:
        return "withdrawn"
    if "deferred" in s or "referred" in s:
        return "deferred"
    return "in_progress"


from datetime import timezone  # noqa: E402 — needed by _parse_legistar_date
