"""Official-event research cannot leak later announcements across 06:30 CT."""
import unittest
from datetime import datetime, timedelta, timezone
from official_event_handoff import handoff
from source_catalog import CRITICAL_OFFICIAL_EVENT_SOURCES

CUTOFF=datetime(2026,11,19,12,30,tzinfo=timezone.utc)
NOW=CUTOFF+timedelta(minutes=15)
GOOD=next(name for name,_ in CRITICAL_OFFICIAL_EVENT_SOURCES
          if name=="US NRC Nuclear News")


def event(i,*,source=GOOD,pub=None,first=None,precision="timestamp"):
    return {
        "title":"NRC Licenses Commercial Uranium Enrichment Plant",
        "url":f"https://nrc.gov/authorities/{i}",
        "source":source,
        "relevant_sectors":["Power & Electricity","Infrastructure & Investment"],
        "official_publication_date_or_time_utc":(pub or CUTOFF-timedelta(hours=1)).isoformat(),
        "date_precision":precision,
        "first_collector_observed_utc":(
            first.isoformat() if first is not None else (CUTOFF-timedelta(minutes=5)).isoformat()
        ),
        "publisher_fact_verified":False,
        "publication_approved":False,
    }


def packet(rows,scan=None):
    return {
        "status":"research_only_unapproved",
        "as_of_utc":(scan or CUTOFF-timedelta(minutes=2)).isoformat(),
        "sources_connected":6,"sources_configured":6,
        "review_candidates_48h":rows,
    }


class AuthorityHandoffTests(unittest.TestCase):
    def test_selects_only_pre_cutoff_known_observations(self):
        ok=event(1)
        late=event(2,first=CUTOFF+timedelta(minutes=1))
        future=event(3,pub=CUTOFF+timedelta(minutes=2))
        unknown=event(4)
        unknown["first_collector_observed_utc"]=None
        another=event(5,source="unrecognized source")
        report=handoff(packet([ok,late,future,unknown,another]),now=NOW,
                       edition_date="2026-11-19")
        self.assertEqual(report["status"],"source_review_available_not_editorial")
        self.assertEqual(len(report["items"]),1)
        self.assertEqual(report["items"][0]["url"],ok["url"])
        self.assertFalse(report["publication_approved"])
        self.assertFalse(report["fact_checked"])
        self.assertFalse(report["independent_journalism"])
        self.assertEqual(report["newsletter_eligible"],0)
        self.assertEqual(report["news_cutoff_utc"],CUTOFF.isoformat())
        self.assertGreaterEqual(sum(report["excluded_reason_counts"].values()),4)

    def test_official_date_only_remains_date_only(self):
        a=event(1,pub=datetime(2026,11,19,tzinfo=timezone.utc),precision="day")
        got=handoff(packet([a]),now=NOW,edition_date="2026-11-19")
        self.assertEqual(got["items"][0]["date_precision"],"day")
        self.assertEqual(got["items"][0]["published_utc"],"2026-11-19T00:00:00+00:00")

    def test_post_cutoff_scan_not_allowed_even_if_event_looked_older(self):
        a=event(1)
        p=packet([a],scan=CUTOFF+timedelta(minutes=1))
        got=handoff(p,now=NOW,edition_date="2026-11-19")
        self.assertEqual(got["status"],"official_scan_completed_after_cutoff")
        self.assertEqual(got["items"],[])
        self.assertEqual(got["newsletter_eligible"],0)

    def test_missing_or_stale_report_makes_coverage_unknown_not_zero_events(self):
        lost=handoff(None,now=NOW,edition_date="2026-11-19")
        self.assertEqual(lost["status"],"missing_original_authority_source_report")
        self.assertEqual(lost["items"],[])
        old=handoff(packet([event(1)],scan=CUTOFF-timedelta(hours=19)),
                    now=NOW,edition_date="2026-11-19")
        self.assertEqual(old["status"],"stale_original_authority_source_watch")

    def test_preflight_freezes_only_as_of_that_moment(self):
        pre=CUTOFF-timedelta(minutes=45)
        a=event(1,pub=pre-timedelta(minutes=10),first=pre-timedelta(minutes=2))
        b=event(2,pub=pre+timedelta(minutes=2),first=pre+timedelta(minutes=3))
        got=handoff(packet([a,b],scan=pre-timedelta(minutes=1)),
                    now=pre,edition_date="2026-11-19",preflight=True)
        self.assertEqual(got["news_cutoff_utc"],pre.isoformat())
        self.assertEqual([x["url"] for x in got["items"]],[a["url"]])

    def test_final_cannot_run_before_0630_chicago(self):
        with self.assertRaisesRegex(ValueError,"before 06:30"):
            handoff(packet([]),now=CUTOFF-timedelta(minutes=1),
                    edition_date="2026-11-19")

    def test_workflows_attach_authority_review_separately_from_publisher_queue(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]/".github"/"workflows"
        ed=(root/"morning-editorial.yml").read_text()
        early=(root/"morning-news-readiness.yml").read_text()
        for flow in (ed,early):
            self.assertIn("official_event_handoff.py --events",flow)
            self.assertIn("OFFICIAL_AUTHORITY_REVIEW.json",flow)
        self.assertIn("MORNING_SOURCE_EVIDENCE.json",ed)
        self.assertIn("morning_evidence.py",early)
        self.assertNotIn("newsletter_delivery.py",ed)
        self.assertNotIn("newsletter_delivery.py",early)

if __name__=="__main__":
    unittest.main()
