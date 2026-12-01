"""Six-beat Google News RSS discovery: source-finding, NOT publisher RSS.

Public Google News RSS search is one *index* of publisher links. Its dates
describe aggregator feed entries, NOT independently verified publication times.
Never fetch article bodies, circumvent redirects/rate limits, claim reuse
rights, or promote indexed results directly into the daily edition.
"""
from __future__ import annotations

import argparse
import json
import re
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

from collector import clean_url
from editorial import evaluate, non_article_reason
from source_catalog import SECTOR_SOURCE_PLAN

PROVIDER = "Google News RSS Search"
BASE = "https://news.google.com/rss/search"
MAX_BYTES = 2_000_000
MAX_ITEMS_PER_BEAT = 60
MAX_RETENTION = 1200
QUERY_BEATS = (
    ("Natural Gas", '("natural gas" OR "Henry Hub" OR Haynesville OR "gas pipeline") when:1d'),
    ("LNG", '("liquefied natural gas" OR LNG exports OR LNG terminal OR LNG cargoes) when:1d'),
    ("Power & Electricity", '(electricity grid OR power market OR energy storage OR nuclear plant) when:1d'),
    ("Oil & Energy", '(crude oil OR OPEC OR oil production OR petroleum refinery) when:1d'),
    ("Infrastructure & Investment", '("pipeline expansion" OR "LNG project" OR "transmission project" OR "energy investment") when:1d'),
    ("Geopolitics", '("oil sanctions" OR "energy security" OR "LNG trade" OR "oil tanker disruption") when:1d'),
)
assert set(dict(QUERY_BEATS)) == set(SECTOR_SOURCE_PLAN)


def utc(value):
    if not isinstance(value,str):
        return None
    try:
        d=datetime.fromisoformat(value.replace("Z","+00:00"))
        return d.astimezone(timezone.utc) if d.tzinfo else None
    except ValueError:
        return None


def search_url(query):
    return BASE+"?"+urlencode({"q":query,"hl":"en-US","gl":"US","ceid":"US:en"})


def fetch(url):
    request=Request(url,headers={
        "User-Agent":"EnergyBrewSourceResearch/1.0 (+https://github.com/AbdulHassan0/EnergyBrew)",
        "Accept":"application/rss+xml, application/xml, text/xml",
    })
    with urlopen(request,timeout=15) as response:
        raw=response.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:
            raise ValueError("Google News RSS payload exceeds 2 MB")
        return raw,response.status


def _item_text(node,name):
    for item in node:
        if item.tag.rsplit("}",1)[-1]==name and item.text:
            return " ".join(item.text.split())
    return ""


def parse_feed(payload,beat,now):
    """RSS index records: no claimed publisher timestamp or verification."""
    if len(payload)>MAX_BYTES:
        raise ValueError("Oversized RSS")
    root=ET.fromstring(payload)
    if root.tag.rsplit("}",1)[-1]!="rss":
        raise ValueError("Google News RSS did not return an RSS document")
    channel=next((x for x in root if x.tag.rsplit("}",1)[-1]=="channel"),None)
    if channel is None:
        raise ValueError("Missing RSS channel")
    accepted,reasons,seen=[],Counter(),set()
    for node in list(channel):
        if node.tag.rsplit("}",1)[-1]!="item":
            continue
        if len(accepted)>=MAX_ITEMS_PER_BEAT:
            reasons["beat_cap"]+=1
            break
        raw_title=_item_text(node,"title")
        url=clean_url(_item_text(node,"link"))
        raw_date=_item_text(node,"pubDate")
        publisher=_item_text(node,"source")[:90]
        if not raw_title or not url:
            reasons["missing_title_or_url"]+=1
            continue
        # No URL-unshortening or clicks. A Google News wrapper is a pointer,
        # NOT a direct publisher article or independent corroboration.
        u=urlsplit(url)
        if u.scheme!="https" or (u.hostname or "")!="news.google.com" or not u.path.startswith(("/rss/articles/","/articles/")):
            reasons["not_google_news_article"]+=1
            continue
        if url in seen:
            reasons["repeated_url"]+=1
            continue
        seen.add(url)
        try:
            stamp=parsedate_to_datetime(raw_date)
            if not stamp.tzinfo:
                raise ValueError("No time zone")
            stamp=stamp.astimezone(timezone.utc)
        except (TypeError,ValueError,IndexError,OverflowError):
            reasons["invalid_provider_time"]+=1
            continue
        if not now-timedelta(hours=48)<=stamp<=now+timedelta(minutes=10):
            reasons["outside_48h_index_window"]+=1
            continue
        title=raw_title
        if publisher and title.casefold().endswith(" - "+publisher.casefold()):
            title=title[:-(len(publisher)+3)].rstrip()
        title=" ".join(title.split())[:300]
        if len(title)<7 or non_article_reason(title,url):
            reasons["non_article"]+=1
            continue
        score=evaluate(title)
        accepted.append({
            "title":title,"url":url,"domain":"news.google.com",
            "discovery_provider":PROVIDER,"discovery_sector":beat,
            "publisher_hint":publisher or None,
            "google_news_feed_utc":stamp.isoformat(),
            "publisher_published_utc":None,
            "published_time_verified":False,
            "source_class":"third_party_search_index",
            "source_role":"aggregator_link_review_only",
            "category":score["category"],
            "relevance_score":score["relevance_score"],
            "relevance_evidence":score["evidence"],
            "topics":[beat],"status":"index_only_requires_direct_publisher_verification",
            "editorial_candidate":False,
        })
    return accepted,dict(reasons)


def collect(state_path,outdir,*,now=None,fetcher=None,queries=QUERY_BEATS):
    now=now or datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("Timezone-aware clock required")
    now=now.astimezone(timezone.utc)
    fetcher=fetcher or fetch
    state_path=Path(state_path)
    outdir=Path(outdir)
    outdir.mkdir(parents=True,exist_ok=True)
    state_path.parent.mkdir(parents=True,exist_ok=True)
    if state_path.exists():
        try:
            previous=json.loads(state_path.read_text(encoding="utf-8"))
        except (OSError,ValueError) as exc:
            raise ValueError("Corrupt Google index state; refusing history loss") from exc
        if not isinstance(previous,dict) or not isinstance(previous.get("leads"),list):
            raise ValueError("Corrupt Google index state schema; refusing overwrite")
    else:
        previous={"leads":[],"runs":[]}
    index={}
    for x in previous["leads"]:
        if not isinstance(x,dict) or x.get("discovery_provider")!=PROVIDER:
            continue
        when=utc(x.get("google_news_feed_utc"))
        if when and now-timedelta(days=7)<=when<=now+timedelta(minutes=10):
            index[x.get("url")]=x
    report_sources=[]
    blocked_until=utc(previous.get("provider_cooldown_until_utc"))
    cooldown_active=bool(blocked_until and blocked_until>now)
    throttle=None
    attempted=0
    new=0
    for beat,query in queries:
        row={"beat":beat,"connected":False,"url_count":0,"high_signal":0}
        if cooldown_active or throttle:
            row.update(skipped_upstream_cooldown=True,
                       error="Provider cooldown; no request attempted",
                       provider_cooldown_until_utc=(blocked_until.isoformat() if cooldown_active else throttle))
            report_sources.append(row)
            continue
        attempted+=1
        try:
            payload,status=fetcher(search_url(query))
            if not 200<=status<300:
                raise HTTPError(BASE,status,"RSS provider HTTP error",{},None)
            items,reasons=parse_feed(payload,beat,now)
            row.update(connected=True,url_count=len(items),
                       high_signal=sum(x["relevance_score"]>=22 for x in items),
                       rejected=reasons,http_status=status)
            for hit in items:
                old=index.get(hit["url"])
                if old is not None:
                    old["topics"]=sorted(set(old.get("topics",[]))|{beat})
                    if old.get("relevance_score",0)<hit["relevance_score"]:
                        old.update(category=hit["category"],relevance_score=hit["relevance_score"],
                                   relevance_evidence=hit["relevance_evidence"])
                    continue
                hit["first_collector_observed_utc"]=now.isoformat()
                index[hit["url"]]=hit
                new+=1
        except HTTPError as exc:
            row["error"]=f"HTTP {exc.code}"
            if exc.code in (429,403):
                # Rate limit or access denial: stop ALL requests this cycle.
                # Do not retry, change client identity, or use alternate hosts.
                delay=timedelta(hours=8 if exc.code==429 else 24)
                throttle=(now+delay).isoformat()
                row["provider_backoff_until_utc"]=throttle
                row["skipped_remaining_queries"]=True
        except Exception as exc:
            row["error"]=type(exc).__name__+": "+str(exc)[:150]
        report_sources.append(row)
        if fetcher is fetch and not throttle:
            time.sleep(1.0)
    retained=sorted(index.values(),
                    key=lambda x:x.get("google_news_feed_utc",""),reverse=True)[:MAX_RETENTION]
    generated=(now if fetcher is not fetch else datetime.now(timezone.utc))
    connected=sum(x["connected"] for x in report_sources)
    state={
        "leads":retained,
        "runs":(previous.get("runs",[])+[{
            "run_utc":now.isoformat(),"completed_utc":generated.isoformat(),
            "feeds_connected":connected,"feeds_requested":attempted,
            "new_urls":new
        }])[-100:],
        "provider_cooldown_until_utc":throttle or
            blocked_until.isoformat() if cooldown_active and not throttle else throttle,
    }
    tmp=state_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    tmp.replace(state_path)
    current={b:[] for b,_ in QUERY_BEATS}
    for x in retained:
        stamp=utc(x.get("google_news_feed_utc"))
        if stamp and now-timedelta(hours=24)<=stamp<=now:
            for b in x.get("topics",[]):
                if b in current:
                    current[b].append(x)
    output={
        "run_utc":now.isoformat(),
        "completed_utc":generated.isoformat(),
        "status":"source_research_only" if connected==len(queries) else
                 "degraded_research" if connected else "failed_or_cooldown",
        "feeds_connected":connected,"feeds_configured":len(queries),
        "urls_new_to_state":new,"stored_index_urls":len(retained),
        "index_leads_by_sector_24h":{
            k:{"links":len(v),
               "high_signal":sum(x.get("relevance_score",0)>=22 for x in v),
               "publisher_hints":len(set(x.get("publisher_hint") for x in v if x.get("publisher_hint")))}
            for k,v in current.items()},
        "source_checks":report_sources,
        "provider_cooldown_until_utc":state["provider_cooldown_until_utc"],
        "publisher_publication_dates_verified":0,
        "independent_publisher_stories_verified":0,
        "newsletter_eligible":0,
        "disclaimer":"Google News RSS is a third-party discovery index; news.google.com wrapper URLs, publisher hints and provider RSS dates are NOT direct journalist/newsroom verification.",
    }
    (outdir/"latest.json").write_text(json.dumps(output,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    md=["# EnergyBrew — six-sector Google News discovery (research only)","",
        "Feed connections: "+str(connected)+"/"+str(len(queries))+"; "+output["status"],
        "Discovered research URLs new to state: "+str(new),
        "**No verified original publication time, independent corroboration, licensed article text or approved newsletter stories.**","",
        "| Sector | Index links seen in 24h | Title-signaled leads | Publisher hints |",
        "|---|---:|---:|---:|"]
    for beat,d in output["index_leads_by_sector_24h"].items():
        md.append(f"| {beat} | {d['links']} | {d['high_signal']} | {d['publisher_hints']} |")
    md+=["","Provider 429/403 pauses all remaining queries; no retries or bypass.",
         "These links are *research discovery*, NOT a second independent newsroom.",""]
    (outdir/"latest.md").write_text("\n".join(md),encoding="utf-8")
    return output


def main(argv=None):
    p=argparse.ArgumentParser()
    p.add_argument("--state",type=Path,default=Path("state/google_news.json"))
    p.add_argument("--output",type=Path,default=Path("output/google_news"))
    args=p.parse_args(argv)
    output=collect(args.state,args.output)
    print(json.dumps({k:v for k,v in output.items() if k!="source_checks"},
                     ensure_ascii=False,indent=2))
    return 0 if output["feeds_connected"] else 2


if __name__=="__main__":
    raise SystemExit(main())
