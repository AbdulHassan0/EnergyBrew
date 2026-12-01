"""Source-grounded market briefs never become synthetic reporting or newsletter approval."""
import copy
import json
import unittest
from pathlib import Path
from briefing import STATUS, attach_briefs, load_registry, match_brief
from site_builder import build_data

ROOT=Path(__file__).resolve().parent.parent
REGISTRY=json.loads((ROOT/"editorial"/"briefs.json").read_text(encoding="utf-8"))

class BriefingTests(unittest.TestCase):
    def test_source_read_drafts_are_valid_but_not_approved(self):
        briefs=load_registry(REGISTRY)
        self.assertEqual(len(briefs),len(REGISTRY['briefs']))
        self.assertGreater(len(briefs),0)
        self.assertTrue(all(v["brief_status"]==STATUS for v in briefs.values()))
        self.assertTrue(all(v["evidence_url"]==url for url,v in briefs.items()))
        self.assertNotIn("newsletter_approved",json.dumps(REGISTRY).lower())

    def test_concise_market_copy_bounds(self):
        for field, limit in (("summary",40),("market_takeaway",30)):
            raw=copy.deepcopy(REGISTRY)
            raw["briefs"][0][field]="gas "*(limit+1)
            with self.assertRaisesRegex(ValueError,"bounds"):
                load_registry(raw)

    def test_live_metadata_cannot_supply_its_own_brief(self):
        js=(ROOT/"frontend"/"app.js").read_text(encoding="utf-8")
        self.assertIn("delete clean[key]",js)
        self.assertIn("return clean;",js)
        self.assertNotIn('make("p", "story-watch")',js)

    def test_matching_title_url_and_publisher_time_required(self):
        first=REGISTRY["briefs"][0]
        story={"url":first["url"],"title":first["title"],
               "observed_time_utc":first["source_observed_time_utc"]}
        summary=match_brief(story,load_registry(REGISTRY))
        self.assertEqual(summary["summary"],first["summary"])
        self.assertEqual(summary["brief_status"],STATUS)
        for changed in ({"title":"Invented data-center gas number"},
                        {"observed_time_utc":"2026-12-01T00:00:00+00:00"},
                        {"url":"https://example.org/not-the-article"}):
            self.assertIsNone(match_brief(dict(story,**changed),load_registry(REGISTRY)))

    def test_old_or_missing_registry_does_not_create_summary(self):
        story={"title":"Data center gas boom","url":"https://example.org/research",
               "observed_time_utc":"2026-11-30T12:00:00+00:00",
               "origin":"official_rss","category":"Natural Gas"}
        desk={"generated_utc":"2026-12-01T06:00:00+00:00","stories":[story]}
        out=build_data(desk,briefs=REGISTRY)
        self.assertEqual(out["source_grounded_brief_count"],0)
        self.assertNotIn("summary",out["stories"][0])
        self.assertNotIn("market_takeaway",out["stories"][0])
        self.assertEqual(out["status"],"research_only_not_approved")

    def test_exact_match_is_exported_with_market_context(self):
        brief=REGISTRY["briefs"][0]
        story={"title":brief["title"],"url":brief["url"],
               "observed_time_utc":brief["source_observed_time_utc"],
               "category":"Natural Gas","origin":"official_rss"}
        out=build_data({"generated_utc":"2026-12-01T06:00:00+00:00","stories":[story]},
                       briefs=REGISTRY)
        b=out["stories"][0]
        self.assertEqual(b["summary"],brief["summary"])
        self.assertEqual(b["market_takeaway"],brief["market_takeaway"])
        self.assertEqual(b["watch"],brief["watch"])
        self.assertEqual(b["evidence_url"],story["url"])
        self.assertEqual(b["brief_status"],STATUS)
        self.assertEqual(b["editorial_status"],"research_only_not_approved")
        self.assertEqual(out["source_grounded_brief_count"],1)

    def test_duplicate_or_unsafe_evidence_rejected(self):
        raw=copy.deepcopy(REGISTRY)
        raw["briefs"].append(copy.deepcopy(raw["briefs"][0]))
        with self.assertRaisesRegex(ValueError,"unique"):
            load_registry(raw)
        raw=copy.deepcopy(REGISTRY)
        raw["briefs"][0]["evidence_url"]="https://other.example.com/unrelated"
        with self.assertRaisesRegex(ValueError,"unique original source"):
            load_registry(raw)
        raw=copy.deepcopy(REGISTRY)
        raw["briefs"][0]["summary"]="<script>alert(1)</script>"
        with self.assertRaisesRegex(ValueError,"bounds"):
            load_registry(raw)
        raw=copy.deepcopy(REGISTRY)
        raw["briefs"][0]["source_observed_time_utc"]="2026-11-30"
        with self.assertRaisesRegex(ValueError,"timezone-aware"):
            load_registry(raw)

    def test_structured_market_signals_and_related_event_group_are_explicit(self):
        briefs=load_registry(REGISTRY)
        for item in briefs.values():
            self.assertGreaterEqual(len(item["key_signal"]),20)
            self.assertTrue(item["market_lens"])
            self.assertTrue(item["time_horizon"])
            self.assertTrue(item["signal_kind"])
            self.assertTrue(item["event_group"])
        iraq=[b for b in REGISTRY["briefs"] if "Iraq" in b["title"]]
        self.assertEqual(len(iraq),2)
        self.assertEqual(iraq[0]["event_group"],iraq[1]["event_group"])
        self.assertIn("forecast", REGISTRY["briefs"][1]["key_signal"].lower())

    def test_invalid_status_and_unvalidated_numbers_fail_closed(self):
        raw=copy.deepcopy(REGISTRY)
        raw["briefs"][0]["signal_kind"]="Confirmed price increase"
        with self.assertRaisesRegex(ValueError,"classify"):
            load_registry(raw)
        raw=copy.deepcopy(REGISTRY)
        raw["briefs"][0]["key_signal"]="Guaranteed"
        with self.assertRaisesRegex(ValueError,"key signal"):
            load_registry(raw)
        raw=copy.deepcopy(REGISTRY)
        raw["briefs"][0]["event_group"]="../../../fake"
        with self.assertRaisesRegex(ValueError,"grouping"):
            load_registry(raw)

    def test_read_mode_displays_market_context_and_deduplicates_events(self):
        js=(ROOT/"frontend"/"app.js").read_text(encoding="utf-8")
        self.assertIn('make("p", "story-context")',js)
        self.assertIn('make("p", "story-key-signal")',js)
        self.assertIn('"Related perspective: "',js)
        self.assertIn('const usedEvents = new Set()',js)
        self.assertIn('Earlier context · ',js)
        self.assertIn('Date.parse(model.snapshot_utc)',js)
        self.assertIn('usedEvents.has(eventKey)',js)
        self.assertIn('item.event_group === story.event_group',js)

    def test_no_automated_title_only_summary_generation(self):
        source=(ROOT/"briefing.py").read_text(encoding="utf-8")
        js=(ROOT/"frontend"/"app.js").read_text(encoding="utf-8")
        self.assertIn("sourceReadBriefs",js)
        self.assertIn("Market brief pending source review",js)
        self.assertIn("Source-read draft",js)
        self.assertIn("briefingBody(story)",js)
        self.assertIn("original source URL",source)
        self.assertNotIn("summary = story['title']",source)

if __name__=="__main__":
    unittest.main()
