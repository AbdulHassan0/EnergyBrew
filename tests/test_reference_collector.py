"""Reference-only RSS feeds must never become daily newsletter headlines."""
import json
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone
from source_catalog import REFERENCE_SOURCES, DAILY_SOURCES, PARKED_SOURCES
from reference_collector import run

NOW=datetime(2026,11,30,18,tzinfo=timezone.utc)

def fake(url):
    from hashlib import sha256
    suffix=sha256(url.encode()).hexdigest()[:12]
    xml=("<rss><channel><item><title>FERC natural gas pipeline approval</title>"
         "<link>https://agency.example.gov/filing/"+suffix+"</link>"
         "<pubDate>Mon, 30 Nov 2026 13:00:00 GMT</pubDate>"
         "</item></channel></rss>")
    return xml.encode(),200

class ReferenceTests(unittest.TestCase):
    def test_reference_pool_does_not_poll_throttled_or_daily_sources(self):
        a=set(dict(DAILY_SOURCES))
        b=set(dict(REFERENCE_SOURCES))
        self.assertEqual(len(b),13)
        self.assertTrue(a.isdisjoint(b))
        self.assertIn("Offshore Energy News",PARKED_SOURCES)
        self.assertNotIn("Offshore Energy News",b)

    def test_weekly_collector_records_all_sources_but_zero_newsletter_articles(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/"reference.json"
            r=run(p,Path(temp)/"report",now=NOW,fetcher=fake)
            self.assertEqual(r["reference_feeds_connected"],len(REFERENCE_SOURCES))
            self.assertEqual(r["newsletter_eligible_references"],0)
            d=json.loads(p.read_text())
            self.assertEqual(len(d["articles"]),len(REFERENCE_SOURCES))
            self.assertTrue(all(not x["editorial_candidate"] for x in d["articles"]))
            self.assertTrue(all(x["editorial_status"]=="reference_only_not_newsletter"
                                for x in d["articles"]))
            self.assertTrue(all(x["source_role"] in
                 ("reference_only_not_daily","official_data_product_notification")
                                for x in d["articles"]))

    def test_persistence_deduplicates_reference_links_without_touching_daily(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/"reference.json"
            run(p,Path(temp)/"report",now=NOW,fetcher=fake)
            first=json.loads(p.read_text())
            r=run(p,Path(temp)/"report",now=NOW,fetcher=fake)
            second=json.loads(p.read_text())
            self.assertEqual(len(first["articles"]),len(second["articles"]))
            self.assertEqual(r["daily_sources_unchanged"],len(DAILY_SOURCES))
            self.assertEqual(r["newsletter_eligible_references"],0)

if __name__=="__main__":
    unittest.main()
