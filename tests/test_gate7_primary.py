"""Offline fixtures for Gate 7 primary releases, owner grants and live smoke."""
import asyncio
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from evidence_fetch import (AccessError, EvidenceFetcher, approved_publishers,
                            check_rights, source_credit, validate_record)
from gate7_terms import TermsError, TermsFetcher
from gate7_smoke import SMOKE_PAGES, smoke
from primary_feeds import (FEEDS, FR_QUERY, REPORTS, category, collect_primary,
                           report_archive_links, report_release_date, report_matches,
                           trade_report_type, timestamp)
from review_adapters import resolve_primary
from live_evidence_preview import coverage
from test_evidence_fetch import Replay

AS_OF = "2026-12-03T12:43:00+00:00"
ARCHIVE = "https://www.eia.gov/petroleum/supply/weekly/archive/2026/2026_12_02/wpsr_2026_12_02.php"
SUMMARY = ARCHIVE.rsplit("/",1)[0]+"/download/summary.txt"
INDEX = ('<h1>Weekly Petroleum Status Report</h1><a href="'+ARCHIVE+
         '">December 2, 2026</a>').encode()
REPORT = ('<h1>Weekly Petroleum Status Report Archives</h1>'
          '<p>Data for week ending November 27, 2026 | Release Date: December 2, 2026</p>'
          '<a href="download/summary.txt">TXT</a>').encode()
TEXT = (b"Commercial crude oil inventories increased 3.3 million barrels to 422.2 million barrels. "
        b"Gasoline inventories increased 1.1 million barrels during the same reporting period.\n\n"
        b"These synthetic fixture observations describe the reporting period and are accompanied by "
        b"additional explanatory background to keep the bounded extraction ratio conservative. "
        b"The underlying figures are illustrative fixture values and not a new news publication.")
ROBOTS = b"User-agent: *\nDisallow:\n"


class Transport:
    def __init__(self, pages, robots=ROBOTS):
        self.pages=pages; self.robots=robots; self.calls=[]; self.now=100.0
    def sleep(self, seconds): self.now+=seconds
    def __call__(self,url,timeout,limit,**kwargs):
        self.calls.append((url,self.now))
        if url.endswith("/robots.txt"):
            return 200,{"Content-Type":"text/plain"},self.robots
        body,kind=self.pages.get(url,(b"","text/html"))
        return (200 if url in self.pages else 404),{"Content-Type":kind},body
    def fetcher(self):
        return EvidenceFetcher(transport=self,clock=lambda:self.now,sleeper=self.sleep,max_wait=300)


def primary(kind,url=None,day="2026-12-02"):
    return {"url":url or REPORTS[kind][0],"title":REPORTS[kind][1],
            "category":REPORTS[kind][2],"origin":"primary_release",
            "publication_date":day,"report_type":kind}


def trade(title,stamp="2026-12-02T16:30:00+00:00",verified=True):
    return {"title":title,"url":"https://example.org/trade","category":"Oil & Energy",
            "observed_time_utc":stamp,"publisher_time_verified":verified}


class PrimaryReleaseTests(unittest.TestCase):
    def test_owner_confirmations_preserve_exact_grant_limits(self):
        grants=approved_publishers()
        for h in ("oilprice.com","world-nuclear-news.org","gcaptain.com"):
            self.assertEqual(grants[h]["owner_confirmation"],"confirmed")
            self.assertEqual(grants[h]["owner_note"],"owner decision 2026-12-03; written confirmation from publisher pending")
        self.assertEqual(grants["oilprice.com"]["min_interval_seconds"],300)
        self.assertEqual(grants["oilprice.com"]["max_words_per_page"],100)
        self.assertEqual(grants["oilprice.com"]["path_allow"],[
            "/energy/*","/latest-energy-news/*","/Geopolitics/*","/Company-News/*",
            "/Finance/*","/Alternative-Energy/*","/Interviews/*"])
        self.assertEqual(grants["world-nuclear-news.org"]["max_words_per_page"],150)
        self.assertEqual(grants["world-nuclear-news.org"]["path_allow"],["/articles/*"])
        with self.assertRaises(AccessError): check_rights("https://oilprice.com/account/article")
        for host in ("rigzone.com","ogj.com"):
            with self.assertRaises(AccessError): check_rights("https://"+host+"/articles/example")

    def test_commercial_fetch_spacing_fact_cap_and_attribution(self):
        urls=("https://oilprice.com/energy/example",
              "https://world-nuclear-news.org/articles/example",
              "https://gcaptain.com/example")
        body=(b"<html><meta name='datePublished' content='2026-12-02'><main>"
              b"<p>Measured pipeline flow reached 10 Bcf/d during the current interval.</p>"
              b"<p>Measured terminal receipts reached 20 Bcf/d during the current interval.</p>"
              b"<p>Measured terminal deliveries reached 30 Bcf/d during the current interval.</p>"
              b"<p>Measured storage injection reached 40 Bcf/d during the current interval.</p>"
              b"<p>Additional synthetic background is deliberately long enough to preserve the excerpt limit "
              b"without turning these fixture examples into a whole article. Additional background "
              b"describes the methodology and its limitations.</p></main></html>")
        transport=Transport({u:(body,"text/html") for u in urls})
        f=transport.fetcher()
        for url,spacing,budget in zip(urls,(300,30,300),(100,150,100)):
            before=len(transport.calls)
            rec=f.fetch(url); validate_record(rec)
            self.assertEqual(rec["evidence_status"],"available")
            self.assertEqual(rec["reviewed_source_url"],url)
            self.assertEqual(rec["original_url"],url)
            self.assertLessEqual(sum(len(x["text"].split()) for x in rec["facts"]),budget)
            self.assertGreaterEqual(transport.calls[before+1][1]-transport.calls[before][1],spacing)
            self.assertIn(approved_publishers()[url.split("/")[2]]["attribution_required"],source_credit(url,rec["publisher"]))
            if "gcaptain.com" in url:
                self.assertEqual(len(rec["facts"]),2)
                self.assertTrue(all(len(x["text"].split())<=25 and len(x["text"])<=160 for x in rec["facts"]))

    def test_feed_collection_terms_and_robots_gate(self):
        tie=FEEDS["eia_today"][0]
        rss=(b'<rss><channel><item><title>Natural gas production reaches new level</title>'
             b'<link>https://www.eia.gov/todayinenergy/detail.php?id=12345</link>'
             b'<pubDate>Wed, 02 Dec 2026 13:00:00 GMT</pubDate></item>'
             b'<item><title>Future oil report</title><link>https://www.eia.gov/todayinenergy/detail.php?id=12346</link>'
             b'<pubDate>Fri, 04 Dec 2026 13:00:00 GMT</pubDate></item></channel></rss>')
        pages={tie:(rss,"application/rss+xml"),REPORTS["wpsr"][0]:(INDEX,"text/html"),
               ARCHIVE:(REPORT,"text/html")}
        blocked=Transport(pages)
        rows,results=collect_primary(blocked.fetcher(),{},AS_OF)
        self.assertFalse(rows); self.assertFalse(blocked.calls)
        self.assertTrue(all(x["status"]=="blocked" for x in results.values()))
        denied=Transport(pages,robots=b"User-agent: *\nDisallow: /\n")
        rows,results=collect_primary(denied.fetcher(),{"eia.gov":True},AS_OF)
        self.assertFalse(rows)
        self.assertTrue(all(url.endswith("/robots.txt") for url,_ in denied.calls))
        allowed=Transport(pages)
        rows,results=collect_primary(allowed.fetcher(),{"eia.gov":True},AS_OF)
        self.assertEqual({r["url"] for r in rows},{ARCHIVE,"https://www.eia.gov/todayinenergy/detail.php?id=12345"})
        self.assertTrue(all(r["origin"]=="primary_release" for r in rows))
        self.assertEqual(results["wpsr"]["leads"],1)
        self.assertEqual(results["eia_today"]["leads"],1)
        self.assertEqual(sum(x["requests"] for x in results.values()),len(allowed.calls))

    def test_archive_date_identity_and_petroleum_match(self):
        self.assertEqual(report_archive_links(INDEX,REPORTS["wpsr"][0],timestamp(AS_OF)),[(ARCHIVE,datetime(2026,12,2).date())])
        self.assertEqual(report_release_date(REPORT,"wpsr").isoformat(),"2026-12-02")
        self.assertIsNone(report_release_date(b"<h1>Weekly Petroleum Status Report</h1><p>Next Release Date: December 9, 2026</p>","wpsr"))
        record=trade("U.S. crude oil inventories increase by 3.3 million barrels")
        release=primary("wpsr",ARCHIVE)
        self.assertTrue(report_matches(record,release))
        self.assertEqual(resolve_primary(record,[release],verified_terms={"eia.gov":True}),ARCHIVE)
        self.assertIsNone(resolve_primary(record,[release],verified_terms={"eia.gov":False}))
        self.assertIsNone(resolve_primary(record,[dict(release,publication_date="2026-12-01")]))
        self.assertIsNone(resolve_primary(dict(record,publisher_time_verified=False),[release]))
        self.assertIsNone(resolve_primary(record,[release,primary("wpsr")]))

    def test_report_rules_exclude_forecasts_api_and_wrong_event(self):
        gas=trade("US natural gas storage withdrawals rise as working gas falls")
        self.assertEqual(trade_report_type(gas["title"]),"wngsr")
        self.assertTrue(report_matches(gas,primary("wngsr")))
        self.assertFalse(report_matches(gas,primary("wpsr",ARCHIVE)))
        steo=trade("EIA releases December Short-Term Energy Outlook")
        self.assertTrue(report_matches(steo,primary("steo")))
        for title in ("API reports U.S. crude oil inventories increased",
                      "U.S. crude inventories expected to rise",
                      "U.S. natural gas storage forecast points to withdrawals",
                      "Global crude inventories increase",
                      "Crude oil prices climb after EIA report"):
            self.assertIsNone(trade_report_type(title),title)
        for title,beat in (("LNG export authorization","LNG"),("Gas pipeline expansion","Natural Gas"),
                           ("Solar power generation","Power & Electricity"),("Offshore lease sale","Infrastructure & Investment"),
                           ("U.S. crude oil inventory","Oil & Energy"),("Sanctions restrict energy shipments","Geopolitics")):
            self.assertEqual(category(title),beat)

    def test_doe_federal_register_feed_only_fixed_query(self):
        base=FEEDS["federal_register_doe"][0]
        url="https://www.federalregister.gov/documents/2026/12/02/2026-12345/example"
        raw=('<rss><channel><item><title>Department of Energy LNG export authorization</title>'
             '<link>'+url+'</link><pubDate>Wed, 02 Dec 2026 13:00:00 GMT</pubDate></item>'
             '<item><title>FERC natural gas notice</title><link>'+url+'-ferc</link>'
             '<pubDate>Wed, 02 Dec 2026 13:00:00 GMT</pubDate></item></channel></rss>').encode()
        transport=Transport({base+FR_QUERY:(raw,"application/rss+xml")})
        f=transport.fetcher()
        rows,results=collect_primary(f,{"federalregister.gov":True},AS_OF)
        self.assertEqual([r["url"] for r in rows],[url])
        self.assertEqual(rows[0]["category"],"LNG")
        self.assertIn(base+FR_QUERY,[x[0] for x in transport.calls])
        with self.assertRaises(AccessError):
            f._request(base,1000,request_url=base+"?arbitrary=1")

    def test_terms_403_one_identification_retry_and_no_repeated_denial(self):
        calls=[]; now=[100.0]
        grant=approved_publishers()["oilprice.com"]
        def sleeper(n): now[0]+=n
        def transport(url,limit,**kwargs):
            calls.append((url,now[0],kwargs.get("user_agent")))
            if len(calls)==1: raise TermsError("http_403")
            if url.endswith("/robots.txt"): return 200,None,ROBOTS
            return 200,None,b"<p>Fixture permission</p>"
        fetcher=TermsFetcher(transport=transport,clock=lambda:now[0],sleeper=sleeper,contact="EnergyBrew admin contact@example.org")
        self.assertEqual(fetcher.fetch(grant),b"<p>Fixture permission</p>")
        self.assertEqual(len(calls),3)
        self.assertEqual(calls[0][0],calls[1][0])
        self.assertIsNone(calls[0][2])
        self.assertIn("contact@example.org",calls[1][2])
        self.assertEqual(calls[1][2],calls[2][2])
        self.assertGreaterEqual(calls[1][1]-calls[0][1],300)
        self.assertGreaterEqual(calls[2][1]-calls[1][1],300)
        failures=[]
        def forbidden(url,limit,**kwargs):
            failures.append(url); raise TermsError("http_403")
        blocked=TermsFetcher(transport=forbidden,clock=lambda:0,sleeper=lambda n:None,contact="")
        for _ in range(2):
            with self.assertRaisesRegex(TermsError,"http_403"): blocked.fetch(grant)
        self.assertEqual(len(failures),2)

    def test_wpsr_official_summary_preserves_barrel_units(self):
        transport=Transport({ARCHIVE:(REPORT,"text/html"),SUMMARY:(TEXT,"text/plain")})
        rec=transport.fetcher().fetch(ARCHIVE)
        validate_record(rec)
        self.assertEqual(rec["evidence_status"],"available")
        self.assertEqual(rec["publication_date"],"2026-12-02")
        self.assertEqual(rec["reviewed_source_url"],ARCHIVE)
        self.assertEqual(rec["facts"][0]["numbers"][0],{"value":"3.3","unit":"million barrels"})
        self.assertEqual([url for url,_ in transport.calls][-1],SUMMARY)

    def test_smoke_reports_only_counts_and_exact_unit_consistency(self):
        replay=Replay()
        f=replay.fetcher()
        # All three fixed pages use recorded synthetic article responses.
        rows=smoke(f,{"eia.gov":True,"federalregister.gov":True})
        self.assertEqual(set(rows),set(SMOKE_PAGES))
        self.assertTrue(all(r["status"]=="available" and r["facts"]>0 and r["units_preserved"] is True for r in rows.values()))
        self.assertEqual(sum(r["requests"] for r in rows.values()),len(replay.calls))
        self.assertNotIn("Bcf/d",json.dumps(rows))
        blocked=smoke(Replay().fetcher(),{})
        self.assertTrue(all(r["status"]=="blocked" and r["requests"]==0 and r["units_preserved"] is None for r in blocked.values()))

    def test_live_coverage_primary_leads_do_not_inflate_desk_denominator(self):
        desk={"generated_utc":AS_OF,"stories":[{
            "title":"U.S. crude oil inventories increase by 3.3 million barrels",
            "url":"https://example.org/trade","category":"Oil & Energy",
            "origin":"official_rss","publisher_time_verified":True,
            "observed_time_utc":"2026-12-02T16:30:00+00:00"}]}
        release=primary("wpsr",ARCHIVE)
        transport=Transport({ARCHIVE:(REPORT,"text/html"),SUMMARY:(TEXT,"text/plain")})
        terms={"eia.gov":True}
        feeds={name:dict(status="blocked",reason="rights_policy_unavailable",leads=0,requests=0) for name in FEEDS}
        feeds["wpsr"].update(status="worked",reason=None,leads=1)
        with tempfile.TemporaryDirectory() as tmp:
            with patch("live_evidence_preview.collect_primary",return_value=([release],feeds)), \
                 patch("live_evidence_preview.smoke",return_value={}):
                data=asyncio.run(coverage(desk,{},transport.fetcher(),Path(tmp)/"private",terms,{}, {},live_primary=True))
        self.assertEqual(data["unique_eligible_urls"],1)
        self.assertEqual(data["unique_urls_with_primary"],1)
        self.assertEqual(data["unique_urls_with_facts"],1)
        self.assertEqual(data["primary_leads_by_category"]["Oil & Energy"],1)
        self.assertEqual(data["categories"]["Oil & Energy"]["facts"],1)
        self.assertFalse(data["sent"])
        self.assertEqual(data["draft_model_calls"],0)
        self.assertEqual(data["reviewer_model_calls"],0)
