"""Safely hand off original-authority events to morning editorial research.

This packet is a separate review lane, never an independent publisher story.
Every selected event must have a known first-local-observation time at/before
the news cutoff; a post-cutoff source report can never backfill that edition.
"""
from __future__ import annotations
import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from morning_readiness import DEFAULT_ZONE, local_schedule
from research_desk import as_time
from source_catalog import CRITICAL_OFFICIAL_EVENT_SOURCES

AUTHORIZED_NAMES={name for name,_ in CRITICAL_OFFICIAL_EVENT_SOURCES}
LIMIT=20


def handoff(report, *, now=None, edition_date=None, zone=DEFAULT_ZONE,
            preflight=False):
    now=now or datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("Cutoff handoff requires timezone-aware time")
    now=now.astimezone(timezone.utc)
    day=edition_date or now.astimezone(ZoneInfo(zone)).date()
    schedule=local_schedule(day,zone)
    scheduled_cutoff=as_time(schedule["news_cutoff_utc"])
    if not preflight and now<scheduled_cutoff:
        raise ValueError("Final authority watch cannot freeze before 06:30 Central")
    cutoff=min(scheduled_cutoff,now) if preflight else scheduled_cutoff
    summary={
        "edition_date":schedule["edition_date"],
        "news_cutoff_utc":cutoff.isoformat(),
        "run_mode":"preflight" if preflight else "final",
        "lane":"critical_primary_authority_review_only",
        "independent_journalism":False,
        "fact_checked":False,"publication_approved":False,
        "newsletter_eligible":0,
        "items":[],"excluded_reason_counts":{},
    }
    if not isinstance(report,dict) or not isinstance(report.get("review_candidates_48h"),list):
        summary.update(status="missing_original_authority_source_report",
                       warning="No verified official event report; not proof no official announcements occurred")
        return summary
    observed_scan=as_time(report.get("as_of_utc"))
    if not observed_scan:
        summary.update(status="unknown_official_scan_time",
                       warning="Cannot establish whether official scan was available before the cutoff")
        return summary
    if observed_scan>cutoff:
        summary.update(status="official_scan_completed_after_cutoff",
                       warning="No post-cutoff official-source report may backfill this edition")
        return summary
    scan_age=(cutoff-observed_scan).total_seconds()/3600
    summary["source_scan_completed_utc"]=observed_scan.isoformat()
    summary["source_scan_age_hours"]=round(scan_age,1)
    summary["source_connection_count"]=report.get("sources_connected")
    summary["source_configured_count"]=report.get("sources_configured")
    excluded={}
    items={}
    for raw in report["review_candidates_48h"]:
        if not isinstance(raw,dict):
            excluded["invalid_record"]=excluded.get("invalid_record",0)+1
            continue
        published=as_time(raw.get("official_publication_date_or_time_utc"))
        first=as_time(raw.get("first_collector_observed_utc"))
        url=raw.get("url")
        if raw.get("source") not in AUTHORIZED_NAMES or not isinstance(url,str) or not url.startswith(("https://","http://")):
            excluded["unrecognized_original_source"]=excluded.get("unrecognized_original_source",0)+1
            continue
        if not first or first>cutoff:
            excluded["unknown_or_late_first_observation"]=excluded.get("unknown_or_late_first_observation",0)+1
            continue
        if not published or not cutoff-timedelta(hours=48)<=published<=cutoff:
            excluded["publication_outside_cutoff_window"]=excluded.get("publication_outside_cutoff_window",0)+1
            continue
        if raw.get("date_precision") not in ("timestamp","day"):
            excluded["unverified_publication_basis"]=excluded.get("unverified_publication_basis",0)+1
            continue
        original={
            "title":str(raw.get("title",""))[:300],
            "url":url,"source":raw["source"],
            "relevant_sectors":[x for x in (raw.get("relevant_sectors") or [])
                if x in ("Natural Gas","LNG","Power & Electricity","Oil & Energy",
                         "Infrastructure & Investment","Geopolitics")],
            "published_utc":published.isoformat(),
            "date_precision":raw["date_precision"],
            "first_collector_observed_utc":first.isoformat(),
            "original_authority_review_only":True,
            "publisher_fact_verified":False,
            "publication_approved":False,
        }
        items.setdefault(url,original)
    summary["items"]=sorted(items.values(),
       key=lambda r:(r["published_utc"],r["url"]),reverse=True)[:LIMIT]
    summary["excluded_reason_counts"]=excluded
    summary["status"]=("stale_original_authority_source_watch" if scan_age>18 or
                       report.get("status")!="research_only_unapproved"
                       else "source_review_available_not_editorial")
    summary["warning"]=("Source has aged beyond 18h or reported an outage; do not assume completeness"
                        if summary["status"]=="stale_original_authority_source_watch"
                        else "Source metadata only; an original agency statement is not independent corroboration or approved news")
    return summary


def main(argv=None):
    p=argparse.ArgumentParser()
    p.add_argument("--events",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--preflight",action="store_true")
    p.add_argument("--edition-date")
    p.add_argument("--zone",default=DEFAULT_ZONE)
    args=p.parse_args(argv)
    report=(json.loads(args.events.read_text(encoding="utf-8"))
            if args.events.exists() else None)
    result=handoff(report,edition_date=args.edition_date,zone=args.zone,
                   preflight=args.preflight)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",
                           encoding="utf-8")
    print(json.dumps({"status":result["status"],
                      "review_links":len(result["items"]),
                      "cutoff":result["news_cutoff_utc"],
                      "newsletter_eligible":0}))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
