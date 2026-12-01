"""Strict proof-of-readiness gate for EnergyBrew's news engine.

A healthy HTTP response is NEVER proof that an editorial news service is
complete. This gate stays BLOCKED until sufficient independent reporting,
multi-day pre-morning reliability, provenance and rights processes are proven.

No action in this script publishes, emails, licenses, or approves a story.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timedelta, timezone, time as tod
from pathlib import Path
from zoneinfo import ZoneInfo

from source_catalog import DAILY_SOURCES, SECTOR_SOURCE_PLAN
from event_dedup import same_event

MIN_STABLE_DAYS = 5
MIN_STABLE_RUNS = 10
MIN_MATCHED_HANDOFF_DAYS = 5
MIN_PUBLISHERS_PER_BEAT = 2
MIN_HEADLINES_PER_BEAT = 2
MAX_AGE_HOURS = 12
MAX_SINGLE_DOMAIN_SHARE = 0.50
ZONE = ZoneInfo("America/Chicago")


def stamp(v):
    if not isinstance(v,str):
        return None
    try:
        x=datetime.fromisoformat(v.replace("Z","+00:00"))
        return x.astimezone(timezone.utc) if x.tzinfo else None
    except ValueError:
        return None


def check(checks,code,passed,observed,required,reason):
    checks.append({
        "id":code,"pass":bool(passed),"observed":observed,
        "required":required,"failure_reason":None if passed else reason,
    })


def evaluate(rss_state,latest_scan,coverage,agents,google,handoffs=None,*,now=None,
             quality_tests_passed=False):
    now=now or datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("Readiness requires timezone-aware clock")
    now=now.astimezone(timezone.utc)
    checks=[]
    n=len(DAILY_SOURCES)
    scan_time=stamp(latest_scan.get("completed_utc"))
    scan_age=(now-scan_time).total_seconds()/3600 if scan_time else None
    connected=latest_scan.get("feeds_connected",0)
    configured=latest_scan.get("feeds_checked",0)
    check(checks,"live_ingestion",
          configured==n and connected>=int(n*.95+0.999) and
          latest_scan.get("scan_state")=="healthy" and
          scan_age is not None and 0<=scan_age<=MAX_AGE_HOURS,
          {"connected":connected,"configured":configured,
           "expected":n,"age_hours":round(scan_age,2) if scan_age is not None else None,
           "scan_state":latest_scan.get("scan_state")},
          f"{n} healthy feeds and scan age <= {MAX_AGE_HOURS} hours",
          "Source HTTP connectivity, parser success or freshness not proven.")

    runs=[]
    for row in rss_state.get("runs",[]):
        if not isinstance(row,dict):
            continue
        completed=stamp(row.get("completed_utc"))
        if not completed or completed>now or completed<now-timedelta(days=7):
            continue
        if (row.get("feeds_checked")==n and
            row.get("feeds_connected")==n and
            row.get("scan_state")=="healthy"):
            runs.append(completed)
    days={x.astimezone(ZONE).date().isoformat() for x in runs}
    # Morning reliability is measured by ACTUAL source completion in the
    # collection window, not a 04:00 source scan or a 06:30 late finish.
    morning_days={x.astimezone(ZONE).date().isoformat() for x in runs
                  if tod(5,5) <= x.astimezone(ZONE).time().replace(tzinfo=None) < tod(6,30)}
    enough=(len(runs)>=MIN_STABLE_RUNS and
            len(days)>=MIN_STABLE_DAYS and len(morning_days)>=MIN_STABLE_DAYS)
    check(checks,"seven_day_operating_pilot",enough,
          {"good_runs":len(runs),"distinct_days":len(days),
           "before_0630_CT_days":len(morning_days)},
          f"{MIN_STABLE_RUNS} successful scans across {MIN_STABLE_DAYS} days, including {MIN_STABLE_DAYS} distinct pre-06:30 Central scan days",
          "New live source configuration has not passed a multi-day before-office-hours reliability pilot.")

    # Source connectivity alone is not end-to-end reliability. Credit only
    # original-metadata research handoffs that were FINISHED by 06:50 Chicago
    # on five distinct dates; never count backfilled synthetic/source-only runs.
    receipts=(handoffs or {}).get("receipts",[]) if isinstance(handoffs,dict) else []
    valid_handoffs=[]
    invalid_handoffs=0
    if not isinstance(receipts,list) or (handoffs and handoffs.get("schema_version") != 1):
        receipts=[]
        invalid_handoffs=1
    seen_scans=set()
    for receipt in receipts:
        if not isinstance(receipt,dict):
            invalid_handoffs+=1
            continue
        start=stamp(receipt.get("scan_completed_utc"))
        end=stamp(receipt.get("handoff_completed_utc"))
        if not start or not end or not now-timedelta(days=7)<=start<=end<=now:
            invalid_handoffs+=1
            continue
        start_local=start.astimezone(ZONE)
        end_local=end.astimezone(ZONE)
        if not (receipt.get("status")=="valid_scan_and_research_handoff"
                and tod(5,5)<=start_local.time().replace(tzinfo=None)<tod(6,30)
                and tod(5,5)<=end_local.time().replace(tzinfo=None)<tod(6,50)
                and start_local.date()==end_local.date()
                and receipt.get("chicago_local_date")==start_local.date().isoformat()
                and (end-start)<=timedelta(minutes=25)
                and receipt.get("source_publisher_feeds_checked")==n
                and receipt.get("source_publisher_feeds_connected",0)>=int(n*.8+.999)
                and receipt.get("selected_research_leads",0)>0
                and receipt.get("publication_approved") is False
                and receipt.get("newsletter_sent") is False
                and receipt.get("website_deployment_verified") is False
                and all(isinstance(receipt.get(k),str) and len(receipt[k])==64
                        for k in ("articles_snapshot_sha256","desk_snapshot_sha256",
                                  "coverage_snapshot_sha256"))
                and receipt["scan_completed_utc"] not in seen_scans):
            invalid_handoffs+=1
            continue
        seen_scans.add(receipt["scan_completed_utc"])
        valid_handoffs.append(receipt)
    distinct_handoff_days={r["chicago_local_date"] for r in valid_handoffs}
    handoff_proven=(len(distinct_handoff_days)>=MIN_MATCHED_HANDOFF_DAYS
                    and len(valid_handoffs)>=MIN_MATCHED_HANDOFF_DAYS
                    and invalid_handoffs==0)
    check(checks,"five_day_source_to_research_handoff",handoff_proven,
          {"validated_handoffs":len(valid_handoffs),
           "distinct_chicago_mornings":len(distinct_handoff_days),
           "invalid_or_conflicting_receipts":invalid_handoffs},
          f">= {MIN_MATCHED_HANDOFF_DAYS} distinct Chicago mornings with original RSS, source diversity and research handoff before 06:50, supported by 3 source-derived snapshot hashes",
          "Actual matched publisher-to-research morning handoffs are not yet proven across five distinct days. A collector HTTP success alone does not count.")

    cov_time=stamp(coverage.get("generated_utc"))
    fresh_cov=bool(scan_time and cov_time and
                   abs((scan_time-cov_time).total_seconds())<=3600)
    statuses={}
    for beat in SECTOR_SOURCE_PLAN:
        info=(coverage.get("beat_health") or {}).get(beat) or {}
        publishers=info.get("independent_editorial_publisher_count",0)
        independent_domains=info.get("independent_editorial_domain_count",0)
        distinct_events=info.get("distinct_editorial_events_24h",0)
        reposts=info.get("likely_republished_editorial_links_24h",0)
        count=info.get("publisher_dated_leads_24h",0)
        statuses[beat]={
            "qualified_links":count,"distinct_editorial_outlets":publishers,
            "distinct_independent_domains":independent_domains,
            "distinct_editorial_events":distinct_events,
            "possible_reposts":reposts,
            "status":info.get("status","missing"),
        }
        check(checks,"sector_"+beat.lower().replace(" ","_").replace("&","and"),
              fresh_cov and publishers>=MIN_PUBLISHERS_PER_BEAT and
              independent_domains>=MIN_PUBLISHERS_PER_BEAT and
              distinct_events>=MIN_HEADLINES_PER_BEAT and
              count>=MIN_HEADLINES_PER_BEAT and
              info.get("status")=="publisher_diverse_research_only",
              statuses[beat],
              f">= {MIN_PUBLISHERS_PER_BEAT} independent publisher domains, >= {MIN_HEADLINES_PER_BEAT} distinct publisher-dated editorial events within 24h",
              "Distinct direct newsroom sources and events are unproven; syndicated repeats and index-only leads do not count.")
    check(checks,"coverage_snapshot_matches_scan",fresh_cov,
          {"source_scan_utc":latest_scan.get("completed_utc"),
           "coverage_utc":coverage.get("generated_utc")},
          "Coverage report from same validated source scan",
          "Publisher diversity evidence belongs to another or unknown scan.")

    google_time=stamp(google.get("completed_utc"))
    google_age=(now-google_time).total_seconds()/3600 if google_time else None
    google_ok=(google.get("feeds_connected")==len(SECTOR_SOURCE_PLAN) and
               google.get("status")=="source_research_only" and
               google.get("newsletter_eligible")==0 and
               google_age is not None and 0<=google_age<=MAX_AGE_HOURS)
    check(checks,"independent_index_blindspot_watch",google_ok,
          {"sector_queries_connected":google.get("feeds_connected"),
           "age_hours":round(google_age,2) if google_age is not None else None,
           "index_only":google.get("newsletter_eligible")==0},
          "Six recent, index-only secondary discovery queries; no editorial promotion",
          "Cannot establish broad secondary energy-headline discovery beyond subscribed RSS.")
    urls=[]
    selected=(agents.get("edition_research_candidates") or [])
    valid_agents=(agents.get("status")=="six_field_research_not_publishable"
                  and isinstance(selected,list) and
                  agents.get("publication_approved") is False
                  and agents.get("fact_checked") is False
                  and all(isinstance(row,dict) and
                          row.get("publisher_time_verified") is True and
                          row.get("origin")=="official_rss" and
                          isinstance(row.get("url"),str)
                          for row in selected))
    for row in selected:
        if isinstance(row,dict) and isinstance(row.get("url"),str):
            urls.append(row["url"])
    unique=len(urls)==len(set(urls))
    max_share=(max(Counter(x.get("domain") for x in selected
                           if isinstance(x,dict)).values())/len(selected)
               if selected else 0)
    duplicate_events=0
    for i,row in enumerate(selected):
        if not isinstance(row,dict):
            continue
        duplicate_events+=sum(bool(same_event(row,earlier))
                              for earlier in selected[:i] if isinstance(earlier,dict))
    check(checks,"multi_source_research_shortlist",
          valid_agents and unique and duplicate_events==0 and
          0<len(selected)<=18 and max_share<=MAX_SINGLE_DOMAIN_SHARE,
          {"selected":len(selected),"unique_urls":len(set(urls)),
           "same_event_pairs":duplicate_events,
           "largest_domain_share":round(max_share,3)},
          f"One event once, no more than {MAX_SINGLE_DOMAIN_SHARE:.0%} from one domain, publisher-dated only",
          "Unproven source provenance, duplicate event, or dominant publisher in editorial research shortlist.")
    check(checks,"real_headline_regression_tests",quality_tests_passed,
          {"tests_run_and_passed_in_this_collector_job":bool(quality_tests_passed)},
          "Real-headline and negative-control classification tests passed this run",
          "Gold real-headline corpus has not been exercised in this ingestion run.")

    technical_ok=all(x["pass"] for x in checks)
    # The user explicitly locked development to sourcing/logic. Even after
    # technical checks turn green, permissions, fact checking and explicit user
    # sign-off are separate non-automatable gates.
    launch_checks={
        "commercial_source_reuse_review_completed":False,
        "source_facts_independently_verified":False,
        "editorial_approval_obtained":False,
        "user_authorized_new_development_scope":False,
    }
    return {
        "as_of_utc":now.isoformat(),
        "status":"TECHNICAL_NEWS_ENGINE_PILOT_PASSED" if technical_ok
                  else "BLOCKED_NEWS_ENGINE_NOT_PROVEN",
        "technical_gate_passed":technical_ok,
        "remaining_blocker_count":sum(not x["pass"] for x in checks),
        "technical_checks":checks,
        "sector_observation":statuses,
        "editorial_and_permissions_checks":launch_checks,
        "next_phase_unlocked":False,
        "newsletter_launch_ready":False,
        "emails_sent":0,
        "warning":"No amount of RSS search index volume overrides missing independent direct-source coverage, rights review, publication-time evidence, fact checking, or explicit user permission to change project scope.",
    }


def render(result,outdir):
    outdir=Path(outdir)
    outdir.mkdir(parents=True,exist_ok=True)
    (outdir/"readiness.json").write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    rows=[
        "# EnergyBrew news-engine release gate","",
        "**"+result["status"]+"** — no newsletter sent; no product-phase advancement.",
        "UTC evidence time: "+result["as_of_utc"],"",
        "| Validation | Result | Observed |",
        "|---|---|---|"]
    for c in result["technical_checks"]:
        rows.append("| "+c["id"].replace("_"," ")+" | "+
                    ("PASS" if c["pass"] else "**BLOCKED**")+" | "+
                    json.dumps(c["observed"],ensure_ascii=False).replace("|","/")[:170]+" |")
    rows+=["","## Current gaps"]
    for x in result["technical_checks"]:
        if not x["pass"]:
            rows.append("- "+x["id"]+": "+x["failure_reason"])
    rows+=["","**Always require independent verification of facts, publisher rights review, editorial approval and explicit user authorization to change scope.**",
           "Google index links cannot fill publisher-diversity requirements."]
    (outdir/"readiness.md").write_text("\n".join(rows)+"\n",encoding="utf-8")


def main(argv=None):
    p=argparse.ArgumentParser()
    p.add_argument("--rss",type=Path,required=True)
    p.add_argument("--scan",type=Path,required=True)
    p.add_argument("--coverage",type=Path,required=True)
    p.add_argument("--agents",type=Path,required=True)
    p.add_argument("--google",type=Path,required=True)
    p.add_argument("--handoffs",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--quality-tests-passed",action="store_true")
    args=p.parse_args(argv)
    def load(path):
        if not path.exists():
            return {}
        obj=json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(obj,dict):
            raise ValueError("Expected JSON object for "+str(path))
        return obj
    result=evaluate(load(args.rss),load(args.scan),load(args.coverage),
                    load(args.agents),load(args.google),
                    load(args.handoffs) if args.handoffs else {},
                    quality_tests_passed=args.quality_tests_passed)
    render(result,args.output)
    print(json.dumps({"status":result["status"],
                      "technical_blockers":result["remaining_blocker_count"],
                      "next_phase_unlocked":False,
                      "newsletter_launch_ready":False}))
    return 0  # An honest coverage failure is a BLOCKER report, not an outage.


if __name__=="__main__":
    raise SystemExit(main())
