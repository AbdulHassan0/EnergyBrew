"""Independent sector research: multi-story coverage, provenance and safety."""
import json
import unittest
from datetime import datetime, timedelta, timezone
from sector_agents import PROFILES, PROFILE_DATA, run_agent, combine_agents, prompt_fingerprint
from news_quality import FOCUS_MAX_STORIES, FOCUS_MAX_PER_BEAT

NOW=datetime(2026,11,30,18,tzinfo=timezone.utc)
SHA="f"*40

def publisher(i,title,source="EIA Today in Energy"):
    return {"title":title,"url":f"https://publisher{i}.example.org/articles/{i}",
            "source":source,"source_class":"official_agency",
            "published_precision":"timestamp",
            "published_utc":(NOW-timedelta(hours=1)).isoformat()}

def index(i,title):
    return {"title":title,"url":f"https://index{i}.example.org/story/{i}",
            "discovery_provider":"GDELT GAL RSS",
            "gdelt_first_seen_utc":(NOW-timedelta(hours=1)).isoformat()}

class SectorAgentTests(unittest.TestCase):
    def test_six_distinct_playbooks_source_preferences_and_scoring_rules(self):
        self.assertEqual(len(PROFILES),6)
        self.assertEqual(len({p["beat"] for p in PROFILE_DATA}),6)
        self.assertEqual(len({tuple(p["signals"]) for p in PROFILE_DATA}),6)
        for p in PROFILE_DATA:
            self.assertEqual(len(prompt_fingerprint(p)),16)
            self.assertGreaterEqual(len(p["preferred_sources"]),1)
            self.assertGreaterEqual(len(p["discovery_topics"]),3)

    def test_three_natural_gas_stories_not_one_and_no_gasoline(self):
        rows=[publisher(1,"Henry Hub natural gas storage draw tightens supply"),
              publisher(2,"Haynesville natural gas production drops after outages"),
              publisher(3,"US natural gas pipeline constraints boost regional gas demand"),
              publisher(4,"Gasoline pump prices fall after holiday")]
        r=run_agent("natural_gas",rows,[],[],now=NOW,snapshot_sha=SHA)
        self.assertEqual(r["publisher_dated_count"],3,r)
        self.assertTrue(all(x["category"]=="Natural Gas" for x in r["publisher_dated_candidates"]))
        self.assertFalse(r["model_used"])
        self.assertEqual(r["summaries_written"],0)

    def test_power_agent_is_independent_of_oil_agent(self):
        x=publisher(1,"PJM electricity power grid reliability capacity outage",source="Utility Dive News")
        power=run_agent("power",[x],[],[],now=NOW,snapshot_sha=SHA)
        oil=run_agent("oil",[x],[],[],now=NOW,snapshot_sha=SHA)
        self.assertEqual(power["publisher_dated_count"],1)
        self.assertEqual(oil["publisher_dated_count"],0)

    def test_index_date_never_promoted_to_original_publisher_date(self):
        a=run_agent("lng",[],[index(5,"Cameron LNG export terminal outage disrupts feedgas supply")],
                    [],now=NOW,snapshot_sha=SHA)
        self.assertEqual(a["publisher_dated_count"],0)
        self.assertEqual(len(a["index_only_review"]),1)
        self.assertFalse(a["index_only_review"][0]["publisher_time_verified"])

    def test_issuer_claim_cannot_displace_direct_publisher(self):
        release={"url":"https://issuer.example.org/lng",
                 "title":"LNG terminal expansion reaches final investment decision",
                 "provider":"Press Release Feed","feed_published_utc":NOW.isoformat()}
        a=run_agent("lng",[],[],[release],now=NOW,snapshot_sha=SHA)
        self.assertEqual(a["publisher_dated_count"],0)
        self.assertEqual(len(a["issuer_claims_review"]),1)

    def test_late_first_observation_never_enters_cutoff(self):
        x=publisher(1,"Henry Hub natural gas storage report")
        x["first_collector_observed_utc"]=(NOW+timedelta(minutes=2)).isoformat()
        a=run_agent("natural_gas",[x],[],[],now=NOW,snapshot_sha=SHA)
        self.assertEqual(a["publisher_dated_count"],0)
        self.assertEqual(a["excluded_reason_counts"].get("observed_after_cutoff"),1)

    def test_legacy_reference_publisher_stays_out_of_daily_headline_queue(self):
        article=publisher(123,"Henry Hub natural gas supply outage",
                          source="DOE Hydrocarbons Releases")
        agent=run_agent("natural_gas",[article],[],[],now=NOW,snapshot_sha=SHA)
        self.assertEqual(agent["publisher_dated_count"],0)
        self.assertEqual(agent["excluded_reason_counts"].get("non_daily_publisher_source"),1)

    def test_no_filler_if_sector_sources_are_empty(self):
        a=[run_agent(slug,[],[],[],now=NOW,snapshot_sha=SHA) for slug in PROFILES]
        d=combine_agents(a)
        self.assertEqual(d["edition_research_candidates"],[])
        self.assertTrue(all(n==0 for n in d["per_category_counts"].values()))

    def test_combined_edition_picks_multiple_from_same_sector(self):
        gas=[publisher(1,"Henry Hub natural gas storage draw raises prices"),
             publisher(2,"Haynesville natural gas producers resume output after outage"),
             publisher(3,"US natural gas demand forecast rises after cold weather")]
        grid=[publisher(4,"PJM power grid electricity reliability transmission approved",
                        source="Utility Dive News")]
        a=[run_agent(slug,gas+grid,[],[],now=NOW,snapshot_sha=SHA) for slug in PROFILES]
        d=combine_agents(a)
        self.assertGreaterEqual(d["per_category_counts"]["Natural Gas"],2)
        self.assertEqual(d["per_category_counts"]["Power & Electricity"],1)
        self.assertTrue(d["no_single_story_category_cap"])
        self.assertFalse(d["publication_approved"])

    def test_combination_fails_without_six_and_same_snapshot(self):
        a=[run_agent(slug,[],[],[],now=NOW,snapshot_sha=SHA) for slug in PROFILES]
        with self.assertRaisesRegex(ValueError,"Missing"):
            combine_agents(a[:-1])
        a[-1]["snapshot_sha"]="a"*40
        with self.assertRaisesRegex(ValueError,"immutable snapshot"):
            combine_agents(a)

    def test_domain_diversity_cap_applies_within_sector(self):
        rows=[publisher(i,f"Henry Hub natural gas storage volumes change by {i} bcf")
              for i in range(10)]
        for row in rows:
            row["url"]=row["url"].replace(row["url"].split("/")[2],"same.example.org")
        a=run_agent("natural_gas",rows,[],[],now=NOW,snapshot_sha=SHA)
        self.assertLessEqual(a["publisher_dated_count"],2)

    def test_multi_story_global_focus_limit(self):
        self.assertGreaterEqual(FOCUS_MAX_STORIES,18)
        self.assertGreaterEqual(FOCUS_MAX_PER_BEAT,4)

    def test_sparse_single_publisher_still_allows_several_stories_in_each_field(self):
        def one(i,title):
            row=publisher(i,title,source="OilPrice.com News")
            row["url"]=f"https://oilprice.com/news/{i}"
            row["source_class"]="specialist_publisher"
            return row
        stories=[
            one(1,"China LNG imports fall amid winter gas demand changes"),
            one(2,"Qatar LNG project output recovers as export cargoes rise"),
            one(3,"Iraq OPEC crude oil production quota negotiations begin"),
            one(4,"Brent crude refinery shutdown disrupts diesel supply"),
            one(5,"Russia LNG imports shift after European energy sanctions"),
        ]
        agents=[run_agent(slug,stories,[],[],now=NOW,snapshot_sha=SHA)
                for slug in PROFILES]
        result=combine_agents(agents)
        self.assertGreaterEqual(result["per_category_counts"]["LNG"],2,result)
        self.assertGreaterEqual(result["per_category_counts"]["Oil & Energy"],2,result)
        self.assertIsNotNone(result["publisher_concentration_warning"])

    def test_editor_rejects_forged_origin_in_a_primary_agent_candidate(self):
        articles=[publisher(1,"Henry Hub natural gas storage draw")]
        agents=[run_agent(slug,articles,[],[],now=NOW,snapshot_sha=SHA)
                for slug in PROFILES]
        natural=next(row for row in agents if row["agent"]=="natural_gas")
        natural["publisher_dated_candidates"][0]["origin"]="global_discovery"
        with self.assertRaisesRegex(ValueError,"provenance"):
            combine_agents(agents)

    def test_no_copyrighted_text_or_summary_in_public_output(self):
        a=run_agent("natural_gas",[publisher(1,"Henry Hub natural gas storage draw")],
                    [],[],now=NOW,snapshot_sha=SHA)
        payload=json.dumps(a)
        for key in ("summary_excerpt","article_body","full_text"):
            self.assertNotIn(key,payload)

if __name__=="__main__":
    unittest.main()
