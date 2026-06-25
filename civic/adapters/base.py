"""
Base adapter interface. Every source adapter inherits this and overrides fetch() + transform().
"""

from __future__ import annotations

import hashlib
import json
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any, Iterator

# Adapter manifest: describes what a source can and cannot provide.
# Populate this in every adapter class so callers can interrogate capabilities
# before making assumptions about data quality.
MANIFEST_SCHEMA: dict[str, Any] = {
    "platform": str,               # matches canonical_event.json source.platform enum
    "adapter_version": str,        # semver
    "jurisdiction_level": str,     # federal | provincial | territorial | municipal
    "supports_recorded_votes": bool,
    "supports_attendance": bool,
    "supports_full_text": bool,
    "supports_bilingual": bool,
    "rate_limit_rps": float,       # requests per second — 0 means scrape-only (no API)
    "data_licence": str,           # SPDX identifier or URL
    "known_gaps": list[str],       # explicit gap types that always apply to this source
}


class BaseAdapter(ABC):
    """
    Abstract source adapter. Contract:
    - fetch() retrieves raw payloads from the source.
    - transform() maps one raw payload to one CanonicalEvent dict (not validated here).
    - events() is the public entrypoint; yields validated dicts.
    """

    MANIFEST: dict[str, Any] = {}  # override in subclass

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self.config = config or {}

    @abstractmethod
    def fetch(self, **kwargs: Any) -> Iterator[dict[str, Any]]:
        """Yield raw source payloads. Must handle pagination."""
        ...

    @abstractmethod
    def transform(self, raw: dict[str, Any]) -> dict[str, Any]:
        """
        Map one raw source payload to a CanonicalEvent dict.
        Must populate source.raw verbatim and source.fetched_at.
        Must never modify raw in place.
        """
        ...

    def events(self, **kwargs: Any) -> Iterator[dict[str, Any]]:
        """Public entrypoint. Yields CanonicalEvent dicts."""
        for raw in self.fetch(**kwargs):
            yield self.transform(raw)

    # ── helpers ──────────────────────────────────────────────────────────────

    @staticmethod
    def make_id(platform: str, local_id: str) -> str:
        return f"{platform}:{local_id}"

    @staticmethod
    def now_utc() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def stable_hash(payload: dict[str, Any]) -> str:
        """Deterministic content hash for deduplication."""
        serialised = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(serialised.encode()).hexdigest()[:16]
