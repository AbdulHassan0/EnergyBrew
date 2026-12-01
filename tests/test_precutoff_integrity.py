"""Pre-cutoff publisher-to-research handoff must fail closed on time and provenance."""
import unittest
from datetime import datetime, timedelta, timezone

from precutoff_integrity import validate_scan, validate_research
from source_catalog import DAILY_SOURCES


CUT = datetime.fromisoformat("2026-12-01T12:12:00+00:00")  # 06:12 Central


def evidence(completed=CUT, connected=14):
    iso = completed.isoformat()
    sources = [{"source": name, "connected": i < connected}
               for i, (name, _) in enumerate(DAILY_SOURCES)]
    scan = {"completed_utc": iso, "scan_state": "healthy" if connected == 14 else "degraded",
            "feeds_checked": 14, "feeds_connected": connected, "sources": sources}
    state = {"runs": [{"completed_utc": iso}], "articles": []}
    desk = {"generated_utc": iso, "status": "research_only_not_approved",
            "stories": [{
                "title": "Henry Hub natural gas pipeline capacity expansion approved",
                "url": "https://publisher.example.com/news/energy",
                "origin": "official_rss", "source": "OilPrice.com News",
                "category": "Natural Gas", "observed_time_utc": (completed-timedelta(hours=1)).isoformat(),
                "first_collector_observed_utc": iso, "needs_editor_review": [],
                "editorial_status": "research_only_not_approved",
            }]}
    coverage = {"generated_utc": iso, "status": "insufficient_for_six_field_daily_brief"}
    return state, scan, desk, coverage


class PrecutoffIntegrityTests(unittest.TestCase):
    def test_healthy_scan_and_honest_research_only_handoff(self):
        state, scan, desk, coverage = evidence()
        self.assertEqual(validate_scan(state, scan, now=CUT + timedelta(minutes=3)), CUT)
        result = validate_research(state, scan, desk, coverage, now=CUT + timedelta(minutes=3))
        self.assertEqual(result["selected_leads"], 1)
        self.assertFalse(result["newsletter_sent"])
        self.assertFalse(result["publication_approved"])

    def test_twelve_of_fourteen_can_collect_but_never_count_as_full_quorum(self):
        state, scan, _, _ = evidence(connected=12)
        self.assertEqual(validate_scan(state, scan, now=CUT + timedelta(minutes=1)), CUT)
        scan["feeds_connected"] = 14  # fabricated count
        with self.assertRaisesRegex(ValueError, "quorum"):
            validate_scan(state, scan, now=CUT + timedelta(minutes=1))

    def test_actual_completion_after_0630_local_rejected(self):
        completed = datetime.fromisoformat("2026-12-01T12:30:00+00:00")
        state, scan, _, _ = evidence(completed)
        with self.assertRaisesRegex(ValueError, "outside"):
            validate_scan(state, scan, now=completed + timedelta(minutes=1))

    def test_summer_daylight_saving_cutoff_and_winter_cutoff(self):
        summer = datetime.fromisoformat("2026-07-01T11:29:00+00:00")
        state, scan, _, _ = evidence(summer)
        self.assertEqual(validate_scan(state, scan, now=summer+timedelta(minutes=1)), summer)
        summer_late = datetime.fromisoformat("2026-07-01T11:30:00+00:00")
        state, scan, _, _ = evidence(summer_late)
        with self.assertRaisesRegex(ValueError, "outside"):
            validate_scan(state, scan, now=summer_late+timedelta(minutes=1))

    def test_stale_run_and_fabricated_timestamp_rejected(self):
        state, scan, _, _ = evidence()
        with self.assertRaisesRegex(ValueError, "stale"):
            validate_scan(state, scan, now=CUT + timedelta(minutes=30))
        state["runs"][-1]["completed_utc"] = (CUT-timedelta(minutes=5)).isoformat()
        with self.assertRaisesRegex(ValueError, "matching"):
            validate_scan(state, scan, now=CUT+timedelta(minutes=1))

    def test_omitted_source_and_duplicate_labels_cannot_pass(self):
        state, scan, _, _ = evidence()
        scan["sources"][0]["source"] = scan["sources"][1]["source"]
        with self.assertRaisesRegex(ValueError, "Missing/duplicate"):
            validate_scan(state, scan, now=CUT+timedelta(minutes=1))

    def test_reference_notice_cannot_leak_into_main_daily_news(self):
        state, scan, desk, coverage = evidence()
        desk["stories"][0]["source"] = "EIA What's New"
        with self.assertRaisesRegex(ValueError, "Weekly or parked"):
            validate_research(state, scan, desk, coverage, now=CUT+timedelta(minutes=1))

    def test_day_only_regulatory_notice_remains_unapproved_separate(self):
        state, scan, desk, coverage = evidence()
        desk["stories"][0].update({"source": "Federal Register notices",
                                  "origin": "regulatory_notice",
                                  "publisher_time_verified": False,
                                  "time_basis": "official_publication_date_only"})
        result = validate_research(state, scan, desk, coverage, now=CUT+timedelta(minutes=1))
        self.assertEqual(result["selected_leads"], 1)
        self.assertFalse(result["publication_approved"])

    def test_no_copied_future_stories_or_fake_freshness(self):
        state, scan, desk, coverage = evidence()
        desk["stories"][0]["first_collector_observed_utc"] = (CUT+timedelta(minutes=2)).isoformat()
        with self.assertRaisesRegex(ValueError, "future-observed"):
            validate_research(state, scan, desk, coverage, now=CUT+timedelta(minutes=3))
        desk["stories"][0]["first_collector_observed_utc"] = CUT.isoformat()
        desk["generated_utc"] = (CUT+timedelta(minutes=3)).isoformat()
        with self.assertRaisesRegex(ValueError, "fabricated"):
            validate_research(state, scan, desk, coverage, now=CUT+timedelta(minutes=3))

    def test_held_and_duplicate_articles_never_published(self):
        state, scan, desk, coverage = evidence()
        desk["stories"][0]["needs_editor_review"] = ["low_commercial_impact"]
        with self.assertRaisesRegex(ValueError, "Held source"):
            validate_research(state, scan, desk, coverage, now=CUT+timedelta(minutes=1))
        desk["stories"][0]["needs_editor_review"] = []
        desk["stories"].append(dict(desk["stories"][0]))
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            validate_research(state, scan, desk, coverage, now=CUT+timedelta(minutes=1))


if __name__ == "__main__":
    unittest.main()
