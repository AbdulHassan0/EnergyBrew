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

    def test_syndicated_google_story_already_in_direct_rss_is_not_new_source(self):
        title="Cheniere approves major Sabine Pass LNG export expansion phase"
        indexed=g(1,source="Hart Energy",beat="LNG",title=title)
        direct={"title":title,"url":"https://oilprice.com/news/cheniere-lng-expansion",
                "source":"OilPrice.com News","editorial_candidate":True,
                "published_precision":"timestamp",
                "published_utc":(NOW-timedelta(hours=3)).isoformat(),
                "first_collector_observed_utc":(NOW-timedelta(hours=2)).isoformat()}
        result=audit({"leads":[indexed]},{"articles":[direct]},now=NOW)
        self.assertEqual(result["sector_top_missing_publishers"]["LNG"],[])
        self.assertEqual(result["excluded_reason_counts"]["already_covered_direct_RSS_event"],1)
        self.assertEqual(result["direct_publisher_events_compared"],1)

    def test_unverified_direct_rss_or_future_observation_cannot_suppress_gap(self):
        indexed=g(1,source="Hart Energy")
        direct={"title":indexed["title"],"url":"https://oilprice.com/news/same",
                "source":"OilPrice.com News","editorial_candidate":False,
                "published_precision":"timestamp",
                "published_utc":(NOW-timedelta(hours=3)).isoformat(),
                "first_collector_observed_utc":(NOW-timedelta(hours=2)).isoformat()}
        result=audit({"leads":[indexed]},{"articles":[direct]},now=NOW)
        self.assertEqual(len(result["sector_top_missing_publishers"]["Natural Gas"]),1)
        direct["editorial_candidate"]=True
        direct["first_collector_observed_utc"]=(NOW+timedelta(minutes=1)).isoformat()
        result=audit({"leads":[indexed]},{"articles":[direct]},now=NOW)
        self.assertEqual(len(result["sector_top_missing_publishers"]["Natural Gas"]),1)
        self.assertEqual(result["direct_publisher_events_compared"],0)

    def test_energynow_index_aliases_share_one_review_record_not_two_publishers(self):
        leads=[g(1,source="EnergyNow.com",beat="LNG",
                 title="New LNG export terminal secures long term supply deal"),
               g(2,source="EnergyNow",beat="LNG",
                 title="Argentina LNG project starts first phase of investment")]
        result=audit({"leads":leads},{"articles":[]},now=NOW)
        matches=result["sector_top_missing_publishers"]["LNG"]
        self.assertEqual(len(matches),1)
        self.assertEqual(matches[0]["distinct_indexed_headline_candidates_24h"],2)
        self.assertEqual(result["independent_newsroom_count_added"],0)

    def test_different_named_project_development_is_not_suppressed(self):
        direct={"title":"Cheniere approves LNG expansion project phase",
                "url":"https://oilprice.com/story/one",
                "source":"OilPrice.com News","editorial_candidate":True,
                "published_precision":"timestamp",
                "published_utc":(NOW-timedelta(hours=2)).isoformat(),
                "first_collector_observed_utc":(NOW-timedelta(hours=1)).isoformat()}
        indexed=g(4,source="Hart Energy",beat="LNG",
                  title="Venture Global signs separate LNG supply contract for 2030")
        result=audit({"leads":[indexed]},{"articles":[direct]},now=NOW)
        self.assertEqual(len(result["sector_top_missing_publishers"]["LNG"]),1)
        self.assertNotIn("already_covered_direct_RSS_event",result["excluded_reason_counts"])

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
