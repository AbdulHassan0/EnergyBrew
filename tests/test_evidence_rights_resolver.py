"""Gate 5b: rights enforcement and deterministic primary-source resolution."""
import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from evidence_fetch import (EvidenceFetcher, AccessError, approved_publishers, check_rights,
                            capture_terms_snapshot, verify_terms_snapshot, source_credit)
from review_adapters import resolve_primary, revise, assemble
from reviewer import review, BEATS
from test_evidence_fetch import Replay, ORIGINAL
from test_review_adapters import edition, packet, lead, story, stub, ENV

def grant(**overrides):
    return dict({"host":"publisher.example","publisher":"Synthetic publisher",
        "permission_reference":"https://publisher.example/terms","approved_by_user":True,
        "clause":"Synthetic permission","licence_name":"Synthetic licence",
        "attribution_required":"Synthetic credit","path_allow":["/news/*"],"path_deny":["/news/private/*"],
        "min_interval_seconds":7,"max_words_per_page":10,"tier":"A",
        "owner_confirmation":"confirmed","access_mode":"html"},**overrides)

class RightsTests(unittest.TestCase):
    def registry(self,folder,entry):
        p=Path(folder)/"sources.json"
        p.write_text(json.dumps({"schema_version":2,"publishers":[entry]}))
        return p

    def test_path_allow_deny_and_rate_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=self.registry(tmp,grant())
            replay=Replay();f=EvidenceFetcher(transport=replay,clock=lambda:replay.now,sleeper=replay.sleep,approved_path=p)
            for url in ("https://publisher.example/other","https://publisher.example/news/private/article",
                        "https://publisher.example/news/%2e%2e/article"):
                self.assertEqual(f.fetch(url)["access_error"]["code"],"rights_blocked")
            self.assertEqual(replay.calls,[])
            row=f.fetch("https://publisher.example/news/article")
            self.assertEqual(row["evidence_status"],"available")
            self.assertLessEqual(sum(len(x["text"].split()) for x in row["facts"]),10)
            self.assertEqual(len(row["facts"]),1)
            self.assertGreaterEqual(replay.calls[1][1]-replay.calls[0][1],7)

    def test_pending_and_headline_only_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=self.registry(tmp,grant(tier="B",owner_confirmation="pending"))
            with self.assertRaises(AccessError):check_rights("https://publisher.example/news/a",approved_path=p)
            p=self.registry(tmp,grant(host="carbonbrief.org"))
            with self.assertRaises(AccessError):check_rights("https://carbonbrief.org/news/a",approved_path=p)

    def test_audit_hash_and_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=self.registry(tmp,grant());g=approved_publishers(p)["publisher.example"]
            audit=Path(tmp)/"audit"
            self.assertFalse(verify_terms_snapshot(g,audit))
            target=capture_terms_snapshot(g["host"],b"<p>Synthetic permission</p>",directory=audit,approved_path=p)
            self.assertTrue(verify_terms_snapshot(g,audit))
            data=json.loads(target.read_text());data["body_hex"]=b"changed".hex()
            target.write_text(json.dumps(data))
            self.assertFalse(verify_terms_snapshot(g,audit))

    def test_live_transport_without_audit_is_never_called(self):
        with patch("evidence_fetch.verify_terms_snapshot",return_value=False), patch("evidence_fetch._transport") as transport:
            self.assertEqual(EvidenceFetcher().fetch(ORIGINAL)["access_error"]["code"],"rights_policy_unavailable")
            transport.assert_not_called()

    def test_cached_record_needs_current_rights(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=self.registry(tmp,grant(max_words_per_page=100))
            replay=Replay();f=EvidenceFetcher(transport=replay,clock=lambda:replay.now,sleeper=replay.sleep,approved_path=p)
            url="https://publisher.example/news/article"
            self.assertEqual(f.fetch(url)["evidence_status"],"available")
            self.assertEqual(f.fetch(url)["evidence_status"],"available")
            self.assertEqual(len(replay.calls),2)
            self.registry(tmp,grant(tier="B",owner_confirmation="pending"))
            self.assertEqual(f.fetch(url)["access_error"]["code"],"rights_blocked")
            self.assertEqual(len(replay.calls),2)

    def test_iea_excluded_and_edgar_missing_contact(self):
        with patch.dict("os.environ",{"EVIDENCE_CONTACT_UA":""}):
            for url in ("https://www.iea.org/reports/oil-market-report-december-2026",
                        "https://www.iea.org/data-and-statistics/data-product/paid",
                        "https://www.sec.gov/Archives/edgar/data/123/456/form8k.htm"):
                with self.assertRaises(AccessError):check_rights(url)

    def test_api_only_does_not_fallback_to_html(self):
        replay=Replay()
        with patch.dict("os.environ",{"GIE_API_KEY":""}):
            for url in ("https://agsi.gie.eu/api","https://alsi.gie.eu/api","https://www.ercot.com/api/data"):
                self.assertNotEqual(replay.fetcher().fetch(url)["evidence_status"],"available")
        self.assertFalse(replay.calls)

    def test_source_credit(self):
        line=source_credit("https://www.gov.uk/government/news/a","GOV.UK",alternative=True,publication_date="2026-12-01")
        self.assertTrue(line.startswith("Facts from primary source: "))
        self.assertIn("Contains public sector information licensed under the Open Government Licence v3.0",line)
        self.assertIn("2026-12-01",line)

class ResolverTests(unittest.TestCase):
    def inputs(self):
        title="Cheniere signs LNG supply contract with Trafigura"
        original=lead("https://oilprice.com/energy/example","LNG",title=title)
        primary=lead(ORIGINAL,"LNG",title=title,origin="official_rss",material=False)
        return original,primary

    def test_only_same_entity_and_event_in_saved_primary_records(self):
        original,primary=self.inputs()
        self.assertEqual(resolve_primary(original,[primary]),ORIGINAL)
        self.assertIsNone(resolve_primary(original,[dict(primary,title="Chevron buys a pipeline")]))
        self.assertIsNone(resolve_primary(original,[dict(primary,origin="global_discovery")]))
        self.assertIsNone(resolve_primary(original,[primary,dict(primary,url=ORIGINAL+"2")]))

    def test_alternative_revision_and_credit_block(self):
        original,primary=self.inputs();e=packet([original]);e["primary_feed_records"]=[primary]
        replay=Replay("primary_event")
        change=asyncio.run(revise(BEATS["LNG"],"LNG",edition(),[],e,fetcher=replay.fetcher(),
                                  client=Mock(side_effect=stub),env=ENV))
        self.assertEqual(len(change["stories"]),1)
        s=change["stories"][0]
        self.assertEqual(s["source_url"],original["url"])
        self.assertEqual(s["reviewed_source_url"],ORIGINAL)
        self.assertEqual(s["source_kind"],"alternative")
        self.assertTrue(s["source_line"].startswith("Facts from primary source: "))
        self.assertTrue(all("eia.gov" in c[0] for c in replay.calls))
        updated=packet(change["evidence_updates"])
        self.assertEqual(review(edition([s]),updated).verdict,"approve")
        s.pop("source_line")
        self.assertTrue(any("credit" in i.problem for i in review(edition([s]),updated).issues))

    def test_no_match_omits_without_fetch(self):
        original,primary=self.inputs()
        replay=Replay();client=Mock()
        out=asyncio.run(revise(BEATS["LNG"],"LNG",edition(),[],packet([original]),
                               fetcher=replay.fetcher(),client=client,env=ENV))
        self.assertFalse(out["stories"]);self.assertFalse(replay.calls);client.assert_not_called()

    def test_same_primary_not_counted_twice(self):
        a=story("https://example.org/a","Natural Gas","Different headline A",reviewed_source_url=ORIGINAL)
        b=story("https://example.org/b","LNG","Different headline B",reviewed_source_url=ORIGINAL)
        out=asyncio.run(assemble(edition([a,b]),{}))
        self.assertEqual(len(out["stories"]),1)
        self.assertEqual(len(out["allocation"]["duplicates"]),1)
