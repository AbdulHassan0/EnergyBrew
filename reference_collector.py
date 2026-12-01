"""Weekly context-feed collection isolated from daily news and subscriber delivery.

Publisher title/URL/date metadata only. Every reference item is flagged as
ineligible for the daily newsletter even if it has a valid publication date.
"""
from __future__ import annotations
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
import collector
from rss_cooldown import skipped_feed_urls
from public_collector_guard import ensure_sources_public, validate_records
from source_catalog import DAILY_SOURCES, REFERENCE_SOURCES


def run(state_path, out, *, now=None, fetcher=None):
    now=now or datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("Clock must be timezone-aware")
    state_path=Path(state_path)
    out=Path(out)
    state_path.parent.mkdir(parents=True,exist_ok=True)
    out.mkdir(parents=True,exist_ok=True)
    previous=collector.SOURCES
    pool=None
    try:
        # This isolated weekly runner is its own Python process.
        collector.SOURCES=list(REFERENCE_SOURCES)
        if fetcher is None:
            from rss_fetch_pool import concurrent_first_fetches
            pool,fetcher=concurrent_first_fetches(
                sources=REFERENCE_SOURCES,fetcher=collector.fetch_feed,
                workers=4,on_demand_urls=tuple(collector.SOURCE_FALLBACKS.values()),
                skip_urls=skipped_feed_urls(REFERENCE_SOURCES,state_path,now))
        results=collector.collect(
            state_path,out,now=now,hours=168,fetcher=fetcher,
            completion_clock=(lambda: datetime.now(timezone.utc)) if pool else None)
    finally:
        collector.SOURCES=previous
        if pool is not None:
            pool.shutdown(wait=True,cancel_futures=True)
    doc=json.loads(state_path.read_text(encoding="utf-8"))
    names=set(dict(REFERENCE_SOURCES))
    for article in doc["articles"]:
        if article.get("source") in names:
            article["editorial_candidate"]=False
            article["source_role"]=(
                "official_data_product_notification"
                if article["source"]=="EIA What's New"
                else "reference_only_not_daily")
            article["editorial_status"]="reference_only_not_newsletter"
    doc["reference_only"]=True
    temp=state_path.with_suffix(".ref.tmp")
    temp.write_text(json.dumps(doc,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    temp.replace(state_path)
    validate_records(state_path,"articles")
    report={
        "run_utc":now.astimezone(timezone.utc).isoformat(),
        "reference_sources_configured":len(REFERENCE_SOURCES),
        "daily_sources_unchanged":len(DAILY_SOURCES),
        "reference_feeds_connected":results["feeds_connected"],
        "historical_reference_links_retained":len(doc["articles"]),
        "newsletter_eligible_references":0,
        "reference_only":True,
        "sources":[{
            "source":x["source"],
            "connected":x["connected"],
            "newest_feed_published_utc":x.get("newest_feed_published_utc"),
            "error":x.get("error"),
        } for x in results["sources"]],
    }
    (out/"reference_latest.json").write_text(
        json.dumps(report,indent=2)+"\n",encoding="utf-8")
    lines=[
        "# Weekly official energy reference monitor","",
        "Research only; no reference item enters the daily publisher news pool.",
        "As of "+report["run_utc"],
        "Connected: "+str(report["reference_feeds_connected"])+"/"+
        str(report["reference_sources_configured"]),"",
        "| Source | Connected | Latest publication | Error |",
        "|---|---|---|---|",
    ]
    for row in report["sources"]:
        lines.append("| "+row["source"]+" | "+str(row["connected"])+" | "+
                     (row["newest_feed_published_utc"] or "unknown")+" | "+
                     (row["error"] or "").replace("|","/")+" |")
    (out/"reference_latest.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    return report


def main(argv=None):
    p=argparse.ArgumentParser()
    p.add_argument("--state",type=Path,default=Path("state/reference_articles.json"))
    p.add_argument("--output",type=Path,default=Path("output/reference"))
    args=p.parse_args(argv)
    ensure_sources_public()
    result=run(args.state,args.output)
    print(json.dumps({k:v for k,v in result.items() if k!="sources"},indent=2))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
