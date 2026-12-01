"""Real RSS reliability regressions: rate limits, stale recirculation, cutoff.

No internet calls or publisher text. The shared fetch pool must avoid even
initial eager prefetch for a publisher whose 429 cooldown has not expired.
"""
import json
import tempfile
import unittest
from unittest.mock import patch
from datetime import datetime, timedelta, timezone
from pathlib import Path

from collector import collect, parse_feed, SOURCES
from rss_cooldown import (skipped_feed_urls, backoff_seconds,
                          retry_after_delay)
from rss_fetch_pool import concurrent_first_fetches
from public_collector_guard import ensure_sources_public, RIGHTS_BLOCKED_DIRECT_FEED_HOSTS

NOW = datetime(2026, 11, 30, 16, 0, tzinfo=timezone.utc)
SAMPLE = (
    b'<rss><channel><item><title>Henry Hub natural gas market expansion</title>'
    b'<link>https://example.org/news/henry-hub-investment</link>'
    b'<pubDate>Mon, 30 Nov 2026 15:40:00 GMT</pubDate>'
    b'</item></channel></rss>'
)
RATE_LIMIT_SOURCE = SOURCES[0][1]


def fake_rss(url):
    return SAMPLE, 200


class RateLimitTests(unittest.TestCase):
    def test_429_cooldown_is_durable_and_never_counts_a_skipped_network_poll(self):
        with tempfile.TemporaryDirectory() as td:
            state, out = Path(td)/"state.json", Path(td)/"out"
            calls = []
            def rate_limited(url):
                calls.append(url)
                return (b"",429) if url == RATE_LIMIT_SOURCE else fake_rss(url)
            initial = collect(state,out,now=NOW,fetcher=rate_limited)
            original = json.loads(state.read_text())["source_health"][SOURCES[0][0]]
            self.assertEqual(calls.count(RATE_LIMIT_SOURCE),1)
            self.assertEqual(original["rate_limit_streak"],1)
            self.assertEqual(original["last_http_status"],429)
            self.assertGreaterEqual(
                datetime.fromisoformat(original["rate_limit_cooldown_until_utc"]),
                NOW+timedelta(hours=6))
            calls.clear()
            second = collect(state,out,now=NOW+timedelta(hours=2),fetcher=rate_limited)
            self.assertEqual(calls.count(RATE_LIMIT_SOURCE),0)
            self.assertEqual(second["feeds_skipped_upstream_rate_limit"],1)
            self.assertEqual(second["feeds_network_attempted"],len(SOURCES)-1)
            next_health = json.loads(state.read_text())["source_health"][SOURCES[0][0]]
            self.assertEqual(next_health["rate_limit_streak"],1)
            self.assertEqual(next_health["last_attempt_utc"],original["last_attempt_utc"])
            self.assertEqual(next_health["consecutive_failures"],original["consecutive_failures"])
            self.assertEqual(second["feeds_connected"],len(SOURCES)-1)
            self.assertNotEqual(second["scan_state"],"healthy")
            self.assertEqual(initial["feeds_skipped_upstream_rate_limit"],0)

    def test_cooldown_expires_then_retests_and_resets_on_success(self):
        with tempfile.TemporaryDirectory() as td:
            state, out=Path(td)/"state.json", Path(td)/"out"
            calls = []
            def flaky(url):
                calls.append(url)
                return (b"",429) if url == RATE_LIMIT_SOURCE and len(
                    [x for x in calls if x==RATE_LIMIT_SOURCE]) == 1 else fake_rss(url)
            collect(state,out,now=NOW,fetcher=flaky)
            collect(state,out,now=NOW+timedelta(hours=7),fetcher=flaky)
            self.assertEqual(calls.count(RATE_LIMIT_SOURCE),2)
            health=json.loads(state.read_text())["source_health"][SOURCES[0][0]]
            self.assertEqual(health["rate_limit_streak"],0)
            self.assertIsNone(health["rate_limit_cooldown_until_utc"])
            self.assertEqual(health["consecutive_failures"],0)

    def test_repeat_429_escalates_to_twelve_hours(self):
        with tempfile.TemporaryDirectory() as td:
            state, out=Path(td)/"state.json",Path(td)/"out"
            calls=[]
            def limited(url):
                calls.append(url)
                return (b"",429) if url==RATE_LIMIT_SOURCE else fake_rss(url)
            collect(state,out,now=NOW,fetcher=limited)
            collect(state,out,now=NOW+timedelta(hours=7),fetcher=limited)
            h=json.loads(state.read_text())["source_health"][SOURCES[0][0]]
            self.assertEqual(h["rate_limit_streak"],2)
            self.assertGreaterEqual(datetime.fromisoformat(h["rate_limit_cooldown_until_utc"]),
                                    NOW+timedelta(hours=19))
            self.assertEqual(calls.count(RATE_LIMIT_SOURCE),2)

    def test_explicit_retry_after_is_honored(self):
        self.assertEqual(retry_after_delay({"Retry-After":"43200"},NOW),43200)
        self.assertEqual(backoff_seconds(1,{"Retry-After":"43200"},NOW),43200)
        self.assertEqual(backoff_seconds(1,{"Retry-After":"invalid"},NOW),6*3600)
        self.assertEqual(backoff_seconds(5,{},NOW),24*3600)

    def test_eager_pool_makes_zero_requests_to_skipped_source(self):
        with tempfile.TemporaryDirectory() as td:
            state=Path(td)/"state.json"
            state.write_text(json.dumps({"articles":[],"runs":[],"source_health":{
                SOURCES[0][0]:{"rate_limit_cooldown_until_utc":
                    (NOW+timedelta(hours=10)).isoformat()}
            }}))
            skip=skipped_feed_urls(SOURCES,state,NOW)
            self.assertEqual(skip,{RATE_LIMIT_SOURCE})
            calls=[]
            pool,get=concurrent_first_fetches(sources=SOURCES,
                    fetcher=lambda url:(calls.append(url) or fake_rss(url)),
                    skip_urls=skip,on_demand_urls=())
            try:
                for _,url in SOURCES[1:]:
                    get(url)
                self.assertNotIn(RATE_LIMIT_SOURCE,calls)
                with self.assertRaisesRegex(RuntimeError,"cooldown"):
                    get(RATE_LIMIT_SOURCE)
            finally:
                pool.shutdown(wait=True)

    def test_bad_state_cannot_silently_turn_off_safety_skip(self):
        with tempfile.TemporaryDirectory() as td:
            state=Path(td)/"state.json"
            state.write_text("{not json")
            with self.assertRaisesRegex(ValueError,"inspect RSS state"):
                skipped_feed_urls(SOURCES,state,NOW)

    def test_direct_restricted_commercial_feed_is_not_permitted(self):
        self.assertIn("spglobal.com",RIGHTS_BLOCKED_DIRECT_FEED_HOSTS)
        self.assertIn("interfaxenergy.com",RIGHTS_BLOCKED_DIRECT_FEED_HOSTS)
        ensure_sources_public()


class PublisherFreshnessTests(unittest.TestCase):
    def test_revised_publisher_date_cannot_make_old_url_a_new_daily_story(self):
        old = (
            b'<rss><channel><item><title>Henry Hub natural gas storage rises</title>'
            b'<link>https://example.org/news/recirculated</link>'
            b'<pubDate>Sun, 29 Nov 2026 10:00:00 GMT</pubDate>'
            b'</item></channel></rss>'
        )
        new = (
            b'<rss><channel><item><title>Henry Hub natural gas storage rises</title>'
            b'<link>https://example.org/news/recirculated</link>'
            b'<pubDate>Mon, 30 Nov 2026 15:45:00 GMT</pubDate>'
            b'</item></channel></rss>'
        )
        with tempfile.TemporaryDirectory() as td:
            state,out=Path(td)/"state.json",Path(td)/"out"
            collect(state,out,now=NOW-timedelta(hours=28),fetcher=lambda u:(old,200))
            late=collect(state,out,now=NOW,fetcher=lambda u:(new,200))
            rec=json.loads(state.read_text())["articles"][0]
            self.assertEqual(rec["published_utc"],"2026-11-29T10:00:00+00:00")
            self.assertTrue(rec["publisher_timestamp_revision_observed"])
            self.assertEqual(late["editorial_candidates_24h"],0)
            self.assertEqual(late["publisher_timestamp_conflicts"],len(SOURCES))
            self.assertNotIn("publisher_date_precision_conflict",rec)
            self.assertEqual(late["new_article_links"],0)

    @patch("collector.SOURCES", SOURCES + [("Federal Register notices", "https://www.federalregister.gov/api/v1/documents.rss?conditions%5Bagencies%5D%5B%5D=federal-energy-regulatory-commission")])
    def test_date_only_duplicate_does_not_move_timestamped_article_to_midnight(self):
        timed = (
            b'<rss><channel><item><title>FERC LNG natural gas infrastructure approval</title>'
            b'<link>https://example.org/ferc/stable</link>'
            b'<pubDate>Mon, 30 Nov 2026 13:45:00 GMT</pubDate>'
            b'</item></channel></rss>'
        )
        with tempfile.TemporaryDirectory() as td:
            state, out = Path(td)/"state.json", Path(td)/"out"
            def same_url_all_sources(url):
                return timed, 200
            result = collect(state,out,now=NOW,fetcher=same_url_all_sources)
            article = json.loads(state.read_text())["articles"][0]
            self.assertEqual(article["published_utc"],"2026-11-30T13:45:00+00:00")
            self.assertTrue(article["publisher_date_precision_conflict"])
            self.assertEqual(result["publisher_timestamp_conflicts"],0)

    def test_day_precision_never_fabricates_intraday_release_clock(self):
        xml=(
            b'<rss><channel><item><title>FERC approves natural gas pipeline permit</title>'
            b'<link>https://example.gov/permit/20</link>'
            b'<pubDate>Mon, 30 Nov 2026 15:30:00 GMT</pubDate>'
            b'</item></channel></rss>'
        )
        items,_,_=parse_feed(xml,"Federal Register notices",NOW,48,date_precision="day")
        self.assertEqual(items[0]["published_utc"],"2026-11-30T00:00:00+00:00")
        self.assertEqual(items[0]["published_precision"],"day")
        self.assertFalse(items[0]["editorial_candidate"])


if __name__=="__main__":
    unittest.main()
