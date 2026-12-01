"""Research desk tests: no external requests, no publisher contents or emails."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from research_desk import assemble, generate, entry, main as desk_main

NOW = datetime(2026, 11, 18, 19, 0, tzinfo=timezone.utc)
def dt(hours=0):
    return (NOW - timedelta(hours=hours)).isoformat()
def official(url="https://eia.gov/news/1", title="US natural gas LNG feedgas supply rises"):
    return {"url":url, "title":title, "published_utc":dt(1),
            "source":"EIA", "published_precision":"timestamp"}
def global_lead(url="https://publisher.com/story/1", title="LNG export terminal expansion project approved"):
    return {"url":url, "title":title, "gdelt_first_seen_utc":dt(0.5),
            "discovery_provider":"GDELT GAL RSS"}
def release(url="https://wire.com/story/2", title="PJM power grid reliability project"):
    return {"url":url, "title":title, "feed_published_utc":dt(2),
            "provider":"Press Release Feed"}

class DeskTests(unittest.TestCase):
    def test_specialist_event_collapsed_in_short_research_desk(self):
        a=dict(official(url="https://source-a.com/one",title="China Gas Upsizes Long-Term LNG Supply with U.S. Venture Global"),source_class="specialist_publisher")
        b=dict(official(url="https://source-b.com/two",title="Venture Global’s bigger LNG deal with China Gas adds 500,000 tons annually"),source_class="specialist_publisher")
        result=assemble([a,b],[],[],now=NOW)
        self.assertEqual(result["unique_relevant_urls_7d"],2)
        self.assertEqual(result["selected_research_links"],1)
        self.assertEqual(result["publisher_timestamped_specialist_24h"],2)
        self.assertEqual(result["publisher_timestamped_official_24h"],0)
        self.assertEqual(result["likely_same_event_links_suppressed"],1)
        self.assertEqual(len(result["stories"][0]["related_reports"]),1)

    def test_grid_operator_provenance(self):
        a = dict(official(url="https://insidelines.pjm.com/a",title="PJM grid reliability transmission expansion"),source_class="system_operator_primary")
        r = assemble([a],[],[],now=NOW)
        self.assertEqual(r["stories"][0]["queue"],"system_operator_primary_24h")
        self.assertEqual(r["stories"][0]["time_basis"],"system_operator_rss_timestamp")
        self.assertEqual(r["system_operator_primary_24h"],1)
        self.assertEqual(r["publisher_timestamped_official_24h"],0)

    def test_editor_sees_collector_first_observed_time_separate_from_provider_time(self):
        lead=global_lead()
        observed=NOW-timedelta(minutes=2)
        lead["first_collector_observed_utc"]=observed.isoformat()
        desk=assemble([], [lead], [], now=NOW)
        row=desk["stories"][0]
        self.assertTrue(row["local_collection_time_known"])
        self.assertEqual(row["first_collector_observed_utc"],observed.isoformat())
        self.assertNotEqual(row["first_collector_observed_utc"],
                            row["observed_time_utc"])

    def test_legacy_lead_reports_local_collection_time_unknown(self):
        row=assemble([], [global_lead()], [], now=NOW)["stories"][0]
        self.assertFalse(row["local_collection_time_known"])
        self.assertIsNone(row["first_collector_observed_utc"])

    def test_gal_provider_timestamp_does_not_imply_original_publication_date(self):
        lead=global_lead()
        lead["discovery_provider"]="GDELT GAL RSS"
        result=assemble([], [lead], [], now=NOW)
        self.assertEqual(result["stories"][0]["time_basis"],
                         "gdelt_gal_rss_provider_time_unverified")
        self.assertFalse(result["stories"][0]["publisher_time_verified"])

    def test_specialist_publisher_provenance(self):
        article=official()
        article["source_class"]="specialist_publisher"
        result=assemble([article],[],[],now=NOW)
        self.assertEqual(result["stories"][0]["source_class"],"specialist_publisher")
        self.assertEqual(result["stories"][0]["time_basis"],"specialist_publisher_rss_timestamp")
        self.assertEqual(result["stories"][0]["queue"],"specialist_publisher_24h")

    def test_separated_provenance_and_status(self):
        r=assemble([official()], [global_lead()], [release()], now=NOW)
        self.assertEqual(r["unique_relevant_urls_7d"],3)
        self.assertEqual(r["publisher_timestamped_official_24h"],1)
        self.assertEqual(r["discovery_publisher_dates_verified"],0)
        by_kind={x["origin"]:x for x in r["stories"]}
        self.assertTrue(by_kind["official_rss"]["publisher_time_verified"])
        self.assertFalse(by_kind["global_discovery"]["publisher_time_verified"])
        self.assertEqual(by_kind["company_announcement"]["time_basis"],"third_party_release_feed_date_unverified")
        self.assertTrue(all(x["editorial_status"]=="research_only_not_approved" for x in r["stories"]))

    def test_article_first_observed_after_cutoff_is_not_retroactive_news(self):
        article=official(url="https://publisher.example.org/late-gas",
                         title="Henry Hub natural gas pipeline supply outage reported")
        article["first_collector_observed_utc"]=(NOW+timedelta(minutes=2)).isoformat()
        x=assemble([article],[],[],now=NOW,strict_cutoff=True)
        self.assertEqual(x["selected_research_links"],0)
        self.assertEqual(x["unique_relevant_urls_7d"],0)
        discovery=global_lead(url="https://publisher.example.org/late-index",
                              title="New LNG export terminal approves major expansion")
        discovery["first_collector_observed_utc"]=(NOW+timedelta(minutes=2)).isoformat()
        self.assertEqual(assemble([], [discovery], [], now=NOW,strict_cutoff=True)["selected_research_links"],0)

    def test_future_publisher_timestamp_cannot_be_displayed_as_current_news(self):
        article=official(url="https://publisher.example.org/future",
                         title="Henry Hub natural gas production falls after outage")
        article["published_utc"]=(NOW+timedelta(minutes=5)).isoformat()
        self.assertEqual(assemble([article],[],[],now=NOW,strict_cutoff=True)["selected_research_links"],0)

    def test_url_deduplicated_with_official_priority(self):
        o=official()
        d=global_lead(url=o["url"])
        r=assemble([o],[d],[],now=NOW)
        self.assertEqual(r["unique_relevant_urls_7d"],1)
        self.assertEqual(r["stories"][0]["origin"],"official_rss")
        self.assertIn("global_discovery",r["stories"][0]["other_origins"])

    def test_regulatory_day_only_cannot_be_timestamped(self):
        r=assemble([dict(official(),published_precision="day")],[],[],now=NOW)
        self.assertEqual(r["publisher_timestamped_official_24h"],0)
        self.assertEqual(r["stories"][0]["queue"],"regulatory_date_only")

    def test_missing_old_and_malformed_rejected(self):
        x=global_lead()
        x["gdelt_first_seen_utc"]=dt(24*10)
        r=assemble([], [x,dict(x,gdelt_first_seen_utc="bad")],[],now=NOW)
        self.assertEqual(r["unique_relevant_urls_7d"],0)

    def test_energy_stock_tips_are_not_ranked_as_physical_energy_news(self):
        from research_desk import low_market_impact_signal, entry
        title="Energy Transfer: A Rare Second Chance To Get In"
        self.assertTrue(low_market_impact_signal(title))
        a=global_lead(url="https://seekingalpha.com/article/4969757-energy-transfer-rare-second-chance-to-get-in",title=title)
        result=entry(a,"global_discovery",NOW)
        # The discovery link can remain research context, not a top headline.
        if result is not None:
            self.assertIn("low_commercial_impact",result["needs_editor_review"])

    def test_publisher_promotion_and_forum_announcement_flagged(self):
        from research_desk import marketing_signal, low_market_impact_signal
        self.assertTrue(marketing_signal(
            "Electra to Showcase Refinery Progress at Global Industry Forums"))
        self.assertTrue(low_market_impact_signal(
            "API Shows Oil Inventory Builds | Peak Oil News and Message Boards"))
        self.assertFalse(marketing_signal(
            "Grid operator approves major $3B transmission investment project"))

    def test_reference_data_products_are_watch_links_not_morning_stories(self):
        record=official(url="https://www.eia.gov/naturalgas/monthly",
                        title="Natural Gas Monthly")
        record["source"]="EIA What's New"
        record["source_role"]="official_data_product_notification"
        lead=entry(record,"official_rss",NOW)
        self.assertIsNotNone(lead)
        self.assertIn("scheduled_statistical_product_notification_not_news",
                      lead["needs_editor_review"])
        self.assertIn("reference_source_no_daily_news",
                      lead["needs_editor_review"])
        desk=assemble([record],[],[],now=NOW)
        self.assertEqual(desk["selected_research_links"],0)
        self.assertEqual(len(desk["data_product_watch"]),1)
        self.assertEqual(desk["held_from_main_storylist_count"],1)
        self.assertEqual(desk["held_from_main_reason_counts"][
                         "scheduled_statistical_product_notification_not_news"],1)

    def test_reference_source_cannot_sneak_in_without_migrated_role(self):
        reference=official(url="https://www.eia.gov/about/new/report",
                           title="Natural Gas Annual")
        reference["source"]="EIA What's New"
        # Legacy states may lack the newer source_role field.
        reference.pop("source_role",None)
        lead=entry(reference,"official_rss",NOW)
        self.assertIn("reference_source_no_daily_news",lead["needs_editor_review"])
        desk=assemble([reference],[],[],now=NOW)
        self.assertEqual(desk["selected_research_links"],0)

    def test_public_shortlist_blocks_stock_tips_and_commodity_charts(self):
        low_signal=[
            global_lead(url="https://site.example.com/market1",
                        title="Buy BPCL and IOCL shares as crude oil prices fall"),
            global_lead(url="https://site.example.com/market2",
                        title="Analisi Tecnica: Brent Crude Oil del 27/11/2026"),
        ]
        valid=global_lead(url="https://site.example.com/pipeline",
                          title="Alberta gas pipeline expansion boosts LNG supply capacity")
        desk=assemble([],low_signal+[valid],[],now=NOW)
        urls={row["url"] for row in desk["stories"]}
        self.assertIn(valid["url"],urls)
        self.assertNotIn(low_signal[0]["url"],urls)
        self.assertNotIn(low_signal[1]["url"],urls)
        self.assertEqual(desk["held_from_main_storylist_count"],2)
        self.assertEqual(len(desk["held_research_review_links"]),2)

    def test_source_linked_research_still_requires_editorial_review(self):
        row=official(url="https://power.example.com/report",
                     title="Power company approves new electricity transmission investment")
        desk=assemble([row],[],[],now=NOW)
        self.assertEqual(desk["selected_research_links"],1)
        self.assertFalse(desk["stories"][0]["independent_corroboration_verified"])
        self.assertEqual(desk["stories"][0]["editorial_status"],
                         "research_only_not_approved")

    def test_spanish_and_polish_latin_script_headlines_need_translation_review(self):
        from research_desk import likely_non_english_latin_title
        spanish="Revancha en Vaca Muerta: tras tres derrotas seguidas, Techint ganó un contrato clave en Argentina LNG"
        polish="Nasi sąsiedzi dogadali się z USA. Wielki kontrakt na LNG"
        self.assertTrue(likely_non_english_latin_title(spanish))
        self.assertTrue(likely_non_english_latin_title(polish))
        self.assertFalse(likely_non_english_latin_title(
            "PJM approves data center transmission project for regional reliability"))

    def test_foreign_script_and_promotional_flags(self):
        x=global_lead(title="Ελλάδα LNG export terminal expansion")
        y=release(title="Vendor launches SEO services for power grid operators")
        r=assemble([], [x],[y],now=NOW)
        self.assertEqual(r["selected_research_links"],0)
        self.assertTrue(any("translation_and_source_review" in row["hold_reasons"]
                            for row in r["held_research_review_links"]))
        self.assertIn("promotional_or_generic_marketing", entry(y, "company_announcement", NOW)["needs_editor_review"])
        self.assertTrue(any("promotional_or_generic_marketing" in row["hold_reasons"]
                            for row in r["held_research_review_links"]))

    def test_domain_cap(self):
        leads=[global_lead(url=f"https://same.org/news/{n}",title=f"LNG export terminal expansion project {n}") for n in range(10)]
        r=assemble([],leads,[],now=NOW)
        self.assertEqual(r["selected_research_links"],4)

    def test_official_news_ranks_above_release_even_with_lower_raw_score(self):
        o=official(title="Natural gas production pipeline expansion")
        p=release(title="Natural gas LNG feedgas pipeline expansion investment project")
        r=assemble([o],[],[p],now=NOW)
        self.assertEqual(r["stories"][0]["origin"],"official_rss")

    def test_release_cap_and_low_impact_flag(self):
        releases=[release(url=f"https://wire.com/{i}",title=f"LNG terminal expansion infrastructure project {i}") for i in range(5)]
        d=global_lead(title="Students empowered to conserve electricity")
        r=assemble([], [d], releases, now=NOW)
        self.assertLessEqual(sum(x["origin"]=="company_announcement" for x in r["stories"]),2)
        self.assertFalse(any(x["title"] == d["title"] for x in r["stories"]))  # filtered before selection

    def test_geopolitics_is_a_sixth_market_news_beat(self):
        a=official(url="https://news.example.com/hormuz",
            title="Iranian drone attacks disrupt oil tanker shipping through Strait of Hormuz")
        result=assemble([a],[],[],now=NOW)
        self.assertEqual(result["selected_research_links"],1)
        story=result["stories"][0]
        self.assertEqual(story["category"],"Geopolitics")
        self.assertIn("Oil & Energy",story["coverage_themes"])
        self.assertNotIn("Geopolitics",result["missing_categories"])

    def test_political_news_without_energy_exposure_is_not_a_market_lead(self):
        x=global_lead(title="European Union announces parliamentary election date")
        result=assemble([], [x], [], now=NOW)
        self.assertEqual(result["selected_research_links"],0)

    def test_every_available_beat_can_be_selected_in_short_six_story_desk(self):
        candidates=[
            ("Henry Hub natural gas storage prices rise", "Natural Gas"),
            ("Venture Global LNG supply agreement expands", "LNG"),
            ("PJM power grid electricity reliability update", "Power & Electricity"),
            ("WTI crude oil inventories weekly report", "Oil & Energy"),
            ("FERC infrastructure pipeline expansion investment project", "Infrastructure & Investment"),
            ("Iranian drone attacks threaten oil tankers near Strait of Hormuz", "Geopolitics"),
        ]
        rows=[official(url=f"https://source-{i}.example.com/news/{i}",
                       title=title) for i,(title,_) in enumerate(candidates)]
        result=assemble(rows,[],[],now=NOW,max_stories=6)
        self.assertEqual(len(result["stories"]),6)
        for _,category in candidates:
            self.assertEqual(result["selected_category_counts"][category],1)

    def test_inferred_speculative_geopolitics_gets_review_flag_and_lower_rank(self):
        x=official(url="https://news.example.com/is-war-looming",
                   title="Is another US Iran war looming?")
        y=official(url="https://news2.example.com/oil-strikes",
                   title="Iranian missile attacks hit oil tankers in Strait of Hormuz")
        result=assemble([x,y],[],[],now=NOW)
        a=entry(x,"official_rss",NOW)
        b=next(row for row in result["stories"] if "oil tankers" in row["title"])
        self.assertIn("energy_market_exposure_inferred",a["needs_editor_review"])
        self.assertIn("speculative_geopolitical_headline",a["needs_editor_review"])
        self.assertEqual(result["selected_research_links"],1)
        self.assertEqual(result["held_from_main_storylist_count"],1)
        self.assertTrue(any("looming" in row["title"] for row in result["held_research_review_links"]))
        self.assertEqual(b["editorial_status"],"research_only_not_approved")

    def test_infrastructure_as_secondary_topic(self):
        r=assemble([official(title="Gas pipeline expansion for LNG exports")], [], [], now=NOW)
        self.assertEqual(r["selected_topic_coverage_counts"]["Infrastructure & Investment"],1)
        self.assertNotIn("Infrastructure & Investment",r["missing_categories"])

    def test_saved_state_rebuild_honors_original_scan_timestamp(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            publisher=official(url="https://www.eia.gov/news/hub",
                               title="Henry Hub natural gas storage draw raises price")
            late=official(url="https://www.eia.gov/news/late",
                          title="Natural gas pipeline outage halts deliveries")
            late["first_collector_observed_utc"]=(NOW+timedelta(minutes=2)).isoformat()
            (root/"rss.json").write_text(json.dumps({"articles":[publisher,late]}))
            (root/"discovery.json").write_text(json.dumps({"leads":[]}))
            (root/"releases.json").write_text(json.dumps({"leads":[]}))
            rc=desk_main(["--rss-state",str(root/"rss.json"),
                          "--discovery-state",str(root/"discovery.json"),
                          "--releases-state",str(root/"releases.json"),
                          "--output",str(root/"out"),
                          "--as-of-utc",NOW.isoformat()])
            self.assertEqual(rc,0)
            out=json.loads((root/"out"/"desk.json").read_text())
            self.assertEqual(out["generated_utc"],NOW.isoformat())
            self.assertEqual(out["selected_research_links"],1)
            with self.assertRaises(SystemExit):
                desk_main(["--as-of-utc","2026-11-18T19:00:00"])

    def test_report_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"rss.json").write_text(json.dumps({"articles":[official()]}))
            (root/"discovery.json").write_text(json.dumps({"leads":[global_lead()]}))
            result=generate(root/"rss.json",root/"discovery.json",root/"missing.json",root/"out",now=NOW)
            self.assertEqual(result["selected_research_links"],2)
            self.assertTrue((root/"out/desk.json").exists())
            self.assertIn("Not fact-checked", (root/"out/desk.md").read_text())
            self.assertIn("Held from the main shortlist", (root/"out/desk.md").read_text())

if __name__=="__main__":
    unittest.main()
