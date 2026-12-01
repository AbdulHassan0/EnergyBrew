"""TLDR-like story discipline: short, significant, diverse, and source-grounded.

This is newsroom processing only. Nothing is sent, fact-checked, or published.
"""
import unittest
from datetime import datetime, timedelta, timezone

from news_quality import curate_focus, review_short_summary
from research_desk import assemble

NOW = datetime(2026, 11, 30, 20, 0, tzinfo=timezone.utc)


def rss(i, title, *, category=None, age=2, source="Energy Bureau", source_class="official_agency"):
    return {
        "url": f"https://publisher{i}.example.com/news/{i}",
        "title": title, "source": source, "source_class": source_class,
        "published_utc": (NOW - timedelta(hours=age)).isoformat(),
        "published_precision": "timestamp",
    }


def indexed(i, title, *, age=2):
    return {
        "url": f"https://index{i}.example.com/news/{i}",
        "title": title, "discovery_provider": "GDELT GAL RSS",
        "gdelt_first_seen_utc": (NOW - timedelta(hours=age)).isoformat(),
    }


def release(i, title):
    return {
        "url": f"https://issuer{i}.example.com/news/{i}",
        "title": title, "provider": "Release Wire",
        "feed_published_utc": (NOW - timedelta(hours=2)).isoformat(),
    }


class CurationTests(unittest.TestCase):
    def test_primary_never_promotes_gdelt_or_company_claims(self):
        r = assemble(
            [rss(1, "Henry Hub natural gas storage draw raises market concerns")],
            [indexed(2, "Venture Global LNG terminal expansion reaches FID")],
            [release(3, "PJM grid expansion plan approved")],
            now=NOW,
        )
        focus = r["editorial_focus"]
        self.assertEqual(focus["primary_count"], 1)
        self.assertEqual(focus["primary_publisher_dated"][0]["origin"], "official_rss")
        self.assertEqual(len(focus["discovery_index_only_review"]), 1)
        self.assertEqual(len(focus["issuer_claims_review"]), 1)
        self.assertEqual(focus["briefs_written"], 0)
        self.assertFalse(focus["source_text_available_for_summary"])

    def test_old_publisher_story_cannot_displace_fresh_daily_news(self):
        r = assemble([
            rss(1, "Venture Global LNG terminal expansion approved", age=120),
            rss(2, "Henry Hub natural gas storage draws tighten supply", age=2),
        ], [], [], now=NOW)
        focus = r["editorial_focus"]
        self.assertEqual(focus["primary_count"], 1)
        self.assertIn("Henry Hub", focus["primary_publisher_dated"][0]["title"])
        self.assertEqual(focus["excluded_reason_counts"].get("older_than_focus_window"), 1)

    def test_six_beats_not_artificially_filled(self):
        r = assemble([rss(1, "WTI crude oil inventories fall sharply")], [], [], now=NOW)
        focus = r["editorial_focus"]
        self.assertEqual(focus["primary_count"], 1)
        self.assertEqual(len(focus["primary_missing_beats"]), 5)

    def test_no_single_domain_dominates_primary(self):
        rows = [rss(i, f"Crude oil refinery production cut {i} million bpd")
                for i in range(10)]
        for row in rows:
            row["url"] = row["url"].replace(row["url"].split("/")[2], "same.example.com")
        r = assemble(rows, [], [], now=NOW)
        chosen = r["editorial_focus"]["primary_publisher_dated"]
        self.assertLessEqual(len(chosen), 2)

    def test_first_pass_covers_qualifying_beats_even_when_lng_outscores(self):
        rows = [
            rss(1, "Woodside LNG terminal final investment decision lifts export capacity"),
            rss(2, "WTI crude oil inventories fall and refinery output contracts"),
            rss(3, "ERCOT power grid faces generation capacity outage"),
            rss(4, "Henry Hub natural gas storage report"),
        ]
        r = assemble(rows, [], [], now=NOW)
        self.assertEqual(r["editorial_focus"]["primary_count"], 4)
        categories = {x["category"] for x in r["editorial_focus"]["primary_publisher_dated"]}
        self.assertIn("LNG", categories)
        self.assertIn("Power & Electricity", categories)
        self.assertIn("Natural Gas", categories)
        self.assertIn("Oil & Energy", categories)

    def test_research_report_prioritizes_short_focus_before_extended_backlog(self):
        import json
        import tempfile
        from pathlib import Path
        from research_desk import generate
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            (p / "rss.json").write_text(json.dumps({"articles": [
                rss(1, "PJM electricity power grid capacity outage")
            ]}), encoding="utf-8")
            (p / "discovery.json").write_text(json.dumps({"leads": [
                indexed(2, "Venture Global LNG terminal expansion reaches FID")
            ]}), encoding="utf-8")
            r = generate(p / "rss.json", p / "discovery.json",
                         p / "missing.json", p / "out", now=NOW)
            report = (p / "out" / "desk.md").read_text(encoding="utf-8")
            self.assertIn("## Publisher-dated priority leads", report)
            self.assertIn("## Discovery-only leads requiring verification", report)
            self.assertIn("## Extended research backlog", report)
            self.assertLess(report.index("## Publisher-dated priority leads"),
                            report.index("## Discovery-only leads requiring verification"))
            self.assertLess(report.index("## Discovery-only leads requiring verification"),
                            report.index("## Extended research backlog"))
            self.assertEqual(r["editorial_focus"]["primary_count"], 1)

    def test_roadside_incident_near_lng_plant_is_not_primary_market_news(self):
        source = rss(1, "Person hit by vehicle while unloading trailer in front of Cameron LNG, police say")
        r = assemble([source], [], [], now=NOW)
        self.assertEqual(r["editorial_focus"]["primary_count"], 0)
        self.assertEqual(r["editorial_focus"]["excluded_reason_counts"].get("editorial_risk_flags"), 1)
        self.assertEqual(r["selected_research_links"], 0)
        self.assertEqual(r["held_from_main_reason_counts"].get("low_commercial_impact"), 1)
        self.assertIn("low_commercial_impact", r["held_research_review_links"][0]["hold_reasons"])

    def test_real_lng_terminal_outage_remains_high_priority(self):
        source = rss(1, "Cameron LNG terminal outage disrupts export feedgas supplies")
        r = assemble([source], [], [], now=NOW)
        self.assertEqual(r["editorial_focus"]["primary_count"], 1)
        self.assertIn("supply_change",
                      r["editorial_focus"]["primary_publisher_dated"][0]["explicit_market_signals"])

    def test_never_invent_read_time_or_two_sentence_summary(self):
        r = assemble([rss(1, "PJM electricity power grid expansion approved")],
                     [], [], now=NOW)
        row = r["editorial_focus"]["primary_publisher_dated"][0]
        self.assertIsNone(row["estimated_original_article_read_minutes"])
        self.assertEqual(row["summary_status"], "not_authored_requires_source_evidence")
        self.assertFalse(row["source_facts_verified"])

    def test_postcutoff_observation_cannot_enter_historical_focus(self):
        item = rss(1, "Woodside LNG terminal expansion reaches final investment decision")
        item["first_collector_observed_utc"] = (NOW + timedelta(minutes=15)).isoformat()
        r = assemble([item], [], [], now=NOW)
        focus = r["editorial_focus"]
        self.assertEqual(focus["primary_count"], 0)
        self.assertEqual(focus["excluded_reason_counts"].get(
            "first_local_observation_after_cutoff"), 1)

    def test_long_headline_flagged_for_editor_without_fabricating_rewrite(self):
        headline = (
            "A long headline about Henry Hub natural gas prices and storage capacity "
            "with several clauses that an editor needs to tighten for fast reading"
        )
        r = assemble([rss(1, headline)], [], [], now=NOW)
        story = r["editorial_focus"]["primary_publisher_dated"][0]
        self.assertEqual(story["title"], headline)
        self.assertTrue(story["headline_needs_condensing"])
        self.assertGreater(story["headline_word_count"], 17)

    def test_explicit_future_index_timestamp_cannot_be_fresh(self):
        r = assemble([], [indexed(1, "Venture Global LNG terminal expansion reaches FID", age=-2)],
                     [], now=NOW)
        self.assertEqual(r["editorial_focus"]["primary_count"], 0)
        self.assertEqual(len(r["editorial_focus"]["discovery_index_only_review"]), 0)

    def test_summary_rejects_fabricated_numbers(self):
        s = (
            "A U.S. LNG developer announced plans to increase export capacity by 30% "
            "after completing a feasibility study this week. The proposed expansion "
            "could change future Gulf Coast supply commitments, but construction and "
            "commissioning still require regulatory approvals before any volumes move."
        )
        evidence = [
            "The developer announced an export-capacity feasibility study.",
            "Construction and commissioning remain subject to approval.",
        ]
        r = review_short_summary(s, evidence)
        self.assertIn("numeric_claim_not_present_in_evidence", r["errors"])
        self.assertFalse(r["publication_approved"])

    def test_short_evidence_backed_copy_still_requires_editor_review(self):
        s = (
            "A U.S. LNG developer proposed a 30% capacity increase at its export "
            "facility after completing a new feasibility study this week. The project "
            "still needs regulatory approvals before construction begins, and the "
            "company has not published a confirmed start date for commercial service."
        )
        evidence = [
            "The company proposed 30% capacity increase at its LNG export facility.",
            "Project requires regulatory approvals; no commercial service date confirmed.",
        ]
        r = review_short_summary(s, evidence)
        self.assertEqual(r["status"], "mechanically_valid_still_requires_fact_review", r)
        self.assertFalse(r["factual_accuracy_verified"])


    def test_initials_in_abbreviations_do_not_inflate_sentence_count(self):
        s = (
            "The U.S. natural gas market saw a 3% change in storage injections "
            "after the latest weekly government report. The U.K. response "
            "could affect cargo flows later this winter, although no new "
            "shipment contracts have been confirmed by either side."
        )
        evidence = ["U.S. storage injections changed by 3%; U.K. response pending."]
        result = review_short_summary(s, evidence)
        self.assertEqual(result["sentence_count"], 2)
        self.assertEqual(result["status"], "mechanically_valid_still_requires_fact_review")

    def test_no_evidence_cannot_pass_even_if_style_is_good(self):
        s = (
            "A U.S. energy operator announced additional gas pipeline capacity in "
            "Louisiana this morning after receiving regulatory approval. The project "
            "may give producers another transportation route, but the operator "
            "has not confirmed a start date or binding customer agreements."
        )
        r = review_short_summary(s, [])
        self.assertIn("missing_reviewed_source_evidence", r["errors"])

    def test_quick_links_one_sentence_not_padded(self):
        s = "PJM approved a new interconnection queue reform proposal for utility-scale power projects."
        r = review_short_summary(s, ["PJM approved interconnection queue reform."], mode="quick")
        self.assertEqual(r["status"], "mechanically_valid_still_requires_fact_review")
        self.assertEqual(r["sentence_count"], 1)
        self.assertEqual(r["mode"], "quick")


if __name__ == "__main__":
    unittest.main()
