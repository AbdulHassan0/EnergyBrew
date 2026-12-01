"""Real headline regressions across all six independent EnergyBrew sectors.

Only high-confidence title evidence may recover Cross-sector/secondary beats.
No invented publisher verification, article bodies or multiple news events.
"""
import json
import unittest
from datetime import datetime, timezone
from editorial import evaluate
from research_desk import coverage_themes
from sector_taxonomy import secondary_themes
from sector_source_coverage import sector_labels
from sector_agents import run_agent,combine_agents,PROFILES

NOW=datetime(2026,11,30,18,tzinfo=timezone.utc)
SHA="a"*40


def story(title, source="Utility Dive News", i=1):
    return {
        "title":title,
        "source":source,
        "url":f"https://example.net/reports/{i}",
        "published_utc":"2026-11-30T17:05:00+00:00",
        "first_collector_observed_utc":"2026-11-30T17:09:00+00:00",
        "published_precision":"timestamp",
        "source_class":"specialist_publisher",
        "editorial_candidate":True,
    }


class CrossSectorRecoveryTests(unittest.TestCase):
    def test_spp_power_transmission_plan_recovers_from_cross_sector(self):
        title="SPP expands with new Colorado member, $22.8B transmission plan"
        self.assertEqual(evaluate(title)["category"],"Power & Electricity")
        self.assertIn("Infrastructure & Investment",
                      coverage_themes(title,"Power & Electricity"))
        self.assertEqual(set(coverage_themes(title,"Power & Electricity")),
                         set(sector_labels({"title":title,"category":"Power & Electricity"})))

    def test_nuclear_fuel_uranium_enrichment_licensed_is_power_related(self):
        title="NRC Licenses World's First Commercial Laser Uranium Enrichment Plant"
        self.assertEqual(evaluate(title)["category"],"Power & Electricity")
        self.assertIn("Power & Electricity",
                      secondary_themes(title,"Power & Electricity"))
        self.assertNotIn("Oil & Energy",secondary_themes(title,"Power & Electricity"))

    def test_niger_oil_fields_has_explicit_oil_market_hook(self):
        self.assertEqual(evaluate(
            "Niger Strips China’s CNPC of Undeveloped Oil Fields")["category"],
            "Oil & Energy")

    def test_national_grid_capex_secondary_infrastructure_evidence(self):
        headline="UK National Grid Plans $15.7 Billion Investment in Power Distribution"
        primary=evaluate(headline)["category"]
        self.assertIn(primary,("Power & Electricity","Infrastructure & Investment"))
        self.assertIn("Infrastructure & Investment",secondary_themes(headline,primary))

    def test_gas_and_lng_expansion_title_is_one_report_eligible_two_analysts(self):
        title="Venture Global LNG terminal expansion approval enables new natural gas feedgas pipeline"
        row=story(title,i=3)
        results=[run_agent(slug,[row],[],[],now=NOW,snapshot_sha=SHA)
                 for slug in PROFILES]
        self.assertGreaterEqual(next(x for x in results
                    if x["beat"]=="LNG")["publisher_dated_count"],1)
        self.assertGreaterEqual(next(x for x in results
                    if x["beat"]=="Infrastructure & Investment")["publisher_dated_count"],1)
        result=combine_agents(results)
        self.assertEqual(len(result["edition_research_candidates"]),1)
        self.assertFalse(result["publication_approved"])

    def test_geopolitical_energy_exposure_goes_to_oil_research_without_duplication(self):
        title="Iranian missile attacks disrupt oil tanker shipping through Strait of Hormuz"
        self.assertEqual(evaluate(title)["category"],"Geopolitics")
        self.assertIn("Oil & Energy",secondary_themes(title,"Geopolitics"))
        row=story(title,source="OilPrice.com News",i=4)
        results=[run_agent(slug,[row],[],[],now=NOW,snapshot_sha=SHA)
                 for slug in PROFILES]
        self.assertEqual(next(x for x in results
                    if x["beat"]=="Geopolitics")["publisher_dated_count"],1)
        self.assertEqual(next(x for x in results
                    if x["beat"]=="Oil & Energy")["publisher_dated_count"],1)
        self.assertEqual(len(combine_agents(results)["edition_research_candidates"]),1)

    def test_politics_without_energy_hard_signal_does_not_get_sector(self):
        txt="Parliamentary election poll sparks debate over political power"
        self.assertEqual(secondary_themes(txt,"Cross-sector"),[])
        self.assertEqual(evaluate(txt)["category"],"Cross-sector")

    def test_generic_software_data_center_investment_not_physical_energy_infra(self):
        txt="Data center company invests in new AI software platform"
        self.assertNotIn("Power & Electricity",secondary_themes(txt,"Cross-sector"))
        self.assertNotIn("Infrastructure & Investment",secondary_themes(txt,"Cross-sector"))

    def test_unit_source_article_does_not_become_six_publisher_stories(self):
        txt="FERC approved gas pipeline capacity expansion to LNG export terminal"
        x=story(txt,i=5)
        rows=[run_agent(slug,[x],[],[],now=NOW,snapshot_sha=SHA)
              for slug in PROFILES]
        edition=combine_agents(rows)
        self.assertLessEqual(len(edition["edition_research_candidates"]),1)
        self.assertEqual(edition["fact_checked"],False)

if __name__=="__main__":
    unittest.main()
