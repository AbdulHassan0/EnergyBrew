"""Headline intelligence must never turn announced or possible actions into fact."""
import unittest
from datetime import datetime, timedelta, timezone

from market_intelligence import headline_intelligence, literal_quantities
from research_desk import assemble
from site_builder import export_story


class MarketIntelligenceTests(unittest.TestCase):
    def test_forecast_vs_realized_demand(self):
        x = headline_intelligence("Goldman Sachs expects 52 GW of new US data-center capacity by 2028")
        self.assertEqual(x["event_stage"], "forecast_or_scenario")
        self.assertEqual(x["quantities_quoted_from_headline"], ["52 GW"])
        self.assertEqual(x["years_mentioned"], ["2028"])
        self.assertIn("power", x["market_channels_mentioned"])
        self.assertFalse(x["source_facts_verified"])
        self.assertFalse(x["market_impact_verified"])
        self.assertEqual(x["impact_direction"], "not_assessed")

    def test_approval_is_not_existing_flow(self):
        x = headline_intelligence("FERC approves 2 Bcf/d gas pipeline expansion in Louisiana")
        self.assertEqual(x["event_stage"], "approval_or_investment_decision")
        self.assertEqual(x["quantities_quoted_from_headline"], ["2 Bcf/d"])
        self.assertIn("Louisiana", x["geographies_mentioned"])
        self.assertIn("enter service", x["research_question"])

    def test_opec_requested_capacity(self):
        x = headline_intelligence("Iraq seeks 5.9 million bpd OPEC capacity for 2027")
        self.assertEqual(x["event_stage"], "proposal_or_intent")
        self.assertEqual(x["quantities_quoted_from_headline"], ["5.9 million bpd"])
        self.assertEqual(x["years_mentioned"], ["2027"])

    def test_hormuz_possibility_not_disruption(self):
        x = headline_intelligence("Iran may block oil tankers through Strait of Hormuz")
        self.assertEqual(x["event_stage"], "risk_or_possibility")
        self.assertIn("transport_and_logistics", x["market_channels_mentioned"])
        self.assertIn("Strait of Hormuz", x["geographies_mentioned"])

    def test_outage_is_priority_source_check(self):
        x = headline_intelligence("US natural gas pipeline shuts down after outage")
        self.assertEqual(x["event_stage"], "operational_disruption_report")
        self.assertEqual(x["editorial_triage"], "priority_source_verification")
        self.assertIn("measured volumes", x["research_question"])

    def test_recovery_precedes_outage(self):
        x = headline_intelligence("Natural gas pipeline resumes service after outage")
        self.assertEqual(x["event_stage"], "operational_recovery_report")

    def test_incident_does_not_imply_capacity_loss(self):
        x = headline_intelligence("Oil tanker attacked off Iran")
        self.assertEqual(x["event_stage"], "incident_reported")
        self.assertIn("actually affected", x["research_question"])

    def test_range_exact_and_money_not_double_counted(self):
        self.assertEqual(literal_quantities(
            "Cheniere approves 6.5–7 mtpa LNG capacity, $22.8B project"),
            ["6.5–7 mtpa", "$22.8B"])

    def test_years_not_quantities(self):
        x = headline_intelligence("LNG plant plans to start in 2028 or 2029")
        self.assertEqual(x["quantities_quoted_from_headline"], [])
        self.assertEqual(x["years_mentioned"], ["2028", "2029"])

    def test_no_unjustified_intelligence(self):
        x = headline_intelligence("Energy executives meet at industry forum")
        self.assertEqual(x["event_stage"], "not_classified")
        self.assertEqual(x["market_channels_mentioned"], [])
        self.assertEqual(x["impact_direction"], "not_assessed")
        self.assertEqual(headline_intelligence(None)["event_stage"], "not_classified")

    def test_project_noun_is_not_a_forecast(self):
        x = headline_intelligence("XRG YPF Eni take FID on $51bn Argentina LNG project")
        self.assertEqual(x["event_stage"], "approval_or_investment_decision")
        self.assertNotEqual(x["event_stage"], "forecast_or_scenario")

    def test_funding_is_not_a_contract_or_forecast(self):
        x = headline_intelligence("CIP secures funding for La Alegria Solar project in Mexico")
        self.assertEqual(x["event_stage"], "financing_or_funding")
        self.assertIn("conditional", x["research_question"])

    def test_restarting_construction_talks_not_actual_operational_recovery(self):
        x = headline_intelligence("Japan opens talks on LNG carrier construction restart")
        self.assertEqual(x["event_stage"], "proposal_or_intent")

    def test_price_move_not_swallowed_by_incident_reference(self):
        x = headline_intelligence("Oil Prices Climb as Iran Intensifies Attacks on Tankers")
        self.assertEqual(x["event_stage"], "market_price_claim")
        self.assertEqual(x["impact_direction"], "not_assessed")

    def test_bank_demand_outlook_is_recognized(self):
        x = headline_intelligence("Goldman Sachs Sees U.S. Natural Gas Demand Surging on Data Center Boom")
        self.assertEqual(x["event_stage"], "forecast_or_scenario")

    def test_policy_vote_distinct_from_operational_decision(self):
        x = headline_intelligence("Taiwan votes in favour of return to nuclear energy")
        self.assertEqual(x["event_stage"], "policy_vote_reported")

    def test_desk_export_pipeline_keeps_no_automatic_summary(self):
        now = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)
        item = {"url": "https://example.org/ferc-gas",
                "title": "FERC approves 2 Bcf/d gas pipeline expansion in Louisiana",
                "published_utc": (now - timedelta(hours=1)).isoformat(),
                "published_precision": "timestamp", "source": "Agency"}
        desk = assemble([item], [], [], now=now)
        self.assertEqual(desk["selected_research_links"], 1)
        self.assertEqual(desk["intelligence_review_queue"][0]["url"], item["url"])
        story = desk["stories"][0]
        export = export_story(story)
        self.assertEqual(export["market_intelligence"]["event_stage"],
                         "approval_or_investment_decision")
        self.assertEqual(export["editorial_status"], "research_only_not_approved")
        self.assertNotIn("summary", export)


if __name__ == "__main__":
    unittest.main()
