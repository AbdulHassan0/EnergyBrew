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
        self.assertNotIn("summary",b)
        self.assertNotIn("market_takeaway",b)
        self.assertNotIn("brief_status",b)
        self.assertEqual(b["editorial_status"],"research_only_not_approved")
        self.assertEqual(out["source_grounded_brief_count"],0)
        self.assertEqual(out["reviewed_stories"],[])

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
        self.assertIn('return reviewedEdition.slice();',js)
        self.assertIn('data.reviewed_stories',js)
        self.assertIn('JSON.stringify(rows.map(s => s.url))',js)
        self.assertNotIn('const usedEvents = new Set()',js)

    def test_no_automated_title_only_summary_generation(self):
        source=(ROOT/"briefing.py").read_text(encoding="utf-8")
        js=(ROOT/"frontend"/"app.js").read_text(encoding="utf-8")
        self.assertIn("reviewedEdition",js)
        import re
        labels = re.search(r'const COVERAGE_LABELS = \{(.*?)\n  \};', js, re.S)
        self.assertIsNotNone(labels)
        self.assertEqual(dict(re.findall(r'^\s*(\w+): "([^"]+)"', labels.group(1), re.M)), {
            "populated": "Reviewed research preview",
            "quiet_day": "quiet_day — No eligible development in this reviewed edition.",
            "omission": "omission — No reviewed brief available for this edition.",
            "fetch_failure": "fetch_failure — Source evidence could not be retrieved.",
            "awaiting_review": "Research preview, awaiting review.",
        })
        for obsolete in ("No source-read market briefing yet",
                         "Market brief pending source review",
                         "Open the original report for details.",
                         "story-brief-pending", 'block.classList.add("is-pending")'):
            self.assertNotIn(obsolete, js)
        brief = js.split("function briefingBody(", 1)[1].split("function relatedAngle(", 1)[0]
        self.assertIn('if (story.brief_status === BRIEF_STATUS &&', brief)
        self.assertIn('safeURL(story.reviewed_source_url)', brief)
        self.assertIn('typeof story.summary === "string"', brief)
        self.assertIn('typeof story.market_takeaway === "string"', brief)
        self.assertRegex(brief, r'return block;\s*\}\s*return null;')
        self.assertIn('if (brief) article.append(brief)', js)
        self.assertIn('if (brief) body.append(brief)', js)
        for name, end in (("featuredArticle", "storyArticle"), ("storyArticle", "morningCut")):
            renderer = js.split("function " + name + "(", 1)[1].split("function " + end + "(", 1)[0]
            self.assertIn('h.append(link(story, story.title, "article-link"))', renderer)
            self.assertIn('storyActions(story)', renderer)
        link = js.split("function link(", 1)[1].split("function button(", 1)[0]
        self.assertIn('a.href = safeURL(story.url) || "#"', link)
        self.assertIn('a.target = "_blank"', link)
        self.assertIn('a.rel = "noopener noreferrer"', link)
        actions = js.split("function storyActions(", 1)[1].split("function meta(", 1)[0]
        self.assertIn('story.reviewed_source_url && story.reviewed_source_url !== story.url', actions)
        self.assertIn('link(alternate ? {...story, url:story.reviewed_source_url} : story, alternate ? "Primary source" : "Original source", "source-link")', actions)
        self.assertIn('controls.append(source,', actions)
        clean = js.split("function applyBuiltBrief(", 1)[1].split("const $", 1)[0]
        for field in ("summary", "market_takeaway", "reviewed_source_url", "brief_status"):
            self.assertIn('"' + field + '"', clean)
        self.assertIn("delete clean[key]", clean)
        desk = {"generated_utc": "2026-12-01T06:00:00+00:00", "stories": [{
            "title": "Unreviewed fixture headline", "url": "https://example.org/original",
            "category": "Natural Gas", "origin": "official_rss",
            "summary": "Untrusted copy", "market_takeaway": "Untrusted takeaway",
            "reviewed_source_url": "https://example.org/untrusted",
        }]}
        result = build_data(desk)
        self.assertEqual(result["reviewed_stories"], [])
        self.assertEqual(result["stories"][0]["url"], desk["stories"][0]["url"])
        for field in ("summary", "market_takeaway", "reviewed_source_url", "brief_status"):
            self.assertNotIn(field, result["stories"][0])
        self.assertIn("source_reviewed_draft_not_approved",js)
        self.assertIn("briefingBody(story)",js)
        self.assertIn("original source URL",source)
        self.assertNotIn("summary = story['title']",source)

if __name__=="__main__":
    unittest.main()
