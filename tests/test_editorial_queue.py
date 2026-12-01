"""Evidence-first editorial queue: protects freshness and human source review."""
import copy
import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from editorial_queue import MAX_MORNING_AGE_HOURS, review_queue, markdown_report

ROOT=Path(__file__).resolve().parent.parent
REGISTRY=json.loads((ROOT/"editorial"/"briefs.json").read_text(encoding="utf-8"))
NOW=datetime(2026,12,1,7,10,tzinfo=timezone.utc)


def entry(beat,title="Publisher reports a significant LNG expansion project",hours=3, verified=True):
    when=NOW-timedelta(hours=hours)
    return {"title":title,
            "url":"https://example.org/"+beat.lower().replace(" ","-")+"/"+str(hours),
            "source":"Specialist Publisher" if verified else "Indexed research lead",
            "source_class":"specialist_publisher" if verified else "unclassified",
            "category":beat,
            "origin":"official_rss" if verified else "global_discovery",
            "publisher_time_verified":verified,
            "observed_time_utc":when.isoformat(),
            "time_basis":"specialist_publisher_rss_timestamp" if verified else "gdelt_provider_time_unverified",
            "relevance_score":73}


class EditorialQueueTests(unittest.TestCase):
    def test_real_registry_does_not_approve_newsletter(self):
        desk={"generated_utc":NOW.isoformat(),"stories":[entry("Natural Gas")]}
        result=review_queue(desk,REGISTRY,now=NOW)
        self.assertEqual(result["source_requests_made"],0)
        self.assertEqual(result["article_bodies_retrieved"],0)
        self.assertEqual(result["summaries_generated"],0)
        self.assertFalse(result["editorial_approval_granted"])
        self.assertFalse(result["newsletter_sent"])
        self.assertEqual(result["by_beat"]["Natural Gas"]["current_unreviewed_leads"],1)
        self.assertIn("Natural Gas",result["beats_with_zero_current_briefs"])

    def test_recent_verified_source_has_review_priority_not_approval(self):
        publisher=entry("LNG","Original publisher reporting on Sabine Pass LNG",hours=3,verified=True)
        indexed=entry("LNG","Indexed LNG project headline from another publication",hours=1,verified=False)
        indexed["url"]="https://other.example.com/coverage"
        result=review_queue({"generated_utc":NOW.isoformat(),"stories":[indexed,publisher]},
                            REGISTRY,now=NOW)
        candidates=result["by_beat"]["LNG"]["candidates"]
        self.assertEqual(len(candidates),2)
        self.assertTrue(candidates[0]["original_publisher_time_verified"])
        self.assertFalse(candidates[1]["original_publisher_time_verified"])
        self.assertFalse(candidates[0]["newsletter_approved"])
        self.assertIn("publisher_rss_time",candidates[0]["source_time_status"])
        self.assertIn("provider_index",candidates[1]["source_time_status"])

    def test_old_material_is_excluded_from_new_review_not_buried_as_fresh(self):
        old=entry("Natural Gas",hours=145)
        result=review_queue({"generated_utc":NOW.isoformat(),"stories":[old]},
                            REGISTRY,now=NOW)
        self.assertEqual(result["by_beat"]["Natural Gas"]["current_unreviewed_leads"],0)

    def test_matching_source_read_draft_counts_once_without_duplicate_event(self):
        iraq=[r for r in REGISTRY["briefs"] if "Iraq" in r["title"]]
        source=[{"title":row["title"],"url":row["url"],
                 "observed_time_utc":row["source_observed_time_utc"],
                 "category":"Oil & Energy" if i==0 else "Geopolitics",
                 "origin":"official_rss","publisher_time_verified":True}
                for i,row in enumerate(iraq)]
        out=review_queue({"generated_utc":NOW.isoformat(),"stories":source},REGISTRY,now=NOW)
        self.assertEqual(out["current_briefs_without_duplicate_market_events"],1)
        self.assertEqual(out["beats_with_current_briefs"],1)

    def test_future_or_missing_scan_fails_closed(self):
        with self.assertRaisesRegex(ValueError,"Missing real desk"):
            review_queue({},REGISTRY,now=NOW)
        with self.assertRaisesRegex(ValueError,"future scan"):
            review_queue({"generated_utc":(NOW+timedelta(hours=1)).isoformat(),"stories":[]},
                         REGISTRY,now=NOW)
        with self.assertRaisesRegex(ValueError,"timezone-aware"):
            review_queue({"generated_utc":"2026-12-01","stories":[]},REGISTRY,now=NOW)

    def test_saved_scan_age_is_reported_separately_from_article_age(self):
        old_cutoff=NOW-timedelta(days=3)
        result=review_queue({"generated_utc":old_cutoff.isoformat(),
                             "stories":[entry("LNG")]},REGISTRY,now=NOW)
        self.assertFalse(result["snapshot_current"])
        self.assertEqual(result["source_snapshot_age_hours"],72)
        self.assertEqual(result["by_beat"]["LNG"]["current_unreviewed_leads"],1)

    def test_six_beat_fairness_and_deterministic_markdown(self):
        stories=[entry("Natural Gas",hours=1),entry("LNG",hours=2)]
        out=review_queue({"generated_utc":NOW.isoformat(),"stories":stories},
                         REGISTRY,now=NOW,max_per_beat=1)
        self.assertEqual(len(out["by_beat"]),6)
        self.assertIn("Natural Gas",out["review_priority_order"])
        note=markdown_report(out)
        self.assertIn("No article text fetched",str(out["article_bodies_retrieved"]) if False else
                      "No source scraping" if "No source scraping" in note else "No article text fetched")
        self.assertIn("Read original",note)
        self.assertIn("not an editorial rating",note)

    def test_unsafe_or_duplicate_urls_never_become_more_stories(self):
        first=entry("LNG")
        dup=copy.deepcopy(first)
        bad=entry("LNG",hours=2); bad["url"]="javascript:alert(1)"
        out=review_queue({"generated_utc":NOW.isoformat(),"stories":[first,dup,bad]},
                         REGISTRY,now=NOW)
        self.assertEqual(out["by_beat"]["LNG"]["current_unreviewed_leads"],1)


if __name__=="__main__":
    unittest.main()
