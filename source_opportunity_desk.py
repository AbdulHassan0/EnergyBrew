"""Actionable six-sector missing-source watch from Google RSS search metadata.

A 'publisher_hint' is unverified Google index metadata, NOT evidence of an
originating newsroom, article availability, permission, or second independent
source. This module emits a ranked research queue, not licensed integrations.
No further HTTP requests or article-body retrieval.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from editorial import non_article_reason
from event_dedup import same_event
from editorial import normalized_event_title
from google_news_discovery import QUERY_BEATS
from source_catalog import DAILY_SOURCES, SOURCE_CANDIDATES

BANNED_HINTS={
    "tradingview","tradingnews","fxempire","robinhood",
    "investing.com","marketwatch","marketscreener","seeking alpha",
    "energy forecasts","finimize",
}
BEATS=tuple(beat for beat,_ in QUERY_BEATS)
MAX_GROUPS=15


def utc(s):
    if not isinstance(s,str):
        return None
    try:
        x=datetime.fromisoformat(s.replace("Z","+00:00"))
        return x.astimezone(timezone.utc) if x.tzinfo else None
    except ValueError:
        return None


def hint_key(s):
    raw=" ".join(str(s or "").casefold().replace(".com","").split())
    # Curated aliases ONLY. Never assume two unrelated branded sites share
    # ownership or make one publisher count as several newsrooms.
    alias={"energynow":"energynow.com","energy now":"energynow.com",
           "energy now us":"energynow.com",
           "natural gas intelligence":"natural gas intelligence",
           "naturalgasintel":"natural gas intelligence"}
    return alias.get(raw,raw)


def already_configured_direct_source(publisher_hint):
    """Explicit alias matching only; don't guess publisher ownership.

    Google frequently says 'Crude Oil Prices Today | OilPrice.com' for an
    existing OilPrice.com source. A name mismatch must not inflate gaps.
    """
    key=hint_key(publisher_hint)
    labels={hint_key(n) for n,_ in DAILY_SOURCES}
    if key in labels:
        return True
    aliases={
        "oilprice", "oilprice news", "crude oil prices today | oilprice",
        "gcaptain", "baird maritime",
        "utility dive", "renewable energy world", "power technology",
        "offshore technology", "pv magazine", "world nuclear news",
        "energy connects", "cleantechnica", "carbon brief", "oil & gas 360",
    }
    return key in aliases


def audit(google_state, publisher_state, *, now=None):
    now=now or datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("Require aware clock")
    now=now.astimezone(timezone.utc)
    since=now-timedelta(hours=24)
    all_direct=publisher_state.get("articles",[])
    if not isinstance(all_direct,list):
        raise ValueError("Broken publisher state, not a legitimate empty scan")
    google_leads=google_state.get("leads")
    if not isinstance(google_leads,list):
        raise ValueError("Broken Google index state, not a legitimate empty research set")
    groups={b:{} for b in BEATS}
    denied=Counter()
    direct_events=[]
    configured=set(dict(DAILY_SOURCES))
    # Do not count a Google reprint of an ALREADY-COLLECTED direct publisher
    # story as evidence of a new missing newsroom. This is an audit of source
    # opportunities, not a legal or editorial claim about original authorship.
    for article in all_direct:
        if not isinstance(article,dict) or article.get("source") not in configured:
            continue
        if (article.get("editorial_candidate") is not True or
                article.get("published_precision","timestamp")!="timestamp"):
            continue
        pub=utc(article.get("published_utc"))
        first=utc(article.get("first_collector_observed_utc") or
                  article.get("first_collected_utc"))
        if not (pub and since-timedelta(hours=24)<=pub<=now and
                first and first<=now):
            continue
        title=str(article.get("title") or "").strip()
        url=str(article.get("url") or "")
        if not title or not url:
            continue
        direct_events.append({"title":title,"url":url,
                              "observed_time_utc":pub.isoformat()})
    for raw in google_leads:
        if not isinstance(raw,dict):
            denied["malformed_google_index_record"]+=1
            continue
        if not isinstance(raw,dict) or raw.get("discovery_provider")!="Google News RSS Search":
            denied["not_google_index"]+=1
            continue
        when=utc(raw.get("google_news_feed_utc"))
        observed=utc(raw.get("first_collector_observed_utc"))
        if not (when and since<=when<=now and observed and observed<=now):
            denied["not_valid_for_snapshot"]+=1
            continue
        title=str(raw.get("title") or "")
        link=str(raw.get("url") or "")
        if raw.get("relevance_score",0)<22 or non_article_reason(title,link):
            denied["low_signal_or_nonarticle"]+=1
            continue
        publisher=str(raw.get("publisher_hint") or "").strip()
        if not publisher:
            denied["no_publisher_hint"]+=1
            continue
        label=hint_key(publisher)
        if label in {hint_key(x) for x in BANNED_HINTS}:
            denied["market_technical_analysis_or_reprint"]+=1
            continue
        if already_configured_direct_source(publisher):
            denied["known_direct_RSS_source"]+=1
            continue
        comparison={"url":link,"title":title,"observed_time_utc":when.isoformat()}
        if any(
            (normalized_event_title(title) and
             normalized_event_title(title)==normalized_event_title(direct["title"]))
            or same_event(comparison,direct)
            for direct in direct_events
        ):
            denied["already_covered_direct_RSS_event"]+=1
            continue
        topics=raw.get("topics") if isinstance(raw.get("topics"),list) else []
        for beat in set(topics) & set(BEATS):
            g=groups[beat].setdefault(label,{
                "publisher_hint_unverified":publisher,
                "index_headline_examples":[],
                "distinct_event_candidates":0,
                "index_urls":[],
                "raw_event_comparisons":[],
            })
            if link in g["index_urls"]:
                continue
            comparison={"url":link,"title":title,"observed_time_utc":when.isoformat()}
            # Short titles can be identical yet contain fewer than six
            # distinctive words for the conservative event-cluster heuristic.
            # Exact normalized title equality remains deterministic dedup.
            if any(
                comparison["title"].casefold().strip()==old["title"].casefold().strip()
                or same_event(comparison,old)
                for old in g["raw_event_comparisons"]
            ):
                denied["possible_same_publisher_repost"]+=1
                continue
            g["raw_event_comparisons"].append(comparison)
            g["index_urls"].append(link)
            g["distinct_event_candidates"]+=1
            if len(g["index_headline_examples"])<3:
                g["index_headline_examples"].append(title[:250])
    source_known={hint_key(n):meta for n,meta in SOURCE_CANDIDATES.items()}
    output={}
    for beat,source_map in groups.items():
        ranked=[]
        for key,item in source_map.items():
            known=source_known.get(key)
            count=item["distinct_event_candidates"]
            ranked.append({
                "publisher_hint_unverified":item["publisher_hint_unverified"],
                "distinct_indexed_headline_candidates_24h":count,
                "sample_headlines":item["index_headline_examples"],
                "existing_candidate_review":known["reason"] if known else "not_assessed",
                "editorial_origin_verified":False,
                "direct_rss_feed_verified":False,
                "licensed_for_commercial_syndication":False,
                "review_priority_score":min(count,12)*4+(
                    14 if beat=="Natural Gas" else 8 if beat=="LNG" else 0
                ),
            })
        ranked.sort(key=lambda x:(-x["review_priority_score"],
                                   x["publisher_hint_unverified"].casefold()))
        output[beat]=ranked[:MAX_GROUPS]
    return {
        "generated_utc":now.isoformat(),
        "status":"UNVERIFIED_SOURCE_DISCOVERY_NOT_PUBLICATION_EVIDENCE",
        "active_direct_RSS_feeds":len(DAILY_SOURCES),
        "direct_publisher_events_compared":len(direct_events),
        "sector_top_missing_publishers":output,
        "excluded_reason_counts":dict(denied),
        "discovery_provider":"Google News RSS Search",
        "commercial_rights_granted":False,
        "editorial_fact_checked":False,
        "independent_newsroom_count_added":0,
        "publisher_date_verified":False,
        "note":"Publisher names are unverified index hints; this list is for direct source/feed and rights review only. A new feed must pass hosted freshness and authority checks before the sector diversity count changes.",
    }


def report(result,output):
    output=Path(output)
    output.mkdir(parents=True,exist_ok=True)
    (output/"source_opportunities.json").write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    lines=["# EnergyBrew — targeted missing-source research","",
           result["generated_utc"]+" UTC",
           "Names below are **unverified Google publisher hints**, not licensed direct feeds.",
           "Google headlines already matching original direct RSS events are removed from opportunity counts.",
           "Nothing here fills a direct publisher coverage gap by itself.",""]
    for beat,arr in result["sector_top_missing_publishers"].items():
        lines+=["## "+beat,"",
                "| Unverified publisher hint | Relevant indexed event leads/24h | Permission/feed status |",
                "|---|---:|---|"]
        for row in arr:
            lines.append("| "+row["publisher_hint_unverified"].replace("|","/")+
                         " | "+str(row["distinct_indexed_headline_candidates_24h"])+
                         " | "+row["existing_candidate_review"].replace("|","/")[:110]+" |")
        if not arr:
            lines.append("| No provider hints found | 0 | Missing source evidence |")
        lines.append("")
    lines+=["Hard rule: source RSS link, original event date and commercial use must be independently validated.",""]
    (output/"source_opportunities.md").write_text("\n".join(lines),encoding="utf-8")


def main(argv=None):
    p=argparse.ArgumentParser()
    p.add_argument("--google",type=Path,required=True)
    p.add_argument("--rss",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--as-of-utc",default=None,
                   help="Reprocess persisted Google index using its original completed timestamp, never claim a new source scan")
    args=p.parse_args(argv)
    asof=utc(args.as_of_utc) if args.as_of_utc else None
    if args.as_of_utc and asof is None:
        p.error("--as-of-utc must be a timezone-aware ISO 8601 timestamp")
    g=json.loads(args.google.read_text(encoding="utf-8"))
    d=json.loads(args.rss.read_text(encoding="utf-8"))
    if not isinstance(g,dict) or not isinstance(d,dict):
        raise ValueError("Missing parsed source state objects")
    result=audit(g,d,now=asof)
    if asof:
        result["saved_index_reprocessing_only"]=True
        result["new_provider_requests_made"]=0
        result["note"]+=" Report reprocessed from persisted index at its actual scan cutoff; not a new live collection."
    report(result,args.output)
    print(json.dumps({"status":result["status"],
                      "natural_gas_candidates":len(result["sector_top_missing_publishers"]["Natural Gas"]),
                      "additional_editors_verified":0}))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
