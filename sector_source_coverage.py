"""Six-sector DAILY publisher source gap audit (not a count of global events).

Independent of RSS HTTP connectivity. Reports publisher-dated, collector-seen
and headline-only research candidates; never promotes index-only, date-only,
retired, data-product or unverified company announcements to daily news.
"""
from __future__ import annotations
import argparse
import json
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from source_catalog import (DAILY_SOURCES, REFERENCE_SOURCES, PARKED_SOURCES,
                            SOURCE_CANDIDATES, SECTOR_SOURCE_PLAN,
                            SECTOR_MIN_INDEPENDENT_PUBLISHERS,
                            INDEPENDENT_EDITORIAL_PUBLISHERS)

from sector_taxonomy import secondary_themes
from event_dedup import same_event
from editorial import normalized_event_title


def utc(value):
    if not isinstance(value,str):
        return None
    try:
        val=datetime.fromisoformat(value.replace("Z","+00:00"))
        return val.astimezone(timezone.utc) if val.tzinfo else None
    except ValueError:
        return None


def sector_labels(row):
    return secondary_themes(row.get("title",""), row.get("category"))


def distinct_editorial_events(rows):
    """Conservatively group likely same events within one 24-hour beat.

    Multiple publisher URLs of the same announcement are review leads, not
    evidence of two different market developments or two corroborated facts.
    This uses source-supplied publication times, never discovery index times.
    """
    events = []
    repeats = 0
    for row in sorted(rows, key=lambda r: r["published_utc"]):
        comparison = {
            "url": row["url"],
            "title": row["title"],
            "observed_time_utc": row["published_utc"],
        }
        exact_title = normalized_event_title(row["title"])
        duplicate = any(
            (exact_title and exact_title == normalized_event_title(old["title"]))
            or same_event(comparison, old)
            for old in events
        )
        if duplicate:
            repeats += 1
        else:
            events.append(comparison)
    return len(events), repeats


def audit(state, scan, *, now=None):
    now=now or utc(scan.get("completed_utc")) or utc(scan.get("run_utc"))
    if not isinstance(now,datetime) or now.utcoffset() is None:
        raise ValueError("Need aware real scan cutoff")
    now=now.astimezone(timezone.utc)
    horizon=now-timedelta(hours=24)
    allowed=set(dict(DAILY_SOURCES))
    per_beat={beat:[] for beat in SECTOR_SOURCE_PLAN}
    bad=Counter()
    sources={}
    for row in scan.get("sources",[]):
        if row.get("source") not in allowed:
            continue
        stamp=utc(row.get("newest_feed_published_utc"))
        sources[row["source"]]={
            "connected":row.get("connected") is True,
            "last_http_status":row.get("http_status") or row.get("last_http_status"),
            "newest_publisher_item_utc":row.get("newest_feed_published_utc"),
            "published_within_48h":bool(stamp and horizon-timedelta(hours=24)<=stamp<=now),
            "feed_links_48h":row.get("fresh",0),
            "eligible_editorial_feed_entries_48h":row.get("relevant",0),
            "error":row.get("error"),
        }
    seen=set()
    for row in state.get("articles",[]):
        if not isinstance(row,dict):
            continue
        source=row.get("source")
        if source not in allowed:
            bad["not_daily_source"]+=1
            continue
        if row.get("source_role") in (
            "official_data_product_notification", "reference_only_not_daily"):
            bad["noneditorial_source_role"]+=1
            continue
        if row.get("published_precision","timestamp")!="timestamp" or row.get("editorial_candidate") is not True:
            bad["not_eligible_timestamped_editorial"]+=1
            continue
        published=utc(row.get("published_utc"))
        first=utc(row.get("first_collector_observed_utc") or row.get("first_collected_utc"))
        if not published or not horizon<=published<=now:
            bad["outside_pubdate_window"]+=1
            continue
        if first is None or first>now:
            bad["not_proven_observed_before_cutoff"]+=1
            continue
        url=row.get("url")
        if not isinstance(url,str) or not url.startswith("https://") and not url.startswith("http://"):
            bad["invalid_link"]+=1
            continue
        if url in seen:
            bad["duplicate_url"]+=1
            continue
        seen.add(url)
        safe={
            "title":row.get("title","")[:300],
            "url":url,"source":source,
            "domain":urlsplit(url).hostname or "",
            "published_utc":published.isoformat(),
            "category":row.get("category"),
            "original_collector_observation_utc":first.isoformat(),
            "source_facts_verified":False,"editorial_approved":False,
        }
        for beat in sector_labels(row):
            per_beat[beat].append(safe)
    beats={}
    for beat in SECTOR_SOURCE_PLAN:
        rows=per_beat[beat]
        pub=sorted({r["source"] for r in rows})
        editorial=sorted(set(pub) & INDEPENDENT_EDITORIAL_PUBLISHERS)
        primary_agency=sorted(set(pub)-INDEPENDENT_EDITORIAL_PUBLISHERS)
        domain=sorted({r["domain"] for r in rows})
        independent_rows=[r for r in rows if r["source"] in INDEPENDENT_EDITORIAL_PUBLISHERS]
        event_count, mirrored_links=distinct_editorial_events(independent_rows)
        # Two purported publishers on the same destination domain do not
        # demonstrate two distinct newsroom sources.
        independent_domains=sorted({(r["domain"] or "").removeprefix("www.")
                                    for r in independent_rows if r["domain"]})
        state_code=("no_recent_qualified_direct_story" if not rows else
                    "agency_only_no_independent_journalism" if not editorial else
                    "single_publisher_dependency" if len(editorial)<SECTOR_MIN_INDEPENDENT_PUBLISHERS
                    else "single_domain_syndication_dependency" if len(independent_domains)<SECTOR_MIN_INDEPENDENT_PUBLISHERS
                    else "insufficient_distinct_editorial_events" if event_count<2
                    else "publisher_diverse_research_only")
        beats[beat]={
            "status":state_code,
            "publisher_dated_leads_24h":len(rows),
            "observed_source_count":len(pub),
            "observed_sources":pub,
            "independent_editorial_publisher_count":len(editorial),
            "independent_editorial_publishers":editorial,
            "independent_editorial_domain_count":len(independent_domains),
            "independent_editorial_domains":independent_domains,
            "distinct_editorial_events_24h":event_count,
            "likely_republished_editorial_links_24h":mirrored_links,
            "official_primary_source_count":len(primary_agency),
            "official_primary_sources":primary_agency,
            "distinct_domains":domain,
            "configured_daily_source_targets":list(SECTOR_SOURCE_PLAN[beat]),
            "missing_target_sources":sorted(set(SECTOR_SOURCE_PLAN[beat])-set(pub)),
            "candidate_links":sorted(rows,key=lambda x:x["published_utc"],reverse=True)[:10],
            "coverage_proven":False,
        }
    return {
        "generated_utc":now.isoformat(),
        "status":"insufficient_for_six_field_daily_brief" if any(
            r["status"]!="publisher_diverse_research_only" for r in beats.values()
        ) else "diverse_research_inputs_not_fact_checked",
        "feed_connection_successes":sum(x["connected"] for x in sources.values()),
        "daily_feeds_configured":len(DAILY_SOURCES),
        "weekly_reference_feeds":len(REFERENCE_SOURCES),
        "parked_rate_limited_feeds":list(PARKED_SOURCES),
        "staged_source_candidates":list(SOURCE_CANDIDATES),
        "source_health":sources,
        "beat_health":beats,
        "beat_gaps":{beat:val["status"] for beat,val in beats.items()
                     if val["status"]!="publisher_diverse_research_only"},
        "excluded_reason_counts":dict(bad),
        "independently_verified_source_facts":0,
        "newsletter_sent":False,
        "note":"Daily publisher-date leads are research only. Official context, notices, index-only links and parked feeds do NOT count as independent daily journalism.",
    }


def report(result, output):
    output=Path(output)
    output.mkdir(parents=True,exist_ok=True)
    (output/"sector_source_coverage.json").write_text(
        json.dumps(result,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    lines=["# EnergyBrew six-field source diversity audit","",
           "As of "+result["generated_utc"]+" (UTC). Research only; no editorial approval.",
           "**"+result["status"]+"**","",
           "Daily feeds: "+str(result["daily_feeds_configured"]) +
           "; reference-only: "+str(result["weekly_reference_feeds"]) +
           "; parked rate-limited: "+str(len(result["parked_rate_limited_feeds"])),"",
           "| Beat | Qualified links/24h | Original sources | Independent editorial publishers | Distinct editorial events | Possible reposts | Gate |",
           "|---|---:|---:|---:|---:|---:|---|"]
    for beat,v in result["beat_health"].items():
        lines.append(f"| {beat} | {v['publisher_dated_leads_24h']} | {v['observed_source_count']} | {v['independent_editorial_publisher_count']} | {v['distinct_editorial_events_24h']} | {v['likely_republished_editorial_links_24h']} | {v['status']} |")
    lines+=["","Qualified feeds are **not proof of complete coverage**. The gate counts independent editorial newsrooms separately from agency/official-primary sources and HTTP connectivity. EIA agency releases cannot act as a second independent newsroom.",
            "Routine EIA data product notifications, slow reference feeds, GDELT index-only finds and company claims are excluded.",
            "A sector with zero qualifying links is an OBSERVED GAP, not proof that no major news occurred.",
            "", "## Publisher RSS health", "",
            "| Feed | Connected | Eligible entries/48h | Latest publisher item |",
            "|---|---|---:|---|"]
    for source,data in result["source_health"].items():
        lines.append(f"| {source} | {data['connected']} | {data['eligible_editorial_feed_entries_48h']} | {data['newest_publisher_item_utc'] or 'unavailable'} |")
    (output/"sector_source_coverage.md").write_text("\n".join(lines)+"\n",encoding="utf-8")


def main(argv=None):
    p=argparse.ArgumentParser()
    p.add_argument("--rss",type=Path,default=Path("state/articles.json"))
    p.add_argument("--scan",type=Path,default=Path("output/collector/latest.json"))
    p.add_argument("--output",type=Path,default=Path("output/sector_coverage"))
    args=p.parse_args(argv)
    state=json.loads(args.rss.read_text(encoding="utf-8"))
    scan=json.loads(args.scan.read_text(encoding="utf-8"))
    result=audit(state,scan)
    report(result,args.output)
    print(json.dumps({"status":result["status"],
                      "beat_gaps":result["beat_gaps"],
                      "daily_feeds":result["daily_feeds_configured"]},indent=2))
    return 0 # Missing category coverage is reported, not papered over as test failure.


if __name__=="__main__":
    raise SystemExit(main())
