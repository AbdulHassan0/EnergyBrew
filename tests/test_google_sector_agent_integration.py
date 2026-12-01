"""Google RSS is a useful extra sector research lane, NEVER direct publisher reporting."""
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path

from google_news_discovery import PROVIDER
from research_desk import entry
from sector_agents import PROFILES, run_agent

NOW=datetime(2026,11,30,18,0,tzinfo=timezone.utc)
SHA="a"*40

def lead(title="LNG exports disrupted as natural gas pipeline expansion delayed"):
    return {
        "url":"https://news.google.com/rss/articles/CBMiGoogleResearchOnly123",
        "title":title,
        "domain":"news.google.com",
        "discovery_provider":PROVIDER,
        "google_news_feed_utc":(NOW-timedelta(hours=2)).isoformat(),
        "first_collector_observed_utc":(NOW-timedelta(hours=1)).isoformat(),
        "publisher_hint":"Reuters",
        "discovery_sector":"LNG",
        "published_time_verified":False,
        "publisher_published_utc":None,
        "editorial_candidate":False,
        "source_role":"aggregator_link_review_only",
        "relevance_score":60,
    }


class GoogleSectorResearchIntegrationTests(unittest.TestCase):
    def test_google_index_time_is_not_original_publication_time(self):
        row=entry(lead(),"global_discovery",NOW)
        self.assertIsNotNone(row)
        self.assertEqual(row["origin"],"global_discovery")
        self.assertFalse(row["publisher_time_verified"])
        self.assertEqual(row["date_confidence"],"not_verified")
        self.assertEqual(row["time_basis"],
            "google_news_search_feed_time_not_original_publication")
        self.assertEqual(row["source"],PROVIDER)
        self.assertEqual(row["aggregator_publisher_hint_unverified"],"Reuters")
        self.assertEqual(row["domain"],"news.google.com")
        self.assertFalse(row["independent_corroboration_verified"])

    def test_aggregator_cannot_fill_direct_publishers_even_if_seems_reliable(self):
        row=lead()
        self.assertIn("LNG",PROFILES["lng"]["beat"])
        research=run_agent("lng",[],[row],[],now=NOW,snapshot_sha=SHA)
        self.assertEqual(research["publisher_dated_count"],0)
        self.assertGreaterEqual(len(research["index_only_review"]),1)
        candidate=research["index_only_review"][0]
        self.assertFalse(candidate["publisher_time_verified"])
        self.assertEqual(candidate["source"],PROVIDER)
        self.assertEqual(candidate["aggregator_publisher_hint_unverified"],"Reuters")
        self.assertEqual(candidate["editorial_status"],"unapproved_research_lead")

    def test_google_index_different_publisher_hints_do_not_share_single_domain_cap(self):
        titles=[
            "Cheniere LNG export terminal advances new US cargo capacity",
            "Qatar LNG fleet expands with additional LNG tanker orders",
            "Golden Pass LNG completes construction of export train 2",
            "Pakistan secures LNG import cargo agreement with traders",
            "Argentina LNG export project reaches new investment milestone",
            "Venture Global LNG terminal approves expansion investment",
        ]
        hints=["Natural Gas Intelligence","Hart Energy","gCaptain",
               "Baird Maritime","RBN Energy","Reuters"]
        records=[]
        for i,(title,publisher) in enumerate(zip(titles,hints)):
            item=lead(title)
            item["url"]="https://news.google.com/rss/articles/CBMiDifferent"+str(i)
            item["publisher_hint"]=publisher
            records.append(item)
        found=run_agent("lng",[],records,[],now=NOW,snapshot_sha=SHA)
        self.assertEqual(found["publisher_dated_count"],0)
        self.assertGreaterEqual(len(found["index_only_review"]),4,found["index_only_review"])
        self.assertTrue(all(x["source"]==PROVIDER for x in found["index_only_review"]))
        self.assertTrue(all(not x["publisher_time_verified"] for x in found["index_only_review"]))
        self.assertGreaterEqual(len(set(x["aggregator_publisher_hint_unverified"]
                                     for x in found["index_only_review"])),4)

    def test_direct_rss_prevents_duplicate_google_review_of_same_chaniere_story(self):
        title="Cheniere Greenlights Major Sabine Pass LNG Export Expansion"
        rss={
            "title":title,
            "url":"https://gcaptain.com/cheniere-sabine-pass-lng-export-expansion/",
            "source":"gCaptain Maritime",
            "source_class":"specialist_publisher",
            "published_utc":(NOW-timedelta(hours=2)).isoformat(),
            "first_collector_observed_utc":(NOW-timedelta(hours=1)).isoformat(),
            "published_precision":"timestamp",
            "editorial_candidate":True,
        }
        index=lead(title)
        index["publisher_hint"]="gCaptain"
        result=run_agent("lng",[rss],[index],[],now=NOW,snapshot_sha=SHA)
        self.assertEqual(result["publisher_dated_count"],1)
        self.assertEqual(result["index_only_review"],[])
        self.assertEqual(result["discovery_duplicates_already_in_direct_rss_suppressed"],1)

    def test_late_google_index_results_cannot_backfill_morning_cutoff(self):
        item=lead()
        item["first_collector_observed_utc"]=(NOW+timedelta(minutes=1)).isoformat()
        research=run_agent("lng",[],[item],[],now=NOW,snapshot_sha=SHA)
        self.assertEqual(research["publisher_dated_count"],0)
        self.assertEqual(research["index_only_review"],[])

    def test_separate_google_and_direct_publisher_state_in_gha(self):
        root=Path(__file__).resolve().parents[1]/".github"/"workflows"
        source=(root/"google-news-sector-discovery.yml").read_text()
        agent=(root/"sector-agents.yml").read_text()
        self.assertIn("state/google_news.json",source)
        self.assertIn("state/google_news.json",agent)
        self.assertIn("EnergyBrew Google News sector discovery",agent)
        self.assertIn("public_collector_guard",source)
        self.assertNotIn("newsletter_delivery.py",source)
        self.assertNotIn("python collector.py --",source)

if __name__=="__main__":
    unittest.main()
