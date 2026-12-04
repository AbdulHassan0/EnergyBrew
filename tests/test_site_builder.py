"""Regression checks for the EnergyBrew static research export."""
import json
import tempfile
import unittest
from pathlib import Path
from site_builder import build_data, create_site, export_story, read_json, safe_url

SAMPLE = {"generated_utc":"2026-11-18T19:13:00+00:00",
          "unique_relevant_urls_7d":2,
          "selected_topic_coverage_counts":{"Natural Gas":1},
          "stories":[
              {"title":"  Test gas headline  ","url":"https://www.eia.gov/article","source":"EIA",
               "domain":"eia.gov","category":"Natural Gas","coverage_themes":["Natural Gas"],
               "origin":"official_rss","observed_time_utc":"2026-11-18T14:00:00+00:00",
               "publisher_time_verified":True},
              {"title":"Duplicate story","url":"https://www.eia.gov/article",
               "category":"Natural Gas","origin":"official_rss"},
              {"title":"Unsafe","url":"javascript:alert(1)","origin":"global_discovery"}
          ]}

class SiteBuilderTests(unittest.TestCase):
    def test_safe_urls_only(self):
        self.assertIsNone(safe_url("javascript:alert(1)"))
        self.assertIsNone(safe_url("https://u:p@example.com/article"))
        self.assertEqual(safe_url("https://eia.gov/"),"https://eia.gov/")

    def test_source_not_pretended_approved(self):
        article = export_story(SAMPLE["stories"][0])
        self.assertEqual(article["editorial_status"],"research_only_not_approved")
        self.assertTrue(article["publisher_time_verified"])
        discovery = dict(SAMPLE["stories"][0], origin="global_discovery")
        self.assertFalse(export_story(discovery)["publisher_time_verified"])

    def test_dedup_and_no_synthetic_stories(self):
        result = build_data(SAMPLE)
        self.assertEqual(len(result["stories"]),1)
        self.assertEqual(result["stories"][0]["title"],"Test gas headline")

    def test_six_beats_preserve_correct_classification(self):
        self.assertEqual(export_story(dict(SAMPLE["stories"][0], category="LNG"))["category"], "LNG")
        self.assertEqual(export_story(dict(SAMPLE["stories"][0], category="Geopolitics"))["category"], "Geopolitics")
        self.assertEqual(export_story(dict(SAMPLE["stories"][0], category="Natural Gas"))["category"], "Natural Gas")
        self.assertIsNone(export_story(dict(SAMPLE["stories"][0], category="Unknown")))
        self.assertEqual(len(build_data({"stories": [
            dict(SAMPLE["stories"][0], category=c, url="https://example.com/" + str(i))
            for i, c in enumerate(("Natural Gas", "LNG", "Power & Electricity", "Oil & Energy", "Infrastructure & Investment", "Geopolitics"))
        ]})["stories"]), 6)

    def test_scarce_sector_does_not_get_fabricated_headlines(self):
        # Pages must stay usable if some beats have no qualifying publisher
        # report; its six on-page sections can show transparent empty states.
        one = {"generated_utc": "2026-12-01T12:12:00+00:00",
               "stories": [SAMPLE["stories"][0]]}
        result = build_data(one)
        self.assertEqual(len(result["stories"]), 1)
        self.assertEqual({x["category"] for x in result["stories"]}, {"Natural Gas"})
        self.assertEqual(result["selected_topic_coverage_counts"]["LNG"], 0)
        self.assertEqual(result["selected_topic_coverage_counts"]["Infrastructure & Investment"], 0)

    def test_missing_data_fails_closed(self):
        with self.assertRaises(ValueError):
            build_data({})
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ValueError):
                read_json(Path(root)/"missing.json",required=True)

    def test_export_writes_site(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            assets = folder/"assets"
            assets.mkdir()
            (assets/"index.html").write_text(
                '<html><head><link rel="stylesheet" href="./styles.css">'
                '<script src="./app.js" defer></script></head><body>research</body></html>',
                encoding="utf-8")
            (assets/"styles.css").write_text("body{}", encoding="utf-8")
            (assets/"app.js").write_text("console.log('test')", encoding="utf-8")
            data=create_site(SAMPLE,{}, {},assets,folder/"dist")
            self.assertEqual(len(data["stories"]),1)
            output=json.loads((folder/"dist/data/feed.json").read_text(encoding="utf-8"))
            self.assertEqual(output["stories"][0]["title"],"Test gas headline")
            self.assertTrue((folder/"dist/index.html").exists())
            site_html=(folder/"dist/index.html").read_text(encoding="utf-8")
            import re
            self.assertRegex(site_html, r'app\.js\?v=[0-9a-f]{14}')
            self.assertRegex(site_html, r'styles\.css\?v=[0-9a-f]{14}')
            self.assertIn('name="energybrew-build"',site_html)
            self.assertIn("Disallow: /",(folder/"dist/robots.txt").read_text())

class FrontendContractTests(unittest.TestCase):
    """Keep the newsletter promise, live controls and editorial caveats visible."""

    def test_newsletter_brand_and_reading_views(self):
        root = Path(__file__).resolve().parent.parent / "frontend"
        html = (root / "index.html").read_text(encoding="utf-8")
        js = (root / "app.js").read_text(encoding="utf-8")
        css = (root / "styles.css").read_text(encoding="utf-8")
        for phrase in ("EnergyBrew", "Your daily shot",
                       "data-view=\"morning\"", "data-view=\"desk\"",
                       "research preview", "id=\"progress-track\"",
                       "id=\"search\"", "id=\"saved-filter\""):
            self.assertIn(phrase, html)
        self.assertIn("morning brew", html.lower())
        self.assertIn("editorial review", html)
        self.assertIn("morningCut", js)
        self.assertIn("timeText", js)
        self.assertIn("readKey", js)
        for beat in ("Natural Gas", "LNG", "Power & Electricity", "Oil & Energy", "Infrastructure & Investment", "Geopolitics"):
            self.assertIn('data-category="' + beat + '"', html)
        self.assertIn("LIVE_DESK_URL", js)
        self.assertIn("storyFingerprint", js)
        self.assertIn("revisedSameScan", js)
        self.assertIn("liveTime === bundleTime", js)
        self.assertIn("return reviewedEdition.slice();", js)
        self.assertIn("morning-sector-heading", js)
        self.assertIn('id="desk"', html)
        self.assertIn("@media(max-width:600px)", css)
        self.assertIn("prefers-reduced-motion:reduce", css)

    def test_news_reader_has_keyboard_navigation_and_working_refinements(self):
        root = Path(__file__).resolve().parent.parent / "frontend"
        html = (root / "index.html").read_text(encoding="utf-8")
        js = (root / "app.js").read_text(encoding="utf-8")
        css = (root / "styles.css").read_text(encoding="utf-8")
        for marker in ('id="drawer-toggle"', 'id="site-drawer"', 'class="mobile-menu drawer-links"',
                       'id="sector-jumps"', 'id="sort-order"', 'id="clear-filters"',
                       'id="snapshot-warning"', 'id="progress-track"',
                       'role="status"', 'aria-live="polite"'):
            self.assertIn(marker, html)
        for marker in ("renderSectorJumps", "dataset.jumpCategory", "sectorId(category)",
                       "source-link", "restoreFocusAfterAction", "resetFilters",
                       'model.sort === "recent"', 'model.sort === "source"',
                       'model.search.trim()', "snapshot-warning", "revisedSameScan"):
            self.assertIn(marker, js)
        self.assertIn("focus({ preventScroll: true })", js)
        self.assertIn('aria-pressed', js)
        # One unified navigation replaces duplicated desktop and mobile links.
        self.assertGreaterEqual(html.count("data-switch-morning"), 3)
        self.assertIn('aria-controls="site-drawer"', html)
        self.assertLess(html.index('id="drawer-toggle"'), html.index('class="wordmark"'))
        self.assertIn('inset: 0 auto 0 0; width: var(--drawer-width)', css)
        self.assertIn('aria-expanded="false"', html)
        self.assertIn('pageSurface.inert = true', js)
        self.assertIn('pageSurface.inert = false', js)
        self.assertIn('event.key === "Escape"', js)
        self.assertIn('event.key === "Tab"', js)
        self.assertIn('translate3d(var(--drawer-width)', css)
        self.assertIn('closest("[data-switch-morning]")', js)
        self.assertIn('setView("morning")', js)
        self.assertIn('setView("desk")', js)
        self.assertIn('id="refresh-feed"', html)
        self.assertIn('id="refresh-status"', html)
        self.assertIn("fetchFeed(true)", js)
        self.assertIn("model.refreshing", js)
        self.assertIn("selected + \"/\" + count", js)
        self.assertNotIn('class="topic-strip"', html)
        self.assertIn(".hero-layout{min-height:0}", css)
        self.assertIn(".mode-caption{display:none}", css)
        self.assertIn(".refresh-feed span{display:none}", css)
        self.assertIn("setDrawer(false)", js)
        self.assertIn("source-linked leads", html.lower())
        self.assertIn("UTC", html)
        self.assertIn("research_only_not_approved", js)
        self.assertIn("scroll-margin-top: 115px", css)
        self.assertIn("min-height: 44px", css)
        self.assertIn("prefers-reduced-motion: reduce", css)
        self.assertNotIn('type="email"', html)

    def test_editorial_typography_uses_readable_role_tokens(self):
        root = Path(__file__).resolve().parent.parent / "frontend"
        css = (root / "styles.css").read_text(encoding="utf-8")
        js = (root / "app.js").read_text(encoding="utf-8")
        html = (root / "index.html").read_text(encoding="utf-8")
        for token in ("--type-body: 1rem", "--type-meta: .875rem",
                      "--type-control: .875rem", "--type-section: 1.125rem",
                      "--type-headline:", "--measure-story: 38ch"):
            self.assertIn(token, css)
        self.assertIn(".story-item.is-morning { display: block; }", css)
        self.assertIn('if (!morning) article.append(make("span", "story-index"', js)
        self.assertIn('make("h3", "morning-sector-title", category)', js)
        self.assertIn('market briefings · ', js)
        self.assertIn('estimatedReadMinutes(stories)', js)
        self.assertIn('new Set(stories.map((s) => s.category)).size', js)
        self.assertIn('s.brief_status !== BRIEF_STATUS', js)
        self.assertIn('!safeURL(s.reviewed_source_url)', js)
        # Six categories share the five explicit review states; no synthetic sixth state.
        import re
        labels = re.search(r'const LABELS = \{(.*?)\n  \};', js, re.S).group(1)
        self.assertEqual(re.findall(r'^\s*"([^"]+)":', labels, re.M),
                         ["Natural Gas", "LNG", "Power & Electricity", "Oil & Energy",
                          "Infrastructure & Investment", "Geopolitics"])
        coverage = re.search(r'const COVERAGE_LABELS = \{(.*?)\n  \};', js, re.S).group(1)
        self.assertEqual(dict(re.findall(r'^\s*(\w+): "([^"]+)"', coverage, re.M)), {
            "populated": "Reviewed research preview",
            "quiet_day": "quiet_day — No eligible development in this reviewed edition.",
            "omission": "omission — No reviewed brief available for this edition.",
            "fetch_failure": "fetch_failure — Source evidence could not be retrieved.",
            "awaiting_review": "Research preview, awaiting review.",
        })
        self.assertIn('const CATEGORIES = Object.keys(LABELS)', js)
        self.assertIn('if (!morning && !stories.length)', js)
        self.assertIn('section.dataset.reviewStatus = status', js)
        self.assertIn('section.append(make("p", "sector-gap", COVERAGE_LABELS[status]))', js)
        self.assertIn('const status = reviewedCoverage[category]', js)
        self.assertIn('reviewedCoverage = data.morning_review?.status', js)
        self.assertIn('data.morning_review?.coverage', js)
        self.assertIn('if (story.brief_status === BRIEF_STATUS &&', js)
        self.assertIn('typeof story.summary === "string"', js)
        self.assertIn('typeof story.market_takeaway === "string"', js)
        self.assertIn('delete clean[key]', js)
        body = js.split("function briefingBody(", 1)[1].split("function relatedAngle(", 1)[0]
        self.assertIn("return null;", body)
        self.assertIn("if (brief) article.append(brief)", js)
        self.assertIn("if (brief) body.append(brief)", js)
        for obsolete in ("No source-read market briefing yet", "Market brief pending source review",
                         "story-brief-pending", 'block.classList.add("is-pending")'):
            self.assertNotIn(obsolete, js)
        self.assertNotIn('const usedEvents = new Set()', js)
        self.assertIn('data.morning_review?.status', js)
        self.assertIn('JSON.stringify(rows.map(s => s.url))', js)
        self.assertNotIn('ageHours > MORNING_MAX_AGE_HOURS', js)
        self.assertIn('for (const category of CATEGORIES)', js)
        self.assertIn('refreshMorningAge()', js)
        self.assertIn('Reviewed preview · ', js)
        self.assertIn('model.snapshot_utc = data.generated_utc', js)
        self.assertIn('Open any headline to read the source', html)
        self.assertIn("font-optical-sizing: auto", css)


    def test_reader_restores_compact_cards_and_print(self):
        root = Path(__file__).resolve().parent.parent / "frontend"
        js=(root/"app.js").read_text()
        css=(root/"styles.css").read_text()
        self.assertNotIn("block.append(figure)",js)
        self.assertIn("briefingBody(story, morning)",js)
        self.assertIn("@media print",css)
        self.assertIn("position: static !important",css)
        self.assertIn("break-inside: avoid",css)

    def test_compact_morning_intro_has_no_oversized_duplicate_artwork(self):
        root = Path(__file__).resolve().parent.parent / "frontend"
        html = (root / "index.html").read_text(encoding="utf-8")
        css = (root / "styles.css").read_text(encoding="utf-8")
        js = (root / "app.js").read_text(encoding="utf-8")
        self.assertIn('class="hero-ritual-mark"', html)
        self.assertIn('class="hero-ritual-number"', html)
        self.assertIn('class="edition-intro"', html)
        self.assertIn('class="edition-tools"', html)
        self.assertNotIn('class="hero-visual"', html)
        self.assertNotIn('class="edition-stamp"', html)
        self.assertNotIn('Your daily shot<br>', html)
        self.assertIn('class="refresh-status"', html)
        self.assertIn('"Snapshot · " + timeText(stamp, true)', js)
        self.assertIn('.hero .hero-layout {', css)
        self.assertIn('min-height: 0;', css)
        self.assertIn('.edition-tools .refresh-status:empty { display: none; }', css)
        self.assertIn('.hero-ritual-mark { display: none; }', css)

    def test_morning_pages_build_does_not_demand_artificial_six_beat_filler(self):
        workflow = (Path(__file__).resolve().parent.parent /
                    ".github/workflows/site-preview.yml").read_text(encoding="utf-8")
        self.assertIn('cron: "50 11 * * *"', workflow)
        self.assertIn("assert stories,", workflow)
        self.assertNotIn("beats.issubset(", workflow)
        self.assertIn('len(stories)>=1', workflow)
        self.assertIn("id: pages_deploy_first", workflow)
        self.assertIn("steps.pages_deploy_first.outcome == 'failure'", workflow)
        self.assertIn("Verify deployed page shell and rendered six-category stories", workflow)
        self.assertIn("Capture actual desktop and mobile EnergyBrew rendering", workflow)

    def test_site_never_misrepresents_email_signup(self):
        root = Path(__file__).resolve().parent.parent / "frontend"
        html = (root / "index.html").read_text(encoding="utf-8")
        self.assertIn("email newsletter is in development", html)
        self.assertNotIn('type="email"', html)

if __name__=="__main__":
    unittest.main()
