"""Daily news source diversity audit must not count slow, index-only or stale feeds."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from source_catalog import (DAILY_SOURCES, REFERENCE_SOURCES,PARKED_SOURCES,
                            SOURCE_CANDIDATES, SECTOR_SOURCE_PLAN)
from sector_source_coverage import audit,report,sector_labels
NOW=datetime(2026,11,30,18,tzinfo=timezone.utc)


def story(source="OilPrice.com News",beat="Natural Gas",i=1,age=2):
    return {
        "source":source,"category":beat,
        "title":"Henry Hub natural gas storage falls after supply outage",
        "url":f"https://story{i}.example.com/news/{i}",
        "published_utc":(NOW-timedelta(hours=age)).isoformat(),
        "first_collector_observed_utc":(NOW-timedelta(hours=age-1)).isoformat(),
        "published_precision":"timestamp","editorial_candidate":True,
    }


class DailySourceCoverageTests(unittest.TestCase):
    def test_tiers_do_not_count_reference_or_throttled_providers_as_daily(self):
        a=set(dict(DAILY_SOURCES));b=set(dict(REFERENCE_SOURCES))
        self.assertEqual(len(a),14)
        self.assertTrue(a.isdisjoint(b))
        self.assertNotIn("Offshore Energy News",a)
        self.assertIn("Offshore Energy News",PARKED_SOURCES)
        self.assertIn("Canary Media",SOURCE_CANDIDATES)
        for candidate in ("Natural Gas Intelligence", "S&P Global Energy Natural Gas",
                          "S&P Global Energy LNG", "Interfax Energy Gas",
                          "Pipeline & Gas Journal", "Gas Processing & LNG", "Natural Gas World",
                          "EnergyNow.com", "Hart Energy"):
            self.assertIn(candidate,SOURCE_CANDIDATES)
            self.assertNotIn(candidate,a)
            self.assertIn("Natural Gas" if candidate != "S&P Global Energy LNG" else "LNG",
                          SOURCE_CANDIDATES[candidate]["beats"])
        self.assertIn("non-commercial",SOURCE_CANDIDATES["Interfax Energy Gas"]["reason"])
        self.assertIn("DO NOT",SOURCE_CANDIDATES["Natural Gas World"]["reason"])
        self.assertIn("no verified original RSS",SOURCE_CANDIDATES["Pipeline & Gas Journal"]["reason"])
        self.assertIn("Candidate only",SOURCE_CANDIDATES["EnergyNow.com"]["reason"])
        self.assertIn("NOT verified",SOURCE_CANDIDATES["Hart Energy"]["reason"])
        self.assertEqual(len(SECTOR_SOURCE_PLAN),6)

    def test_single_provider_in_sector_is_a_gap_not_healthy_category(self):
        x=audit({"articles":[story()]},{"completed_utc":NOW.isoformat()})
        self.assertEqual(x["beat_health"]["Natural Gas"]["status"],
                         "single_publisher_dependency")
        self.assertIn("LNG",x["beat_gaps"])
        self.assertEqual(x["feed_connection_successes"],0)

    def test_two_independent_publishers_only_qualify_their_beat(self):
        a=story()
        b=story("Utility Dive News",i=2)
        b["title"]="Texas natural gas pipeline expansion secures new capacity contracts"
        x=audit({"articles":[a,b]},{"completed_utc":NOW.isoformat()})
        self.assertEqual(x["beat_health"]["Natural Gas"]["observed_source_count"],2)
        self.assertEqual(x["beat_health"]["Natural Gas"]["status"],
                         "publisher_diverse_research_only")
        self.assertNotIn("Natural Gas",x["beat_gaps"])
        self.assertIn("Power & Electricity",x["beat_gaps"])
        self.assertEqual(x["beat_health"]["Natural Gas"]["independent_editorial_publisher_count"],2)
        self.assertEqual(x["beat_health"]["Natural Gas"]["independent_editorial_domain_count"],2)
        self.assertEqual(x["beat_health"]["Natural Gas"]["distinct_editorial_events_24h"],2)

    def test_republished_same_headline_cannot_fill_distinct_event_quota(self):
        a=story("OilPrice.com News",i=21)
        b=story("Utility Dive News",i=22)
        # Different publishers and URLs, but the same development.
        x=audit({"articles":[a,b]},{"completed_utc":NOW.isoformat()})
        gas=x["beat_health"]["Natural Gas"]
        self.assertEqual(gas["independent_editorial_publisher_count"],2)
        self.assertEqual(gas["independent_editorial_domain_count"],2)
        self.assertEqual(gas["distinct_editorial_events_24h"],1)
        self.assertEqual(gas["likely_republished_editorial_links_24h"],1)
        self.assertEqual(gas["status"],"insufficient_distinct_editorial_events")
        self.assertIn("Natural Gas",x["beat_gaps"])

    def test_two_publisher_labels_same_domain_cannot_fill_diversity_gate(self):
        a=story("OilPrice.com News",i=23)
        b=story("Utility Dive News",i=24)
        b["title"]="Texas natural gas processing expansion expected to increase supply"
        b["url"]="https://story23.example.com/other-news"
        x=audit({"articles":[a,b]},{"completed_utc":NOW.isoformat()})
        gas=x["beat_health"]["Natural Gas"]
        self.assertEqual(gas["distinct_editorial_events_24h"],2)
        self.assertEqual(gas["independent_editorial_domain_count"],1)
        self.assertEqual(gas["status"],"single_domain_syndication_dependency")

    def test_eia_agency_is_not_counted_as_independent_journalism(self):
        a=story()
        b=story("EIA Today in Energy",i=2)
        result=audit({"articles":[a,b]},{"completed_utc":NOW.isoformat()})
        beat=result["beat_health"]["Natural Gas"]
        self.assertEqual(beat["observed_source_count"],2)
        self.assertEqual(beat["official_primary_source_count"],1)
        self.assertEqual(beat["independent_editorial_publisher_count"],1)
        self.assertEqual(beat["status"],"single_publisher_dependency")

    def test_retired_publisher_or_unverified_clock_not_fake_news(self):
        old=story("EIA Press Releases")
        future=story(i=3)
        future["first_collector_observed_utc"]=(NOW+timedelta(seconds=1)).isoformat()
        day=story(i=4)
        day["published_precision"]="day"
        product=story(i=5)
        product["source_role"]="official_data_product_notification"
        a=audit({"articles":[old,future,day,product]},{"completed_utc":NOW.isoformat()})
        self.assertEqual(a["beat_health"]["Natural Gas"]["publisher_dated_leads_24h"],0)
        self.assertGreaterEqual(sum(a["excluded_reason_counts"].values()),4)

    def test_cross_category_project_is_visible_to_infrastructure_research(self):
        r=story(beat="LNG")
        r["title"]="New LNG pipeline expansion approved in Louisiana"
        self.assertIn("Infrastructure & Investment",sector_labels(r))
        self.assertIn("LNG",sector_labels(r))
        x=audit({"articles":[r]},{"completed_utc":NOW.isoformat()})
        self.assertEqual(x["beat_health"]["Infrastructure & Investment"]["publisher_dated_leads_24h"],1)
        self.assertEqual(x["beat_health"]["LNG"]["publisher_dated_leads_24h"],1)

    def test_public_report_avoids_article_bodies(self):
        x=audit({"articles":[]},{"completed_utc":NOW.isoformat(),
                                 "sources":[{"source":"OilPrice.com News","connected":True,
                                             "newest_feed_published_utc":NOW.isoformat(),
                                             "relevant":0}]})
        with tempfile.TemporaryDirectory() as td:
            report(x,Path(td))
            self.assertIn("Natural Gas",(Path(td)/"sector_source_coverage.md").read_text())
            doc=json.loads((Path(td)/"sector_source_coverage.json").read_text())
            self.assertNotIn("article_body",json.dumps(doc))
            self.assertFalse(doc["newsletter_sent"])

if __name__=="__main__":
    unittest.main()
