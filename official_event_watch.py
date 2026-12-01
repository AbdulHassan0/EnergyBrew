"""Daily critical-authority event watch for six official original sources.

A low-volume official feed can announce a material LNG/pipeline/power decision
without being suitable as a daily newsroom. Poll those official sources
separately from independent publishers and weekly long-tail agency archives.
No copyright article bodies, no paywalls, no newsletter approval or email.
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import collector
from editorial import evaluate, non_article_reason
from public_collector_guard import ensure_sources_public, validate_records
from rss_cooldown import skipped_feed_urls
from sector_taxonomy import secondary_themes
from source_catalog import CRITICAL_OFFICIAL_EVENT_SOURCES

ACTION = re.compile(
    r"\b(?:approv(?:e|es|ed|al)|licens(?:e|es|ed|ing)|"
    r"authoriz(?:e|es|ed|ation)|sanctions?|order|"
    r"emergency|disrupt(?:ed|ion|s)?|outage|"
    r"capacity (?:expansion|addition|approval)|"
    r"construction|final investment decision|"
    r"transmission (?:investment|project|approval)|"
    r"gas (?:pipeline|facility|terminal)|"
    r"export(?:s)? ban|curtail(?:s|ment)?|"
    r"reactor (?:restart|shutdown|license)|"
    r"grid reliability|oil (?:supply|sanctions))\b",re.I
)


def utc(s):
    if not isinstance(s,str):
        return None
    try:
        v=datetime.fromisoformat(s.replace("Z","+00:00"))
        return v.astimezone(timezone.utc) if v.tzinfo else None
    except ValueError:
        return None


def collect(state_path, output_dir, *, now=None, fetcher=None):
    now=now or datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("Official event watch needs aware UTC cutoff")
    now=now.astimezone(timezone.utc)
    state_path=Path(state_path)
    output_dir=Path(output_dir)
    state_path.parent.mkdir(parents=True,exist_ok=True)
    output_dir.mkdir(parents=True,exist_ok=True)
    previous=collector.SOURCES
    pool=None
    try:
        # This runs in its own Python process, isolated from daily RSS.
        collector.SOURCES=list(CRITICAL_OFFICIAL_EVENT_SOURCES)
        if fetcher is None:
            from rss_fetch_pool import concurrent_first_fetches
            pool,fetcher=concurrent_first_fetches(
                sources=CRITICAL_OFFICIAL_EVENT_SOURCES,
                fetcher=collector.fetch_feed,
                on_demand_urls=tuple(collector.SOURCE_FALLBACKS.values()),
                skip_urls=skipped_feed_urls(CRITICAL_OFFICIAL_EVENT_SOURCES,
                                            state_path,now))
        raw=collector.collect(
            state_path,output_dir/"raw_scan",hours=48,now=now,fetcher=fetcher,
            completion_clock=(lambda:datetime.now(timezone.utc)) if pool else None)
    finally:
        collector.SOURCES=previous
        if pool is not None:
            pool.shutdown(wait=True,cancel_futures=True)

    saved=json.loads(state_path.read_text(encoding="utf-8"))
    # The scan cutoff is when all fetches finished, not when they started:
    # first-local-observation is recorded at completion for live requests.
    as_of=utc(raw.get("completed_utc")) or now
    watched={name for name,_ in CRITICAL_OFFICIAL_EVENT_SOURCES}
    candidates=[]
    excluded={"old_or_future":0,"not_material_event":0,
              "no_original_publication_basis":0,"other":0}
    for item in saved["articles"]:
        if item.get("source") not in watched:
            excluded["other"]+=1
            continue
        # Fail closed for all official data: an issuer/regulator is a primary
        # source, not a second independent journalism publisher.
        item["editorial_candidate"]=False
        item["source_role"]="original_authority_event_review_only"
        item["editorial_status"]="human_critical_event_review_not_news"
        when=utc(item.get("published_utc"))
        if when is None or not as_of-timedelta(hours=48)<=when<=as_of:
            excluded["old_or_future"]+=1
            continue
        title=item.get("title","")
        if non_article_reason(title,item.get("url","")):
            excluded["not_material_event"]+=1
            continue
        q=evaluate(title)
        if not q["editorial_candidate"] or not ACTION.search(title):
            excluded["not_material_event"]+=1
            continue
        if item.get("published_precision") not in ("timestamp","day"):
            excluded["no_original_publication_basis"]+=1
            continue
        first=utc(item.get("first_collector_observed_utc")
                  or item.get("first_collected_utc"))
        if first is None or first>as_of:
            excluded["no_original_publication_basis"]+=1
            continue
        candidates.append({
            "title":title[:300],"url":item["url"],
            "source":item["source"],
            "original_primary_sector":q["category"],
            "relevant_sectors":secondary_themes(title,q["category"]),
            "official_publication_date_or_time_utc":when.isoformat(),
            "date_precision":item["published_precision"],
            "first_collector_observed_utc":first.isoformat(),
            "source_role":"primary_agency_or_operator_claim",
            "publisher_fact_verified":False,
            "publication_approved":False,
            "commercial_syndication_granted":False,
        })
    # The list is for explicit human fact check, not auto publication.
    candidates.sort(key=lambda r:(r["official_publication_date_or_time_utc"],
                                  r["url"]),reverse=True)
    temp=state_path.with_suffix(".event.tmp")
    temp.write_text(json.dumps(saved,ensure_ascii=False,indent=2)+"\n",
                    encoding="utf-8")
    temp.replace(state_path)
    validate_records(state_path,"articles")
    report={
        "generated_utc":raw.get("completed_utc") or now.isoformat(),
        "as_of_utc":as_of.isoformat(),
        "status":"source_failure_needs_attention" if raw["scan_state"]=="critical"
                 else "research_only_unapproved",
        "sources_configured":len(CRITICAL_OFFICIAL_EVENT_SOURCES),
        "sources_connected":raw["feeds_connected"],
        "not_independent_journalism":True,
        "newsletter_eligible":0,
        "review_candidates_48h":candidates[:30],
        "review_counts_by_sector":{
            beat:sum(beat in row["relevant_sectors"] for row in candidates)
            for beat in ("Natural Gas","LNG","Power & Electricity",
                         "Oil & Energy","Infrastructure & Investment",
                         "Geopolitics")
        },
        "excluded_reason_counts":excluded,
        "source_health":[{
            "source":x["source"],"connected":x["connected"],
            "newest_feed_published_utc":x.get("newest_feed_published_utc"),
            "http_status":x.get("http_status") or x.get("last_http_status"),
            "error":x.get("error"),
        } for x in raw["sources"]],
        "warning":"Agency RSS timestamps are publisher assertions; Federal Register dates have NO verified intraday time. No issuer/regulator record counts as independent reporting or newsletter approval.",
    }
    (output_dir/"official_events_latest.json").write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    md=["# EnergyBrew critical official authority watch","",
        "Research only. Official decisions do not substitute for independent reporting.","",
        "Sources connected: **"+str(report["sources_connected"])+"/"+
        str(report["sources_configured"])+"**",
        "Material official action leads (unverified): **"+
        str(len(candidates))+"**","","## Sector research overlap",""]
    for beat,count in report["review_counts_by_sector"].items():
        md.append("- "+beat+": "+str(count))
    md+=["","## Primary-source links awaiting fact check",""]
    for row in candidates[:20]:
        md.append("- ["+row["title"].replace("[","\\[").replace("]","\\]")+
                  "]("+row["url"].replace(")","%29")+") — "+
                  row["source"]+"; "+row["date_precision"])
    if not candidates:
        md.append("None qualified in the last 48h; this is not proof of no major event.")
    (output_dir/"official_events_latest.md").write_text(
        "\n".join(md)+"\n",encoding="utf-8")
    return report


def main(argv=None):
    p=argparse.ArgumentParser()
    p.add_argument("--state",type=Path,
                   default=Path("state/official_event_articles.json"))
    p.add_argument("--output",type=Path,default=Path("output/official_events"))
    args=p.parse_args(argv)
    ensure_sources_public()
    result=collect(args.state,args.output)
    print(json.dumps({k:v for k,v in result.items()
                      if k not in ("review_candidates_48h","source_health")},indent=2))
    return 2 if result["status"]=="source_failure_needs_attention" else 0


if __name__=="__main__":
    raise SystemExit(main())
