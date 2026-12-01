"""Proof-of-readiness must fail closed until true five-day, six-beat evidence."""
import tempfile
import unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path

from news_engine_readiness import evaluate,render
from source_catalog import DAILY_SOURCES,SECTOR_SOURCE_PLAN

NOW=datetime(2026,11,30,12,40,tzinfo=timezone.utc)
N=len(DAILY_SOURCES)


def everything_ok():
    runs=[]
    for days in range(5):
        day=NOW.date()-timedelta(days=days)
        for hour in (6,12):
            run=datetime.combine(day,datetime.min.time(),timezone.utc).replace(hour=hour)
            runs.append({"completed_utc":run.isoformat(),"feeds_checked":N,
                         "feeds_connected":N,"scan_state":"healthy"})
    scan={"completed_utc":(NOW-timedelta(minutes=5)).isoformat(),
          "feeds_connected":N,"feeds_checked":N,"scan_state":"healthy"}
    coverage={"generated_utc":scan["completed_utc"],"beat_health":{
        b:{"status":"publisher_diverse_research_only",
           "independent_editorial_publisher_count":2,
           "independent_editorial_domain_count":2,
           "distinct_editorial_events_24h":3,
           "likely_republished_editorial_links_24h":0,
           "publisher_dated_leads_24h":3}
        for b in SECTOR_SOURCE_PLAN
    }}
    selected=[]
    for i,beat in enumerate(SECTOR_SOURCE_PLAN):
        selected.append({
            "title":f"Energy commodity sector {i} reports a unique investment milestone",
            "url":f"https://sector{i}.example.com/story-{i}",
            "domain":f"sector{i}.example.com",
            "category":beat,
            "origin":"official_rss","publisher_time_verified":True,
            "source":"Independent Publisher",
        })
    agents={"status":"six_field_research_not_publishable",
            "publication_approved":False,"fact_checked":False,
            "edition_research_candidates":selected}
    google={"completed_utc":(NOW-timedelta(minutes=8)).isoformat(),
            "status":"source_research_only",
            "feeds_connected":6,"newsletter_eligible":0,
            "stored_index_urls":800}
    handoffs=[]
    for days in range(5):
        day=NOW.date()-timedelta(days=days)
        source=datetime.combine(day,datetime.min.time(),timezone.utc).replace(hour=12,minute=10)
        finished=source+timedelta(minutes=5)
        handoffs.append({
            "status":"valid_scan_and_research_handoff",
            "scan_completed_utc":source.isoformat(),
            "handoff_completed_utc":finished.isoformat(),
            "chicago_local_date":day.isoformat(),
            "source_publisher_feeds_connected":N,
            "source_publisher_feeds_checked":N,
            "selected_research_leads":6,
            "articles_snapshot_sha256":"a"*64,
            "desk_snapshot_sha256":"b"*64,
            "coverage_snapshot_sha256":"c"*64,
            "publication_approved":False,
            "newsletter_sent":False,
            "website_deployment_verified":False,
        })
    return {"runs":runs},scan,coverage,agents,google,{"schema_version":1,"receipts":handoffs}


class NewsEngineReadinessTests(unittest.TestCase):
    def test_fails_closed_on_missing_or_unverified_evidence(self):
        state=evaluate({}, {}, {}, {}, {},now=NOW)
        self.assertFalse(state["technical_gate_passed"])
        self.assertFalse(state["newsletter_launch_ready"])
        self.assertFalse(state["next_phase_unlocked"])
        self.assertGreater(state["remaining_blocker_count"],7)
        self.assertEqual(state["status"],"BLOCKED_NEWS_ENGINE_NOT_PROVEN")

    def test_full_synthetic_week_can_pass_technical_gate_but_not_publish(self):
        args=everything_ok()
        got=evaluate(*args,now=NOW,quality_tests_passed=True)
        self.assertTrue(got["technical_gate_passed"],got["technical_checks"])
        self.assertEqual(got["remaining_blocker_count"],0)
        self.assertFalse(got["next_phase_unlocked"])
        self.assertFalse(got["newsletter_launch_ready"])
        self.assertFalse(got["editorial_and_permissions_checks"]["commercial_source_reuse_review_completed"])

    def test_five_day_pilot_requires_actual_matching_research_handoffs(self):
        args=list(everything_ok())
        args[5]={"schema_version":1,"receipts":[]}
        result=evaluate(*args,now=NOW,quality_tests_passed=True)
        checks={x["id"]:x for x in result["technical_checks"]}
        self.assertTrue(checks["seven_day_operating_pilot"]["pass"])
        self.assertFalse(checks["five_day_source_to_research_handoff"]["pass"])
        self.assertFalse(result["technical_gate_passed"])
        self.assertEqual(checks["five_day_source_to_research_handoff"]["observed"]["distinct_chicago_mornings"],0)

    def test_fabricated_late_morning_handoff_does_not_count(self):
        args=list(everything_ok())
        record=args[5]["receipts"][0]
        scan=datetime.fromisoformat(record["scan_completed_utc"])
        record["handoff_completed_utc"]=(scan+timedelta(minutes=45)).isoformat()
        result=evaluate(*args,now=NOW,quality_tests_passed=True)
        check=next(c for c in result["technical_checks"]
                   if c["id"]=="five_day_source_to_research_handoff")
        self.assertFalse(check["pass"])
        self.assertEqual(check["observed"]["invalid_or_conflicting_receipts"],1)

    def test_duplicate_or_fake_signed_handoff_proof_does_not_count(self):
        args=list(everything_ok())
        args[5]["receipts"].append(dict(args[5]["receipts"][0]))
        result=evaluate(*args,now=NOW,quality_tests_passed=True)
        check=next(c for c in result["technical_checks"]
                   if c["id"]=="five_day_source_to_research_handoff")
        self.assertFalse(check["pass"])
        self.assertGreater(check["observed"]["invalid_or_conflicting_receipts"],0)
        args=list(everything_ok())
        args[5]["receipts"][0]["desk_snapshot_sha256"]="made-up"
        result=evaluate(*args,now=NOW,quality_tests_passed=True)
        self.assertFalse(next(c for c in result["technical_checks"]
                              if c["id"]=="five_day_source_to_research_handoff")["pass"])

    def test_one_day_of_14_perfect_feeds_cannot_claim_bulletproof(self):
        args=list(everything_ok())
        args[0]["runs"]=args[0]["runs"][:2]
        got=evaluate(*args,now=NOW,quality_tests_passed=True)
        checks={x["id"]:x for x in got["technical_checks"]}
        self.assertFalse(checks["seven_day_operating_pilot"]["pass"])
        self.assertTrue(checks["live_ingestion"]["pass"])

    def test_0400_and_0630_local_scans_cannot_fake_five_early_mornings(self):
        args=list(everything_ok())
        history=[]
        for days in range(5):
            day=NOW.date()-timedelta(days=days)
            for hour,minute in ((10,0),(12,30)):  # Nov CST: 04:00 and 06:30
                instant=datetime.combine(day,datetime.min.time(),timezone.utc).replace(
                    hour=hour,minute=minute)
                history.append({"completed_utc":instant.isoformat(),
                                "feeds_checked":N,"feeds_connected":N,
                                "scan_state":"healthy"})
        args[0]["runs"]=history
        got=evaluate(*args,now=NOW,quality_tests_passed=True)
        check=next(c for c in got["technical_checks"]
                   if c["id"]=="seven_day_operating_pilot")
        self.assertFalse(check["pass"])
        self.assertEqual(check["observed"]["good_runs"],10)
        self.assertEqual(check["observed"]["before_0630_CT_days"],0)

    def test_0629_local_completion_counts_but_0630_does_not(self):
        args=list(everything_ok())
        args[0]["runs"]=[]
        for days in range(5):
            day=NOW.date()-timedelta(days=days)
            for hour,minute in ((12,29),(13,0)):  # Nov CST: 06:29 and 07:00
                instant=datetime.combine(day,datetime.min.time(),timezone.utc).replace(
                    hour=hour,minute=minute)
                args[0]["runs"].append({"completed_utc":instant.isoformat(),
                                         "feeds_checked":N,"feeds_connected":N,
                                         "scan_state":"healthy"})
        got=evaluate(*args,now=NOW+timedelta(minutes=30),quality_tests_passed=True)
        check=next(c for c in got["technical_checks"]
                   if c["id"]=="seven_day_operating_pilot")
        self.assertEqual(check["observed"]["before_0630_CT_days"],5)
        self.assertTrue(check["pass"],check["observed"])

    def test_google_index_can_have_million_links_but_not_fill_lng_independent_reporters(self):
        args=list(everything_ok())
        args[2]["beat_health"]["LNG"]["independent_editorial_publisher_count"]=1
        args[2]["beat_health"]["LNG"]["status"]="single_publisher_dependency"
        args[4]["stored_index_urls"]=1000000
        result=evaluate(*args,now=NOW,quality_tests_passed=True)
        failures={x["id"] for x in result["technical_checks"] if not x["pass"]}
        self.assertIn("sector_lng",failures)
        self.assertFalse(result["next_phase_unlocked"])

    def test_two_publisher_reposts_do_not_count_as_two_independent_events(self):
        args=list(everything_ok())
        gas=args[2]["beat_health"]["Natural Gas"]
        gas["distinct_editorial_events_24h"]=1
        gas["likely_republished_editorial_links_24h"]=2
        gas["status"]="insufficient_distinct_editorial_events"
        result=evaluate(*args,now=NOW,quality_tests_passed=True)
        checks={x["id"]:x for x in result["technical_checks"]}
        self.assertFalse(checks["sector_natural_gas"]["pass"])
        self.assertEqual(checks["sector_natural_gas"]["observed"]["possible_reposts"],2)
        self.assertFalse(result["technical_gate_passed"])

    def test_two_newsroom_names_from_same_domain_are_not_independent(self):
        args=list(everything_ok())
        gas=args[2]["beat_health"]["Natural Gas"]
        gas["independent_editorial_domain_count"]=1
        result=evaluate(*args,now=NOW,quality_tests_passed=True)
        failures={c["id"] for c in result["technical_checks"] if not c["pass"]}
        self.assertIn("sector_natural_gas",failures)

    def test_old_or_missing_google_rss_is_visible_not_covered(self):
        args=list(everything_ok())
        args[4]["completed_utc"]=(NOW-timedelta(days=2)).isoformat()
        result=evaluate(*args,now=NOW,quality_tests_passed=True)
        failures={x["id"] for x in result["technical_checks"] if not x["pass"]}
        self.assertIn("independent_index_blindspot_watch",failures)

    def test_duplicate_or_dominant_publisher_blocks_research_pass(self):
        args=list(everything_ok())
        args[3]["edition_research_candidates"][1]["url"]=args[3]["edition_research_candidates"][0]["url"]
        args[3]["edition_research_candidates"][1]["domain"]=args[3]["edition_research_candidates"][0]["domain"]
        result=evaluate(*args,now=NOW,quality_tests_passed=True)
        checks={x["id"]:x for x in result["technical_checks"]}
        self.assertFalse(checks["multi_source_research_shortlist"]["pass"])

    def test_report_writes_actionable_blockers_without_any_newsletter(self):
        result=evaluate({}, {}, {}, {}, {},now=NOW)
        with tempfile.TemporaryDirectory() as td:
            render(result,Path(td))
            text=(Path(td)/"readiness.md").read_text()
            self.assertIn("BLOCKED",text)
            self.assertIn("publisher",text.lower())
            self.assertTrue((Path(td)/"readiness.json").exists())

if __name__=="__main__":
    unittest.main()
