"""Source diversity and six-agent collector-lane fairness; network-free regressions."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError

from collector import SOURCES, SYSTEM_OPERATOR_SOURCES, parse_feed
from source_catalog import REFERENCE_SOURCES, PARKED_SOURCES, DAILY_SOURCES
from discovery import TOPICS, TOPIC_BEATS, BEAT_PRIORITY, run_discovery
from source_probe import CANDIDATES
from sector_agents import PROFILES, run_agent, combine_agents

NOW = datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc)
SHA = "c" * 40


def feed(title):
    return (
        "<rss version='2.0'><channel><item><title>"+title+"</title>"
        "<link>https://example.gov/news/energy-story</link>"
        "<pubDate>Mon, 30 Nov 2026 17:00:00 GMT</pubDate>"
        "</item></channel></rss>"
    ).encode()


def publisher(title):
    return {
        "title": title,
        "url": "https://source.example.org/release/pipeline",
        "source": "EIA What's New",
        "published_precision": "timestamp",
        "source_class": "official_agency",
        "published_utc": (NOW - timedelta(hours=1)).isoformat(),
    }


class SourcingTests(unittest.TestCase):
    def test_hosted_probe_winners_are_configured_and_niche_source_still_staged(self):
        names=dict(SOURCES)
        staged=dict(CANDIDATES)
        slow=dict(REFERENCE_SOURCES)
        self.assertEqual(slow["EIA What's New"],
                         "https://www.eia.gov/about/new/WNtest3.php")
        self.assertEqual(slow["ISO New England Newswire"],
                         "https://isonewswire.com/feed/")
        self.assertEqual(names["Renewable Energy World"],
                         "https://www.renewableenergyworld.com/feed/")
        self.assertEqual(staged["ISO New England Newswire"],
                         slow["ISO New England Newswire"])
        # USGS published an RSS endpoint but no last-24h story; do not
        # inflate publisher counts by pretending it is an active news source.
        self.assertIn("USGS National News Releases",staged)
        self.assertNotIn("USGS National News Releases",names)

    def test_six_agents_only_prefer_daily_source_pool(self):
        for agent in PROFILES.values():
            self.assertTrue(set(agent["preferred_sources"]) <=
                            set(dict(DAILY_SOURCES)))
            self.assertTrue(agent["source_policy"].startswith("daily_publisher"))
        self.assertIn("OilPrice.com News",PROFILES["lng"]["preferred_sources"])
        self.assertIn("Offshore Technology",PROFILES["lng"]["preferred_sources"])
        self.assertIn("Oil & Gas 360",PROFILES["lng"]["preferred_sources"])
        self.assertIn("Renewable Energy World",PROFILES["power"]["preferred_sources"])

    def test_eia_notification_is_official_and_iso_ne_is_system_operator(self):
        eia,_,_=parse_feed(feed("Henry Hub natural gas storage trends"),
                           "EIA What's New",NOW,48)
        iso,_,_=parse_feed(feed("PJM power grid capacity outage"),
                           "ISO New England Newswire",NOW,48)
        self.assertEqual(eia[0]["source_class"],"official_agency")
        self.assertEqual(iso[0]["source_class"],"system_operator_primary")
        self.assertIn("ISO New England Newswire",SYSTEM_OPERATOR_SOURCES)

    def test_all_doc_topics_owned_by_one_of_six_agents(self):
        self.assertEqual({topic for topic,_ in TOPICS},set(TOPIC_BEATS))
        self.assertEqual(set(TOPIC_BEATS.values()),set(BEAT_PRIORITY))
        sector_queries={p["slug"]:p["discovery_topics"] for p in PROFILES.values()}
        for topic in TOPIC_BEATS:
            self.assertTrue(any(topic in q for q in sector_queries.values()),topic)

    def test_gdelt_doc_budget_rotates_across_all_six_sectors_in_three_scans(self):
        with tempfile.TemporaryDirectory() as d:
            state,out=Path(d)/"discovery.json",Path(d)/"out"
            calls=[]
            def fetch(url):
                calls.append(url)
                return json.dumps({"articles":[]}).encode(),200
            selections=[]
            for scan in range(3):
                result=run_discovery(state,out,now=NOW+timedelta(hours=scan),
                                     fetcher=fetch,max_queries=2)
                self.assertEqual(result["topics_attempted"],2)
                self.assertEqual(sum(result["queries_attempted_by_sector"].values()),2)
                self.assertEqual(sum(result["queries_succeeded_by_sector"].values()),2)
                selections.extend(x["sector"] for x in result["topic_attempts"])
            self.assertEqual(set(selections),set(BEAT_PRIORITY))
            self.assertEqual(len(calls),6)
            self.assertEqual(len(json.loads(state.read_text())["topics"]),6)

    def test_throttle_aborts_budgeted_sector_rotation_without_extra_requests(self):
        with tempfile.TemporaryDirectory() as d:
            calls=[]
            def limited(url):
                calls.append(url)
                raise HTTPError(url,429,"Throttled",{},None)
            state=Path(d)/"disc.json"
            r=run_discovery(state,Path(d)/"out",now=NOW,fetcher=limited,max_queries=4)
            self.assertEqual(r["topics_attempted"],1)
            self.assertEqual(len(calls),1)
            second=run_discovery(state,Path(d)/"out",now=NOW+timedelta(minutes=10),
                                 fetcher=limited,max_queries=4)
            self.assertEqual(second["topics_attempted"],0)
            self.assertEqual(len(calls),1)

    def test_infrastructure_agent_sees_material_project_cross_sector_and_dedups(self):
        p=publisher("Venture Global LNG terminal expansion reaches final investment decision")
        # This fixture is a genuine energy project release from a publisher,
        # not the EIA What's New statistical data-product notification feed.
        p["source"]="EIA Today in Energy"
        lng=run_agent("lng",[p],[],[],now=NOW,snapshot_sha=SHA)
        infra=run_agent("infrastructure",[p],[],[],now=NOW,snapshot_sha=SHA)
        self.assertEqual(lng["publisher_dated_count"],1)
        self.assertEqual(infra["publisher_dated_count"],1)
        self.assertEqual(infra["publisher_dated_candidates"][0]["category"],
                         "Infrastructure & Investment")
        self.assertEqual(infra["publisher_dated_candidates"][0]["original_primary_sector"],"LNG")
        all_results=[run_agent(slug,[p],[],[],now=NOW,snapshot_sha=SHA)
                     for slug in PROFILES]
        digest=combine_agents(all_results)
        self.assertEqual(len(digest["edition_research_candidates"]),1)

    def test_feed_health_measures_publication_activity_separately_from_http_connection(self):
        source="EIA Today in Energy"
        health={source:{
            "last_success_utc":(NOW-timedelta(hours=1)).isoformat(),
            "newest_feed_published_utc":(NOW-timedelta(hours=55)).isoformat(),
            "consecutive_failures":0}}
        r=run_agent("natural_gas",[],[],[],now=NOW,source_health=health,
                    snapshot_sha=SHA)
        self.assertEqual(r["source_health"][source]["state"],
                         "connected_but_no_recent_publications")
        health[source]["newest_feed_published_utc"]=(NOW-timedelta(hours=2)).isoformat()
        active=run_agent("natural_gas",[],[],[],now=NOW,source_health=health,
                         snapshot_sha=SHA)
        self.assertEqual(active["source_health"][source]["state"],
                         "recent_publisher_activity")

    def test_successful_publisher_collection_reruns_sector_research_without_network(self):
        text=(Path(__file__).resolve().parents[1]/".github/workflows/sector-agents.yml").read_text()
        self.assertIn("workflow_run:",text)
        self.assertIn('workflows: ["EnergyBrew live RSS collection",',text)
        self.assertIn('"EnergyBrew publisher expansion bootstrap", "EnergyBrew Google News sector discovery"]',text)
        self.assertIn("github.event.workflow_run.conclusion == 'success'",text)
        self.assertIn("sector_agents.py run",text)
        self.assertNotIn("python collector.py --",text)
        self.assertNotIn("python discovery.py --",text)

    def test_each_agent_gets_its_own_sector_query_health_from_shared_budget(self):
        topic="us_natural_gas"
        r=run_agent("natural_gas",[],[],[],now=NOW,snapshot_sha=SHA,
                    discovery_topic_health={topic:{
                        "last_attempt_utc":NOW.isoformat(),
                        "last_success_utc":NOW.isoformat(),
                    }},discovery_provider_cooldown=(NOW+timedelta(hours=2)).isoformat())
        self.assertEqual(r["discovery_topic_health"][topic]["state"],"recent_query_success")
        self.assertEqual(r["global_discovery_cooldown_until_utc"],
                         (NOW+timedelta(hours=2)).isoformat())
        self.assertNotIn("oil_refining",r["discovery_topic_health"])


if __name__=="__main__":
    unittest.main()
