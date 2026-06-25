"""
Tests for OpenParliamentAdapter using recorded fixtures.

These tests run entirely offline — no network calls. The fixture data matches
the documented openparliament.ca API schema.

Run with: python -m pytest civic/tests/ -v
"""

import json
import os
import unittest
from pathlib import Path

# Add project root to path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from civic.adapters.federal_openparliament import OpenParliamentAdapter, _bill_status_to_event_type, _next_url

FIXTURES = Path(__file__).parent / "fixtures"


def _load(name: str) -> dict:
    with open(FIXTURES / name) as f:
        return json.load(f)


class TestBillTransform(unittest.TestCase):

    def setUp(self):
        # Patch __init__ to skip requests dependency
        self.adapter = object.__new__(OpenParliamentAdapter)
        self.adapter.config = {}

    def test_bill_id_format(self):
        raw = _load("openparliament_bill.json")
        result = self.adapter.transform(raw)
        self.assertEqual(result["id"], "openparliament_ca:bills/44-1/C-4")

    def test_bill_schema_version(self):
        raw = _load("openparliament_bill.json")
        result = self.adapter.transform(raw)
        self.assertEqual(result["schema_version"], "1.0.0")

    def test_bill_jurisdiction(self):
        raw = _load("openparliament_bill.json")
        result = self.adapter.transform(raw)
        self.assertEqual(result["jurisdiction"]["level"], "federal")
        self.assertEqual(result["jurisdiction"]["country"], "CA")
        self.assertEqual(result["jurisdiction"]["name"], "Canada")

    def test_bill_event_type_royal_assent(self):
        raw = _load("openparliament_bill.json")
        result = self.adapter.transform(raw)
        self.assertEqual(result["event_type"], "bill_royal_assent")

    def test_bill_bilingual_title(self):
        raw = _load("openparliament_bill.json")
        result = self.adapter.transform(raw)
        self.assertIn("Human Rights", result["title"])
        self.assertIn("droits de la personne", result["title_fr"])

    def test_bill_outcome_royal_assent(self):
        raw = _load("openparliament_bill.json")
        result = self.adapter.transform(raw)
        self.assertIsNotNone(result["outcome"])
        self.assertEqual(result["outcome"]["result"], "passed")

    def test_bill_ref(self):
        raw = _load("openparliament_bill.json")
        result = self.adapter.transform(raw)
        self.assertEqual(result["bill_ref"]["number"], "C-4")
        self.assertEqual(result["bill_ref"]["session"], "44-1")
        self.assertEqual(result["bill_ref"]["legisinfo_id"], 11760)

    def test_bill_links_include_legisinfo(self):
        raw = _load("openparliament_bill.json")
        result = self.adapter.transform(raw)
        rels = {link["rel"] for link in result["links"]}
        self.assertIn("legisinfo", rels)
        self.assertIn("openparliament", rels)

    def test_bill_enrichments_null_on_ingest(self):
        raw = _load("openparliament_bill.json")
        result = self.adapter.transform(raw)
        self.assertIsNone(result["enrichments"])

    def test_bill_data_gap_null(self):
        raw = _load("openparliament_bill.json")
        result = self.adapter.transform(raw)
        self.assertIsNone(result["data_gap"])

    def test_bill_raw_preserved(self):
        raw = _load("openparliament_bill.json")
        result = self.adapter.transform(raw)
        self.assertEqual(result["source"]["raw"], raw)

    def test_bill_sponsor_actor(self):
        raw = _load("openparliament_bill.json")
        result = self.adapter.transform(raw)
        self.assertTrue(len(result["actors"]) > 0)
        self.assertEqual(result["actors"][0]["role"], "sponsor")


class TestVoteTransform(unittest.TestCase):

    def setUp(self):
        self.adapter = object.__new__(OpenParliamentAdapter)
        self.adapter.config = {}

    def test_vote_id_format(self):
        raw = _load("openparliament_vote.json")
        result = self.adapter.transform(raw)
        self.assertEqual(result["id"], "openparliament_ca:votes/44-1/20")

    def test_vote_event_type(self):
        raw = _load("openparliament_vote.json")
        result = self.adapter.transform(raw)
        self.assertEqual(result["event_type"], "vote_recorded")

    def test_vote_outcome_tallies(self):
        raw = _load("openparliament_vote.json")
        result = self.adapter.transform(raw)
        self.assertEqual(result["outcome"]["result"], "passed")
        self.assertEqual(result["outcome"]["yeas"], 263)
        self.assertEqual(result["outcome"]["nays"], 63)
        self.assertTrue(result["outcome"]["recorded_vote"])

    def test_vote_occurred_at_format(self):
        raw = _load("openparliament_vote.json")
        result = self.adapter.transform(raw)
        self.assertTrue(result["occurred_at"].endswith("Z"))

    def test_vote_body(self):
        raw = _load("openparliament_vote.json")
        result = self.adapter.transform(raw)
        self.assertEqual(result["body"]["name"], "House of Commons")

    def test_vote_bill_ref(self):
        raw = _load("openparliament_vote.json")
        result = self.adapter.transform(raw)
        self.assertIsNotNone(result["bill_ref"])
        self.assertEqual(result["bill_ref"]["number"], "C-4")


class TestStatusMapping(unittest.TestCase):

    def test_royal_assent(self):
        self.assertEqual(_bill_status_to_event_type("RoyalAssentGiven"), "bill_royal_assent")

    def test_passed_both_chambers(self):
        self.assertEqual(_bill_status_to_event_type("PassedBothChambers"), "bill_passed")

    def test_first_reading(self):
        self.assertEqual(_bill_status_to_event_type("HouseFirstReading"), "bill_introduced")

    def test_unknown_defaults_to_reading(self):
        self.assertEqual(_bill_status_to_event_type("SomeUnknownCode"), "bill_reading")


class TestPagination(unittest.TestCase):

    def test_next_url_present(self):
        body = {"meta": {"next": "/bills/?format=json&limit=100&offset=100"}, "objects": []}
        result = _next_url(body)
        self.assertIn("openparliament.ca", result)
        self.assertIn("offset=100", result)

    def test_next_url_none_when_missing(self):
        body = {"meta": {"next": None}, "objects": []}
        self.assertIsNone(_next_url(body))

    def test_next_url_none_when_empty_meta(self):
        body = {"objects": []}
        self.assertIsNone(_next_url(body))


if __name__ == "__main__":
    unittest.main()
