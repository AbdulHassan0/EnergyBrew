"""Potential publisher discovery must not be counted as source licensing or news."""
import tempfile
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from source_opportunity_desk import audit,report

NOW=datetime(2026,11,30,18,0,tzinfo=timezone.utc)


def g(i,source="Natural Gas Intelligence",beat="Natural Gas",
      title="Haynesville natural gas production falls amid pipeline limits"):
    return {
        "title":title,"url":f"https://news.google.com/rss/articles/CBMi{i}",
        "discovery_provider":"Google News RSS Search",
        "publisher_hint":source,
        "google_news_feed_utc":(NOW-timedelta(hours=2)).isoformat(),
        "first_collector_observed_utc":(NOW-timedelta(hours=1)).isoformat(),
        "relevance_score":60,"topics":[beat],
        "published_time_verified":False,
    }


class OpportunityDeskTests(unittest.TestCase):
    def test_unverified_natural_gas_sources_prioritized_not_approved(self):
        data={"leads":[g(1),g(2,title="Henry Hub gas storage unexpectedly plunges"),
                       g(3,source="Hart Energy"),
                       g(4,source="TradingView"),
                       g(5,source="OilPrice.com News"),
                       g(6,source="Crude Oil Prices Today | OilPrice.com")]}
        got=audit(data,{"articles":[]},now=NOW)
        hints=got["sector_top_missing_publishers"]["Natural Gas"]
        self.assertEqual(hints[0]["publisher_hint_unverified"],"Natural Gas Intelligence")
        self.assertEqual(hints[0]["distinct_indexed_headline_candidates_24h"],2)
        self.assertIn("Hart Energy",[x["publisher_hint_unverified"] for x in hints])
        self.assertNotIn("TradingView",[x["publisher_hint_unverified"] for x in hints])
        self.assertNotIn("OilPrice.com News",[x["publisher_hint_unverified"] for x in hints])
        self.assertNotIn("Crude Oil Prices Today | OilPrice.com",[x["publisher_hint_unverified"] for x in hints])
        self.assertFalse(hints[0]["licensed_for_commercial_syndication"])
        self.assertFalse(hints[0]["direct_rss_feed_verified"])
        self.assertIn("written permission",hints[0]["existing_candidate_review"].lower())
        self.assertEqual(got["independent_newsroom_count_added"],0)

    def test_late_or_stale_or_missing_first_observed_is_not_fresh_daily_opportunity(self):
        old=g(1)
        old["google_news_feed_utc"]=(NOW-timedelta(hours=29)).isoformat()
        late=g(2)
        late["first_collector_observed_utc"]=(NOW+timedelta(minutes=1)).isoformat()
        missing=g(3)
        missing.pop("first_collector_observed_utc")
        got=audit({"leads":[old,late,missing]},{"articles":[]},now=NOW)
        self.assertEqual(got["sector_top_missing_publishers"]["Natural Gas"],[])
        self.assertEqual(got["excluded_reason_counts"]["not_valid_for_snapshot"],3)

    def test_duplicate_story_same_publisher_and_exact_index_not_counted_twice(self):
        same=g(1)
        a=g(2,title=same["title"])
        b=g(2,title=same["title"])
        got=audit({"leads":[same,a,b]},{"articles":[]},now=NOW)
        n=got["sector_top_missing_publishers"]["Natural Gas"][0]
        self.assertEqual(n["distinct_indexed_headline_candidates_24h"],1)

    def test_no_page_body_or_publishing_path_written(self):
        got=audit({"leads":[g(1)]},{"articles":[]},now=NOW)
        with tempfile.TemporaryDirectory() as td:
            report(got,Path(td))
            text=(Path(td)/"source_opportunities.md").read_text()
            self.assertIn("unverified",text)
            self.assertFalse(got["commercial_rights_granted"])
            self.assertTrue((Path(td)/"source_opportunities.json").exists())

    def test_corrupt_publisher_state_fails_closed(self):
        with self.assertRaises(ValueError):
            audit({"leads":[]},{"articles":"bad"},now=NOW)

if __name__=="__main__":
    unittest.main()
