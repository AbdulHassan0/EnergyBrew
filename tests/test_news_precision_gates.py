"""News-ingestion precision gates from observed November 30, 2026 false positives.

All cases use synthetic data and run offline; no live publisher calls.
"""
import unittest
from datetime import datetime, timezone

from collector import parse_feed
from discovery import normalize_results
from editorial import evaluate, non_article_reason
from research_desk import assemble

NOW = datetime(2026, 11, 30, 20, 0, tzinfo=timezone.utc)
PUBLISHED = "Mon, 30 Nov 2026 19:00:00 GMT"
SPONSORED = "https://www.utilitydive.com/spons/from-pipeline-to-power-grid-growth/875432"


class NewsPrecisionGates(unittest.TestCase):
    def test_gas_station_price_headlines_are_not_natural_gas(self):
        for title in (
            "Gas Prices Continue to Fall Across Iowa",
            "Gas prices hit lowest level since March as national average falls",
            "Gas prices at the pump fall again this week",
        ):
            with self.subTest(title=title):
                result = evaluate(title)
                self.assertNotEqual(result["category"], "Natural Gas")
                self.assertFalse(result["editorial_candidate"])

    def test_explicit_natural_gas_benchmarks_remain_visible(self):
        for title in (
            "Henry Hub natural gas prices climb on stronger winter demand",
            "European gas prices rise as LNG cargo supply tightens",
            "Natural gas storage report sends gas prices higher",
        ):
            with self.subTest(title=title):
                result = evaluate(title)
                self.assertEqual(result["category"], "Natural Gas")
                self.assertTrue(result["editorial_candidate"])

    def test_explicit_gasoline_is_oil_not_natural_gas(self):
        result = evaluate("Gasoline supply drops as US gas prices rise at pumps")
        self.assertEqual(result["category"], "Oil & Energy")

    def test_sponsored_paths_and_titles_rejected_without_blacklisting_normal_reporting(self):
        cases = (
            ("PJM grid upgrade will expand LNG power supply", SPONSORED),
            ("[Sponsored]: LNG pipeline expansion approved", "https://news.example.com/articles/123"),
            ("Partner content: Major electric grid project", "https://news.example.com/articles/789"),
        )
        for title, url in cases:
            with self.subTest(url=url):
                self.assertIsNotNone(non_article_reason(title, url))
        self.assertIsNone(non_article_reason(
            "PJM grid reliability expansion approved",
            "https://www.utilitydive.com/news/grid-operator-transmission-expansion/875433"))

    def test_sponsored_source_rejected_at_rss_ingress(self):
        xml = (f'<rss version="2.0"><channel><item>'
               f'<title>PJM power grid expansion protects data centers</title>'
               f'<link>{SPONSORED}</link><pubDate>{PUBLISHED}</pubDate>'
               f'</item></channel></rss>').encode()
        items, rejected, count = parse_feed(xml, "Utility Dive News", NOW, 48)
        self.assertEqual(count, 1)
        self.assertEqual(items, [])
        self.assertEqual(rejected["non_article"], 1)

    def test_sponsored_source_rejected_at_gdelt_ingress(self):
        payload = {"articles": [{
            "url": SPONSORED, "title": "PJM power grid expansion protects data centers",
            "seendate": "20261130T190000Z"
        }]}
        leads, rejected, count = normalize_results(payload, "power_markets", NOW)
        self.assertEqual(count, 1)
        self.assertEqual(leads, [])
        self.assertEqual(rejected["non_article"], 1)

    def test_sponsored_history_cannot_reenter_research_desk(self):
        record = {
            "title": "PJM power grid expansion protects data centers",
            "url": SPONSORED, "published_utc": NOW.isoformat(),
            "published_precision": "timestamp", "source": "Utility Dive News",
            "source_class": "specialist_publisher"
        }
        result = assemble([record], [], [], now=NOW)
        self.assertEqual(result["selected_research_links"], 0)
        self.assertEqual(result["unique_relevant_urls_7d"], 0)


if __name__ == "__main__":
    unittest.main()
