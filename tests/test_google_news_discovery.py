"""Google News RSS is a research-only sector gap detector, not journalism."""
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from google_news_discovery import (PROVIDER, QUERY_BEATS, search_url, parse_feed,
                                  collect)
NOW=datetime(2026,11,30,18,0,tzinfo=timezone.utc)

def fake_rss(url):
    query=parse_qs(urlsplit(url).query)["q"][0]
    marker=("lng" if "liquefied natural gas" in query else
            "naturalgas" if "Henry Hub" in query else
            "grid" if "electricity grid" in query else
            "oil" if "crude oil" in query else
            "infrastructure" if "pipeline expansion" in query else "geo")
    return (f"""<rss version="2.0"><channel><title>Google News</title>
    <item><title>New {marker} energy project approved - Independent News</title>
    <link>https://news.google.com/rss/articles/CBMi_{marker}123?oc=5</link>
    <guid>CBMi_{marker}123</guid>
    <pubDate>Mon, 30 Nov 2026 17:00:00 GMT</pubDate>
    <source url="https://independent.example.com">Independent News</source>
    <description>DO NOT PERSIST COPYRIGHTED SNIPPETS</description>
    </item></channel></rss>""".encode(),200)

class GoogleNewsDiscoveryTests(unittest.TestCase):
    def test_six_distinct_sector_queries_no_articles_scraped(self):
        self.assertEqual(len(QUERY_BEATS),6)
        self.assertEqual(len({search_url(q) for _,q in QUERY_BEATS}),6)
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"google.json"
            d=collect(p,Path(td)/"out",now=NOW,fetcher=fake_rss)
            self.assertEqual(d["feeds_connected"],6)
            self.assertEqual(d["urls_new_to_state"],6)
            self.assertEqual(d["independent_publisher_stories_verified"],0)
            self.assertEqual(d["newsletter_eligible"],0)
            found=json.loads(p.read_text())["leads"]
            self.assertEqual(len(found),6)
            for row in found:
                self.assertEqual(row["discovery_provider"],PROVIDER)
                self.assertFalse(row["published_time_verified"])
                self.assertFalse(row["editorial_candidate"])
                self.assertIsNone(row["publisher_published_utc"])
                self.assertEqual(row["publisher_hint"],"Independent News")
                self.assertNotIn("description",row)
                self.assertNotIn("DO NOT PERSIST",json.dumps(row))
                self.assertIn(row["discovery_sector"],dict(QUERY_BEATS))
                self.assertEqual(row["first_collector_observed_utc"],NOW.isoformat())
                self.assertTrue(row["url"].startswith("https://news.google.com/rss/articles/"))

    def test_same_index_links_do_not_create_fake_six_publishers(self):
        def same_link(_):
            b,_=fake_rss(search_url(QUERY_BEATS[0][1]))
            return b,200
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"g.json"
            a=collect(p,Path(td)/"o",now=NOW,fetcher=same_link)
            self.assertEqual(a["urls_new_to_state"],1)
            self.assertEqual(len(json.loads(p.read_text())["leads"]),1)
            b=collect(p,Path(td)/"o",now=NOW,fetcher=same_link)
            self.assertEqual(b["urls_new_to_state"],0)
            self.assertEqual(len(json.loads(p.read_text())["leads"]),1)
            self.assertEqual(json.loads(p.read_text())["leads"][0]["first_collector_observed_utc"],
                             NOW.isoformat())

    def test_rss_without_pubdate_or_not_google_wrapper_rejected(self):
        b,_=fake_rss(search_url(QUERY_BEATS[0][1]))
        invalid=b.replace(b"<pubDate>Mon, 30 Nov 2026 17:00:00 GMT</pubDate>",b"")
        leads,reject=parse_feed(invalid,"LNG",NOW)
        self.assertFalse(leads)
        self.assertEqual(reject["invalid_provider_time"],1)
        other=b.replace(b"https://news.google.com/rss/articles/",b"https://example.com/articles/")
        leads,reject=parse_feed(other,"LNG",NOW)
        self.assertEqual(leads,[])
        self.assertEqual(reject["not_google_news_article"],1)
        with self.assertRaises(ValueError):
            parse_feed(b"<html>Rate limited</html>","LNG",NOW)

    def test_429_stops_entire_batch_and_persists_cooldown_no_retry(self):
        calls=[]
        def blocked(url):
            calls.append(url)
            raise HTTPError(url,429,"Too Many Requests",{},None)
        with tempfile.TemporaryDirectory() as td:
            state,out=Path(td)/"g.json",Path(td)/"o"
            first=collect(state,out,now=NOW,fetcher=blocked)
            self.assertEqual(len(calls),1)
            self.assertEqual(first["feeds_connected"],0)
            self.assertEqual(first["source_checks"][0]["error"],"HTTP 429")
            self.assertTrue(first["provider_cooldown_until_utc"])
            second=collect(state,out,now=NOW,fetcher=blocked)
            self.assertEqual(len(calls),1)
            self.assertEqual(second["status"],"failed_or_cooldown")
            self.assertEqual(second["feeds_connected"],0)
            self.assertEqual(second["source_checks"][-1]["skipped_upstream_cooldown"],True)

    def test_403_also_stops_no_alternate_host(self):
        calls=[]
        def reject(url):
            calls.append(url)
            raise HTTPError(url,403,"Forbidden",{},None)
        with tempfile.TemporaryDirectory() as td:
            d=collect(Path(td)/"g.json",Path(td)/"o",now=NOW,fetcher=reject)
            self.assertEqual(len(calls),1)
            self.assertEqual(d["source_checks"][0]["error"],"HTTP 403")
            self.assertTrue(all(not s["connected"] for s in d["source_checks"]))

    def test_corrupt_state_does_not_erase_old_state(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"g.json"
            p.write_text('{"leads":{"wrong":true}}')
            with self.assertRaises(ValueError):
                collect(p,Path(td)/"o",now=NOW,fetcher=fake_rss)
            self.assertIn("wrong",p.read_text())

if __name__=="__main__":
    unittest.main()
