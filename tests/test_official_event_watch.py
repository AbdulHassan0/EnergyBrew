"""Daily authority/source surveillance, independent of publisher journalism."""
import json
import tempfile
import unittest
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from source_catalog import (DAILY_SOURCES, REFERENCE_SOURCES,
                            CRITICAL_OFFICIAL_EVENT_SOURCES)
from official_event_watch import collect

NOW=datetime(2026,11,30,18,0,tzinfo=timezone.utc)


def material_feed(url):
    source=next(name for name,uri in CRITICAL_OFFICIAL_EVENT_SOURCES if uri==url)
    titles={
        "US NRC Nuclear News":"NRC Licenses Commercial Uranium Enrichment Plant",
        "DOE Energy News":"DOE Approves Major Power Grid Expansion Project",
        "European Commission DG Energy":"Europe Imposes New LNG Energy Sanctions",
        "Federal Register notices":"FERC Approves Natural Gas Pipeline Expansion Permit",
        "PJM Inside Lines":"PJM Approves Transmission Plan for Electricity Reliability",
        "ISO New England Newswire":"ISO New England Approves Power Grid Reliability Project",
    }
    uri="https://official.example.gov/decisions/"+sha256(url.encode()).hexdigest()[:12]
    return (f"<rss><channel><item><title>{titles[source]}</title>"
            f"<link>{uri}</link>"
            "<pubDate>Mon, 30 Nov 2026 17:00:00 GMT</pubDate>"
            "</item></channel></rss>").encode(),200


class OfficialAuthorityWatchTests(unittest.TestCase):
    def test_critical_sources_are_subset_of_weekly_references_not_daily_news(self):
        self.assertEqual(len(CRITICAL_OFFICIAL_EVENT_SOURCES),6)
        self.assertTrue(set(CRITICAL_OFFICIAL_EVENT_SOURCES)<=set(REFERENCE_SOURCES))
        self.assertTrue(set(name for name,_ in CRITICAL_OFFICIAL_EVENT_SOURCES).isdisjoint(
            dict(DAILY_SOURCES)))

    def test_six_official_actions_collected_with_timestamp_provenance_and_zero_newsletter(self):
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp)/"official.json"
            report=collect(state,Path(tmp)/"out",now=NOW,fetcher=material_feed)
            self.assertEqual(report["sources_connected"],6)
            self.assertTrue(report["not_independent_journalism"])
            self.assertEqual(report["newsletter_eligible"],0)
            self.assertEqual(len(report["review_candidates_48h"]),6,report)
            items=json.loads(state.read_text())["articles"]
            self.assertEqual(len(items),6)
            self.assertTrue(all(not a["editorial_candidate"] for a in items))
            self.assertTrue(all(a["source_role"]=="original_authority_event_review_only"
                                for a in items))
            self.assertEqual(
                next(a for a in report["review_candidates_48h"] if a["source"]=="Federal Register notices")["date_precision"],
                "day")
            self.assertIn("Power & Electricity",report["review_counts_by_sector"])
            self.assertIn("Infrastructure & Investment",report["review_counts_by_sector"])
            self.assertTrue((Path(tmp)/"out/official_events_latest.md").is_file())

    def test_official_event_history_deduplicates_and_keeps_own_separate_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp)/"official.json"
            out=Path(tmp)/"out"
            collect(state,out,now=NOW,fetcher=material_feed)
            r=collect(state,out,now=NOW,fetcher=material_feed)
            self.assertEqual(len(json.loads(state.read_text())["articles"]),6)
            self.assertEqual(r["newsletter_eligible"],0)
            self.assertEqual(r["sources_connected"],6)
            self.assertEqual(len(r["review_candidates_48h"]),6)

    def test_nonmaterial_official_updates_not_in_review_queue(self):
        inert=b"""<rss><channel><item><title>Commission meeting calendar notice</title>
<link>https://gov.example.org/agenda/1</link>
<pubDate>Mon, 30 Nov 2026 17:00:00 GMT</pubDate></item></channel></rss>"""
        with tempfile.TemporaryDirectory() as tmp:
            r=collect(Path(tmp)/"official.json",Path(tmp)/"out",
                      now=NOW,fetcher=lambda _: (inert,200))
            self.assertEqual(r["sources_connected"],6)
            self.assertEqual(r["review_candidates_48h"],[])
            self.assertGreater(r["excluded_reason_counts"]["not_material_event"],0)

    def test_no_fabricated_coverage_when_all_authority_feeds_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            def failure(_): raise OSError("no connection")
            r=collect(Path(tmp)/"official.json",Path(tmp)/"out",
                      now=NOW,fetcher=failure)
            self.assertEqual(r["status"],"source_failure_needs_attention")
            self.assertEqual(r["sources_connected"],0)
            self.assertEqual(r["newsletter_eligible"],0)

if __name__=="__main__":
    unittest.main()
