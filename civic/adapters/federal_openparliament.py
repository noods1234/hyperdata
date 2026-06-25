"""
Adapter: openparliament.ca (federal Canada)

Source docs: https://openparliament.ca/api/
Licence: CC BY-SA 3.0 (https://openparliament.ca/about/)
Rate limit: no published limit; treat as 1 req/s to be safe.

PROOF STATUS: Schema derived from documented API examples and source code at
github.com/michaelmulley/openparliament. Live endpoint probe blocked by
session egress policy — label this as ASSUMED until a live probe is run in a
permissioned environment.

Covers: bills, votes. Debates (hansard) are a separate endpoint with
different pagination logic — deferred to adapter v1.1.
"""

from __future__ import annotations

import time
from datetime import timezone
from typing import Any, Iterator
from urllib.parse import urlencode, urljoin

try:
    import requests
    _HAS_REQUESTS = True
except ImportError:
    _HAS_REQUESTS = False

from .base import BaseAdapter

_BASE_URL = "https://api.openparliament.ca"
_DEFAULT_TIMEOUT = 15  # seconds


class OpenParliamentAdapter(BaseAdapter):

    MANIFEST = {
        "platform": "openparliament_ca",
        "adapter_version": "0.1.0",
        "jurisdiction_level": "federal",
        "supports_recorded_votes": True,
        "supports_attendance": False,   # individual attendance not in API
        "supports_full_text": False,    # bill text links to parl.ca, not embedded
        "supports_bilingual": True,     # name/title fields have en and fr keys
        "rate_limit_rps": 1.0,
        "data_licence": "CC-BY-SA-3.0",
        "known_gaps": [],
    }

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        super().__init__(config)
        if not _HAS_REQUESTS:
            raise RuntimeError("requests library required: pip install requests")
        self._session = requests.Session()
        self._session.headers.update({
            "Accept": "application/json",
            "User-Agent": "civic-app/0.1 (+https://github.com/noods1234/hyperdata)",
        })

    # ── fetch ────────────────────────────────────────────────────────────────

    def fetch(self, resource: str = "bills", **params: Any) -> Iterator[dict[str, Any]]:
        """
        Paginate through an openparliament.ca list endpoint.
        resource: 'bills' | 'votes' | 'politicians'
        params: forwarded as query string (e.g. session='44-1', limit=100)
        """
        params.setdefault("format", "json")
        params.setdefault("limit", 100)
        url: str | None = f"{_BASE_URL}/{resource}/?" + urlencode(params)

        while url:
            resp = self._session.get(url, timeout=_DEFAULT_TIMEOUT)
            resp.raise_for_status()
            body = resp.json()
            for item in body.get("objects", []):
                yield item
            url = _next_url(body)
            time.sleep(1.0 / self.MANIFEST["rate_limit_rps"])

    # ── transform ────────────────────────────────────────────────────────────

    def transform(self, raw: dict[str, Any]) -> dict[str, Any]:
        """Route to bill or vote transformer based on payload shape."""
        if "number" in raw and "introduced" in raw:
            return self._transform_bill(raw)
        if "yea_total" in raw or "nay_total" in raw:
            return self._transform_vote(raw)
        raise ValueError(f"Unrecognised openparliament.ca payload shape: {list(raw.keys())}")

    def _transform_bill(self, raw: dict[str, Any]) -> dict[str, Any]:
        number: str = raw.get("number", "")
        session: str = raw.get("session", "")
        bill_url: str = raw.get("url", "")
        introduced: str = raw.get("introduced", "")
        name_en: str = raw.get("name", {}).get("en", number)
        name_fr: str = raw.get("name", {}).get("fr", "")
        status_code: str = raw.get("status_code", "")
        legisinfo_id = raw.get("legisinfo_id")
        sponsor_url: str = raw.get("sponsor_politician_url", "")

        return {
            "schema_version": "1.0.0",
            "id": self.make_id("openparliament_ca", bill_url.strip("/")),
            "source": {
                "platform": "openparliament_ca",
                "url": f"https://openparliament.ca{bill_url}",
                "fetched_at": self.now_utc(),
                "raw": raw,
                "adapter_version": self.MANIFEST["adapter_version"],
            },
            "jurisdiction": {
                "level": "federal",
                "name": "Canada",
                "country": "CA",
            },
            "event_type": _bill_status_to_event_type(status_code),
            "occurred_at": f"{introduced}T00:00:00Z" if introduced else self.now_utc(),
            "occurred_at_precision": "day",
            "title": name_en,
            "title_fr": name_fr,
            "body": {
                "name": _home_chamber_name(raw.get("home_chamber", "")),
                "body_type": "house" if raw.get("home_chamber", "").lower() == "c" else "senate",
            },
            "actors": _extract_bill_actors(sponsor_url, raw),
            "outcome": _bill_outcome(status_code),
            "bill_ref": {
                "number": number,
                "session": session,
                "legisinfo_id": legisinfo_id,
                "home_chamber": "house" if number.startswith("C-") else "senate",
            },
            "links": _bill_links(raw, bill_url, legisinfo_id),
            "data_gap": None,
            "enrichments": None,
        }

    def _transform_vote(self, raw: dict[str, Any]) -> dict[str, Any]:
        vote_url: str = raw.get("url", "")
        date: str = raw.get("date", "")
        description_en: str = raw.get("description", {}).get("en", "")
        description_fr: str = raw.get("description", {}).get("fr", "")
        yeas: int = raw.get("yea_total", 0)
        nays: int = raw.get("nay_total", 0)
        passed: bool = raw.get("result") == "passed"
        bill_url: str = raw.get("bill_url", "")

        return {
            "schema_version": "1.0.0",
            "id": self.make_id("openparliament_ca", vote_url.strip("/")),
            "source": {
                "platform": "openparliament_ca",
                "url": f"https://openparliament.ca{vote_url}",
                "fetched_at": self.now_utc(),
                "raw": raw,
                "adapter_version": self.MANIFEST["adapter_version"],
            },
            "jurisdiction": {
                "level": "federal",
                "name": "Canada",
                "country": "CA",
            },
            "event_type": "vote_recorded",
            "occurred_at": f"{date}T00:00:00Z" if date else self.now_utc(),
            "occurred_at_precision": "day",
            "title": description_en or f"Vote on {date}",
            "title_fr": description_fr,
            "body": {
                "name": "House of Commons",
                "short_name": "HoC",
                "body_type": "house",
            },
            "actors": [],  # individual MP votes require separate /votes/{id}/ballots/ call
            "outcome": {
                "result": "passed" if passed else "defeated",
                "yeas": yeas,
                "nays": nays,
                "abstentions": 0,
                "paired": raw.get("paired_total", 0),
                "recorded_vote": True,
            },
            "bill_ref": {"number": _number_from_url(bill_url)} if bill_url else None,
            "links": [{"rel": "self", "href": f"https://openparliament.ca{vote_url}"}],
            "data_gap": None,
            "enrichments": None,
        }


# ── private helpers ───────────────────────────────────────────────────────────

def _next_url(body: dict[str, Any]) -> str | None:
    """Extract next-page URL from openparliament.ca meta.next."""
    meta = body.get("meta", {})
    next_path: str | None = meta.get("next")
    if not next_path:
        return None
    return urljoin(_BASE_URL, next_path)


def _bill_status_to_event_type(status_code: str) -> str:
    mapping = {
        "RoyalAssentGiven": "bill_royal_assent",
        "HouseAtSenate": "bill_reading",
        "SenateAtHouse": "bill_reading",
        "PassedBothChambers": "bill_passed",
    }
    if "Introduced" in status_code or "FirstReading" in status_code:
        return "bill_introduced"
    return mapping.get(status_code, "bill_reading")


def _home_chamber_name(home_chamber: str) -> str:
    if home_chamber.lower() in ("c", "house"):
        return "House of Commons"
    if home_chamber.lower() in ("s", "senate"):
        return "Senate of Canada"
    return home_chamber


def _extract_bill_actors(sponsor_url: str, raw: dict[str, Any]) -> list[dict[str, Any]]:
    if not sponsor_url:
        return []
    # openparliament.ca provides sponsor as a URL reference, not embedded.
    # Full actor resolution requires a follow-up GET to /politicians/{slug}/
    # Deferred to enrichment pipeline.
    return [{"role": "sponsor", "source_id": sponsor_url}]


def _bill_outcome(status_code: str) -> dict[str, Any] | None:
    if status_code == "RoyalAssentGiven":
        return {"result": "passed", "recorded_vote": False}
    if "Withdrawn" in status_code or "Defeated" in status_code:
        return {"result": "defeated", "recorded_vote": False}
    return None


def _bill_links(raw: dict[str, Any], bill_url: str, legisinfo_id: Any) -> list[dict[str, Any]]:
    links = [{"rel": "openparliament", "href": f"https://openparliament.ca{bill_url}"}]
    if legisinfo_id:
        links.append({
            "rel": "legisinfo",
            "href": f"https://www.parl.ca/legisinfo/en/bill/{legisinfo_id}",
        })
    if raw.get("text_url"):
        links.append({"rel": "full_text", "href": raw["text_url"]})
    return links


def _number_from_url(bill_url: str) -> str:
    """Extract bill number from e.g. '/bills/44-1/C-55/'."""
    parts = bill_url.strip("/").split("/")
    return parts[-1] if parts else ""
