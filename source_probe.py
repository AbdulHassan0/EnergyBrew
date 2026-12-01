"""Measure real energy-specialist RSS endpoints before making them production sources.

The probe collects public headline/link metadata only. It does not scrape articles,
copy bodies, bypass paywalls, or claim that public feeds grant reuse rights.
"""
from __future__ import annotations
import argparse
import json
import hashlib
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen

from collector import MAX_BYTES, USER_AGENT, parse_feed, feed_newest_published

# Directly advertised publisher endpoints, staged for hosted validation.
CANDIDATES = (
    # Provider RSS available from verified site RSS directories; staged, not enabled.
    ("Utility Dive Latest News", "https://www.utilitydive.com/feeds/news/"),
    ("PJM Inside Lines", "https://insidelines.pjm.com/feed/"),
    # These are *unverified* conventional WordPress alternate formats.
    # Probe only: never quietly replace a failing configured primary feed.
    ("PJM Inside Lines RSS2 alternate (probe only)", "https://insidelines.pjm.com/feed/rss2/"),
    ("PJM Inside Lines Atom alternate (probe only)", "https://insidelines.pjm.com/feed/atom/"),
    ("EIA What's New", "https://www.eia.gov/about/new/WNtest3.php"),
    # Links explicitly advertised by the originating public agency/operator.
    # They stay in probe-only mode until real hosted parsing + source policy pass.
    ("ISO New England Newswire", "https://isonewswire.com/feed/"),
    ("USGS National News Releases", "https://www.usgs.gov/news/national-news-release/feed"),
    ("EIA Gasoline & Diesel Update", "https://www.eia.gov/petroleum/gasdiesel/includes/gas_diesel_rss.xml"),
    ("EIA Heating Oil & Propane Update", "https://www.eia.gov/petroleum/heatingoilpropane/includes/hopu_rss.xml"),
    # Official US federal agency endpoints: public metadata-only availability probes.
    ("DOE HGEO Press Releases", "https://www.energy.gov/hgeo/listings/hgeo-press-releases-and-techlines?view=rss"),
    ("DOE Resource Sustainability", "https://www.energy.gov/hgeo/listings/office-resource-sustainability-news?view=rss"),
    ("FERC eForms RSS", "https://ecollection.ferc.gov/api/rssfeed"),
    ("Offshore Energy News", "https://www.offshore-energy.biz/feed"),
    ("OilPrice.com News", "https://oilprice.com/rss.xml"),
    # Original publisher-advertised RSS endpoints: one-off metadata
    # reachability + timeliness probes, NOT automatic republication rights.
    # DCD explicitly advertises this feed; verify actual fresh article volume.
    ("Data Center Dynamics (candidate)", "https://www.datacenterdynamics.com/rss/"),
    ("Maritime Executive (candidate)", "https://www.maritime-executive.com/articles.rss"),
    ("World Oil Latest News (candidate)", "https://www.worldoil.com/rss?feed=news"),
    ("World Oil Haynesville (candidate)", "https://www.worldoil.com/rss?feed=topic:haynesville"),
    ("World Oil LNG (candidate)", "https://www.worldoil.com/rss?feed=topic:lng"),
    ("Canary Media Energy (candidate)", "https://www.canarymedia.com/rss.rss"),
    ("Renewable Energy World (candidate)", "https://www.renewableenergyworld.com/feed/"),
    ("BSEE Offshore Agency News (candidate)", "https://bsee_prod.opengov.ibmcloud.com/feed/news-items/rss.xml"),
    # Cross-sector specialist feeds discovered from public energy trade
    # publisher inventories. Metadata-only source probe, no article bodies.
    ("Energy Voice", "https://www.energyvoice.com/feed/"),
    ("Offshore Technology", "https://www.offshore-technology.com/feed/"),
    ("Power Technology", "https://www.power-technology.com/feed/"),
    ("pv magazine Global", "https://www.pv-magazine.com/feed/"),
    ("Carbon Brief", "https://www.carbonbrief.org/feed/"),
    ("CleanTechnica", "https://cleantechnica.com/feed/"),
    ("Oil & Gas 360", "https://www.oilandgas360.com/feed/"),
    ("Energy Capital & Power", "https://energycapitalpower.com/feed/"),
    ("World Nuclear News", "https://world-nuclear-news.org/rss"),
    ("Gas Processing & LNG", "https://www.gasprocessingnews.com/rss/"),
    ("Pipeline Journal", "https://www.pipeline-journal.net/rss.xml"),
    ("Hellenic Shipping LNG", "https://www.hellenicshippingnews.com/category/lng/feed/"),
    ("LNG Global", "https://lngglobal.com/lng-news/feed/"),
    ("Energy Connects", "https://www.energyconnects.com/feed/"),
    # Google indexed these original publisher names in material gas/LNG
    # stories. Direct RSS exists only if the hosted probe proves it.
    ("Natural Gas Intelligence", "https://www.naturalgasintel.com/feed/"),
    ("RBN Energy", "https://rbnenergy.com/feed/"),
    ("Hart Energy", "https://www.hartenergy.com/feed"),
    ("gCaptain", "https://gcaptain.com/feed/"),
    ("Baird Maritime", "https://www.bairdmaritime.com/feed/"),
    ("EnergyNow", "https://energynow.com/feed/"),
    ("EnergyNow Canada", "https://energynow.ca/feed/"),
    ("World Energy News", "https://www.worldenergynews.com/rss"),
    ("LNG Industry RSS alternate", "https://www.lngindustry.com/rss/"),
    # Last-mile independent gas/midstream sources; no direct parser or 
    # commercial reuse enabled unless live quality and access review passes.
    ("Pipeline Gas Journal rss", "https://pgjonline.com/rss"),
    ("Pipeline Gas Journal feed", "https://pgjonline.com/feed/"),
    ("World Pipelines feed", "https://www.worldpipelines.com/feed/"),
    ("World Pipelines rss", "https://www.worldpipelines.com/rss/"),
    ("Gas Pathways", "https://gaspathways.com/feed/"),
    ("OilGasDaily", "https://www.oilgasdaily.com/oilgasdaily.xml"),
    ("Energy News Network", "https://energynews.us/feed/"),
    ("Oil Gas 360 Natural Gas category", "https://www.oilandgas360.com/category/natural-gas/feed/"),
    # Staged feeds: connection/volume probe ONLY, not production-enabled or licensed.
    ("POWER Magazine", "https://www.powermag.com/feed/"),
    ("Power Engineering", "https://www.power-eng.com/feed/"),
    ("Energy Storage News", "https://www.energy-storage.news/feed/"),
    ("LNG Prime", "https://lngprime.com/feed/"),
    ("LNG Industry", "https://www.lngindustry.com/feed/"),
)

# Explicitly distinguish a reachable RSS URL from authorized commercial use.
# Blocking is for adding a DIRECT AUTOMATED source to collection; a public link
# discovered through a search index remains a source for human verification.
PROBE_RIGHTS_STATUS = {
    "Pipeline Gas Journal rss": "metadata_probe_only_no_reuse_clearance",
    "Pipeline Gas Journal feed": "metadata_probe_only_no_reuse_clearance",
    "World Pipelines feed": "metadata_probe_only_no_reuse_clearance",
    "World Pipelines rss": "metadata_probe_only_no_reuse_clearance",
    "Gas Pathways": "metadata_probe_only_no_reuse_clearance",
    "OilGasDaily": "metadata_probe_only_no_reuse_clearance",
    "Energy News Network": "metadata_probe_only_no_reuse_clearance",
    "Oil Gas 360 Natural Gas category": "metadata_probe_only_no_reuse_clearance",
    "Natural Gas Intelligence": "rights_review_pending",
    "RBN Energy": "metadata_probe_only_no_reuse_clearance",
    "Hart Energy": "metadata_probe_only_no_reuse_clearance",
    "gCaptain": "now_active_daily_do_not_reprobe",
    "Baird Maritime": "now_active_daily_do_not_reprobe",
    "EnergyNow": "metadata_probe_only_no_reuse_clearance",
    "EnergyNow Canada": "metadata_probe_only_no_reuse_clearance",
    "World Energy News": "metadata_probe_only_no_reuse_clearance",
    "LNG Industry RSS alternate": "metadata_probe_only_no_reuse_clearance",
    "Gas Processing & LNG": "metadata_probe_only_no_reuse_clearance",
    "Pipeline Journal": "metadata_probe_only_no_reuse_clearance",
    "Hellenic Shipping LNG": "metadata_probe_only_no_reuse_clearance",
    "LNG Global": "metadata_probe_only_no_reuse_clearance",
    "Energy Connects": "now_active_daily_do_not_reprobe",
    "Energy Voice": "metadata_probe_only_no_reuse_clearance",
    "Offshore Technology": "now_active_daily_do_not_reprobe",
    "Power Technology": "now_active_daily_do_not_reprobe",
    "pv magazine Global": "now_active_daily_do_not_reprobe",
    "Carbon Brief": "now_active_daily_do_not_reprobe",
    "CleanTechnica": "now_active_daily_do_not_reprobe",
    "Oil & Gas 360": "now_active_daily_do_not_reprobe",
    "Energy Capital & Power": "metadata_probe_only_no_reuse_clearance",
    "World Nuclear News": "now_active_daily_do_not_reprobe",
    "Data Center Dynamics (candidate)": "metadata_probe_only_not_licensed",
    "Maritime Executive (candidate)": "metadata_probe_only_not_licensed",
    "World Oil Latest News (candidate)": "rights_review_pending",
    "World Oil Haynesville (candidate)": "rights_review_pending",
    "World Oil LNG (candidate)": "rights_review_pending",
    "Canary Media Energy (candidate)": "rights_review_pending",
    "Renewable Energy World (candidate)": "now_active_daily_do_not_reprobe",
    "BSEE Offshore Agency News (candidate)": "unreachable_parked",
    "Offshore Energy News": "upstream_rate_limited_parked",
    "PJM Inside Lines": "reference_only_skip_probe",
    "PJM Inside Lines RSS2 alternate (probe only)": "reference_only_skip_probe",
    "PJM Inside Lines Atom alternate (probe only)": "reference_only_skip_probe",
    "ISO New England Newswire": "reference_only_skip_probe",
    "EIA What's New": "reference_only_skip_probe",
    "DOE HGEO Press Releases": "unparseable_reference_skip_probe",
    "DOE Resource Sustainability": "unparseable_reference_skip_probe",
    "FERC eForms RSS": "reference_only_skip_probe",
    # Publisher materials are copyrighted. These entries are for one-off
    # feed health examination ONLY and cannot be enabled for recurring
    # commercial publication/syndication without appropriate review.
    "World Oil Latest News (candidate)": "metadata_probe_only_not_licensed",
    "World Oil Haynesville (candidate)": "metadata_probe_only_not_licensed",
    "World Oil LNG (candidate)": "metadata_probe_only_not_licensed",
    "Canary Media Energy (candidate)": "metadata_probe_only_not_licensed",
    "Renewable Energy World (candidate)": "metadata_probe_only_not_licensed",
    "BSEE Offshore Agency News (candidate)": "public_agency_feed_probe_only",
    "LNG Prime": "blocked_direct_feed_pending_permission",
    "Energy Storage News": "blocked_direct_feed_pending_permission",
    "POWER Magazine": "rights_review_pending",
    "Power Engineering": "rights_review_pending",
    "LNG Industry": "rights_review_pending",
}
SIZE_LIMIT = min(MAX_BYTES, 1_500_000)
SOURCE_TIMEOUT = 12


def fetch(url: str) -> tuple[bytes, int]:
    request = Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "application/rss+xml,application/atom+xml,text/xml,application/xml",
    })
    with urlopen(request, timeout=SOURCE_TIMEOUT) as response:
        data = response.read(SIZE_LIMIT + 1)
        if len(data) > SIZE_LIMIT:
            raise ValueError("Candidate RSS exceeds 1.5 MB safety limit")
        return data, response.status


def measure(candidates=CANDIDATES, *, now=None, fetcher=None) -> dict:
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("Probe clock must be timezone-aware")
    fetcher = fetcher or fetch
    results = []
    for name, url in candidates:
        started = time.monotonic()
        row = {"name": name, "url": url, "status": "degraded",
               "proposed_sector": (
                   "Power & Electricity" if name == "ISO New England Newswire"
                   else "Natural Gas / Oil & Energy" if name == "USGS National News Releases"
                   else "Cross-sector" if name == "EIA What's New" else None),
               "rights_status": PROBE_RIGHTS_STATUS.get(name, "not_assessed_by_probe"),
               "fresh_links_24h": 0,
               "fresh_links_48h": 0, "high_signal_48h": 0, "error": None}
        if row["rights_status"] in (
            "blocked_direct_feed_pending_permission", "rights_review_pending",
            "now_active_daily_do_not_reprobe", "unreachable_parked",
            "upstream_rate_limited_parked", "reference_only_skip_probe",
            "unparseable_reference_skip_probe"
        ):
            row["status"] = "skipped_rights_review"
            row["error"] = "No automated request made; rights not cleared for recurrent polling"
            row["duration_ms"] = 0
            results.append(row)
            continue
        try:
            payload, status = fetcher(url)
            row["http_status"] = status
            row["response_bytes"] = len(payload)
            row["response_sha256_12"] = hashlib.sha256(payload).hexdigest()[:12]
            if not 200 <= status < 300:
                raise ValueError(f"Publisher RSS returned HTTP {status}")
            items, rejected, count = parse_feed(payload, name, now, 48)
            distinct = {}
            for story in items:
                # The same generic item URL repeated 500 times is ONE link, not 500.
                prior = distinct.get(story["url"])
                if prior is None or story["published_utc"] > prior["published_utc"]:
                    distinct[story["url"]] = story
            unique = list(distinct.values())
            generic_only = count > 0 and rejected.get("homepage_link", 0) / count >= 0.8
            row.update(
                status="ok",
                http_status=status,
                rss_item_count=count,
                newest_feed_published_utc=feed_newest_published(payload),
                raw_window_entries_48h=len(items),
                fresh_links_48h=len(unique),
                fresh_links_24h=sum(datetime.fromisoformat(x["published_utc"]) >= now - timedelta(hours=24) for x in unique),
                high_signal_48h=sum(bool(x["editorial_candidate"]) for x in unique),
                duplicate_article_urls=len(items) - len(unique),
                link_quality="homepage_only" if generic_only else "actionable_links" if unique else "no_recent_items",
                rejected=rejected,
                sample_headlines=[{"title": x["title"], "url": x["url"]} for x in unique[:3]],
            )
        except Exception as exc:
            row["error"] = f"{type(exc).__name__}: {str(exc)[:160]}"
            if type(exc).__name__ == "ParseError":
                row["xml_parse_failure"] = True
                row["link_quality"] = "invalid_xml_not_connected"
        row["duration_ms"] = round((time.monotonic() - started) * 1000)
        results.append(row)
    return {
        "run_utc": now.isoformat(),
        "status": "ok" if any(x["status"]=="ok" for x in results) else "degraded",
        "feeds_checked": len(results),
        "feeds_connected": sum(x["status"]=="ok" for x in results),
        "feeds_with_recent_actionable_links": sum(x.get("link_quality")=="actionable_links" for x in results),
        "generic_homepage_only_feeds": sum(x.get("link_quality")=="homepage_only" for x in results),
        "fresh_links_24h": sum(x["fresh_links_24h"] for x in results),
        "high_signal_48h": sum(x["high_signal_48h"] for x in results),
        "sources": results,
        "note": "Deduplicated actionable URLs, NOT raw feed-entry counts. Publisher timestamps and reuse rights unverified.",
    }


def write_report(data: dict, output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    (output/"source_probe.json").write_text(json.dumps(data, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    lines = [
        "# EnergyBrew energy specialist RSS — connection and volume pilot", "",
        f"Probe UTC: {data['run_utc']}",
        f"Connected: **{data['feeds_connected']}/{data['feeds_checked']}**",
        f"Feeds with unique actionable URLs in the last 48h: **{data['feeds_with_recent_actionable_links']}**",
        f"Feeds pointing predominantly to a generic homepage: **{data['generic_homepage_only_feeds']}**",
        f"Fresh source-linked records in last 24h: **{data['fresh_links_24h']}**",
        "", "| Source | Connection | Link quality | Usage review | Unique 24h links | Unique 48h links | High-signal 48h | Error |",
        "|---|---|---|---|---:|---:|---:|---|",
    ]
    for x in data["sources"]:
        error = (x.get("error") or "").replace("|","/")
        lines.append(f"| {x['name']} | {x['status']} | {x.get('link_quality', 'not_checked')} | {x['rights_status']} | {x['fresh_links_24h']} | {x['fresh_links_48h']} | {x['high_signal_48h']} | {error} |")
    lines += ["", "Freshness is based on publisher RSS timestamps, not independent confirmation.",
              "A successful HTTP/RSS connection is not evidence of unique actionable story URLs.",
              "A successful endpoint probe does NOT authorize adding a source to commercial production collection.",
              "Blocked/review-pending candidates require source-specific legal and contractual evaluation before direct automated polling."]
    (output/"source_probe.md").write_text("\n".join(lines)+"\n",encoding="utf-8")


def main(argv=None) -> int:
    p=argparse.ArgumentParser()
    p.add_argument("--output", type=Path, default=Path("output/source_probe"))
    args=p.parse_args(argv)
    data=measure()
    write_report(data,args.output)
    print(json.dumps({k:v for k,v in data.items() if k!="sources"},indent=2))
    # Per-source health is operationally useful in live CI logs. Never log
    # publisher body content, headlines, credentials or copied RSS payloads.
    for row in data["sources"]:
        print(json.dumps({
            "source_probe":row["name"], "status":row["status"],
            "unique_fresh_urls_24h":row["fresh_links_24h"],
            "rss_item_count":row.get("rss_item_count"),
            "response_bytes":row.get("response_bytes"),
            "response_sha256_12":row.get("response_sha256_12"),
            "error":row.get("error"),
            "rights_status":row["rights_status"],
        }))
    return 0 if data["status"]=="ok" else 2


if __name__=="__main__":
    raise SystemExit(main())
