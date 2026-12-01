"""Separate official statistical-product alerts from market-moving editorial news."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from collector import DATA_PRODUCT_SOURCES, parse_feed, collect
from research_desk import assemble
from sector_agents import PROFILES, run_agent, combine_agents

NOW=datetime(2026,11,30,22,tzinfo=timezone.utc)
SHA="d"*40
DATA=b"""<rss><channel><item><title>Natural Gas Monthly</title>
<link>https://www.eia.gov/naturalgas/monthly/</link>
<pubDate>Mon, 30 Nov 2026 05:00:00 GMT</pubDate>
</item></channel></rss>"""


class StatisticalProductSeparationTests(unittest.TestCase):
    def test_eia_whats_new_is_official_public_metadata_but_not_news(self):
        self.assertIn("EIA What's New",DATA_PRODUCT_SOURCES)
        items,rejected,count=parse_feed(DATA,"EIA What's New",NOW,48)
        self.assertEqual((len(items),count),(1,1))
        self.assertEqual(rejected["old"],0)
        self.assertEqual(items[0]["category"],"Natural Gas")
        self.assertEqual(items[0]["source_class"],"official_agency")
        self.assertEqual(items[0]["source_role"],"official_data_product_notification")
        self.assertFalse(items[0]["editorial_candidate"])

    def test_data_notice_retained_for_sector_research_without_appearing_in_news(self):
        items,_,_=parse_feed(DATA,"EIA What's New",NOW,48)
        desk=assemble(items,[],[],now=NOW)
        self.assertEqual(desk["editorial_focus"]["primary_count"],0)
        self.assertEqual(desk["selected_research_links"],0)
        self.assertEqual(desk["queue_counts"]["official_data_product_notification"],1)
        self.assertEqual(len(desk["data_product_watch"]),1)
        natural=run_agent("natural_gas",items,[],[],now=NOW,snapshot_sha=SHA)
        self.assertEqual(natural["publisher_dated_count"],0)
        self.assertEqual(len(natural["official_data_product_updates"]),1)
        self.assertEqual(natural["official_data_product_updates"][0]["editorial_status"],
                         "official_data_product_notification_not_news")
        all_agents=[run_agent(slug,items,[],[],now=NOW,snapshot_sha=SHA)
                    for slug in PROFILES]
        combined=combine_agents(all_agents)
        self.assertEqual(combined["per_category_counts"]["Natural Gas"],0)
        self.assertEqual(combined["agent_activity"]["Natural Gas"]["official_data_product_updates"],1)

    def test_legacy_eia_news_overpromotion_is_migrated_without_data_loss(self):
        with tempfile.TemporaryDirectory() as td:
            state=Path(td)/"articles.json"
            state.write_text(json.dumps({"articles":[{
                "id":"legacy","title":"Natural Gas Monthly",
                "url":"https://www.eia.gov/naturalgas/monthly",
                "source":"EIA What's New","published_precision":"timestamp",
                "published_utc":(NOW-timedelta(hours=10)).isoformat(),
                "editorial_candidate":True}],
                "runs":[],"source_health":{}}))
            empty=b"<rss><channel></channel></rss>"
            result=collect(state,Path(td)/"out",now=NOW,
                           fetcher=lambda url:(empty,200))
            articles=json.loads(state.read_text())["articles"]
            self.assertEqual(len(articles),1)
            self.assertFalse(articles[0]["editorial_candidate"])
            self.assertEqual(articles[0]["source_role"],"official_data_product_notification")
            self.assertEqual(result["editorial_candidates_24h"],0)
            self.assertEqual(result["feeds_connected"],result["feeds_checked"])

    def test_actual_material_market_news_from_other_publishers_remains_eligible(self):
        independent=b"""<rss><channel><item>
        <title>Henry Hub natural gas supply outage disrupts pipeline deliveries</title>
        <link>https://news.example.com/natural-gas-outage</link>
        <pubDate>Mon, 30 Nov 2026 21:00:00 GMT</pubDate>
        </item></channel></rss>"""
        items,_,_=parse_feed(independent,"OilPrice.com News",NOW,48)
        self.assertTrue(items[0]["editorial_candidate"])
        desk=assemble(items,[],[],now=NOW)
        self.assertEqual(desk["editorial_focus"]["primary_count"],1)


if __name__=="__main__":
    unittest.main()
