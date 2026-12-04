"""Private revision orchestration and event-aware editorial allocation."""
from __future__ import annotations
import asyncio, copy, json, os, ssl, smtplib, math, re
from datetime import datetime
from collections import Counter
from email.message import EmailMessage
from pathlib import Path
from urllib.request import Request, urlopen
from reviewer import BEATS, digest, validate_report, source_evidence, grounding_errors, same_record_event
from evidence_fetch import EvidenceFetcher, EvidenceError, AccessError, check_rights, source_credit, _host
from event_dedup import entities, same_event
from sector_taxonomy import secondary_themes
from brief_writer import write_brief
from primary_feeds import report_matches, trade_report_type, timestamp, NY

FIELDS=("title","summary","why_it_matters","fact_citations")
APPROVAL_FIELDS=("original_source_checked","publisher_date_checked","facts_checked","summary_rights_checked")

def candidate(record, previous=None, brief=None):
    """Only independent fact-validated new copy or unchanged validated copy."""
    try:
        packet=source_evidence(record)
    except EvidenceError:
        return None
    if brief is None:
        brief={k:(previous or {}).get(k) for k in FIELDS}
    if not packet["publication_date_verified"] or grounding_errors(brief,record):
        return None
    out=dict(previous or {})
    out.update({k:copy.deepcopy(brief[k]) for k in FIELDS})
    out.update({"reviewed_"+k:out[k] for k in FIELDS[:3]})
    out.update(section=record["category"],source_url=packet["original_url"],
               reviewed_source_url=packet["reviewed_source_url"],source_kind=packet["source_kind"],
               source_date=packet["publication_date"],publisher=packet["publisher"],
               event_group=record.get("event_group"),observed_time_utc=record.get("observed_time_utc"),
               source_line=source_credit(packet["reviewed_source_url"],packet["publisher"],
                                         alternative=packet["source_kind"]=="alternative",
                                         publication_date=packet["publication_date"]),
               source_title=record.get("title"),material=record.get("material") is True,
               priority=record.get("priority",0),category_fit=record.get("category_fit",0))
    if any(out.get(k)!=(previous or {}).get(k) for k in (*FIELDS,"section","source_url",
            "reviewed_source_url","source_kind","source_date","publisher","source_line")):
        out.update({k:False for k in APPROVAL_FIELDS})
        out["fact_check_evidence_urls"]=[]
        out["verification_notes"]=""
    return out

PRIMARY_DOMAINS=frozenset({"sec.gov","energy.gov","ferc.gov","federalregister.gov","eia.gov","nrc.gov","phmsa.dot.gov","nhc.noaa.gov","weather.gov","bsee.gov","boem.gov","ofac.treasury.gov"})

def resolve_primary(record, records, *, approved_path=None, verified_terms=None):
    """Return one unambiguous official document from saved feed records only.
    Shared entity and same_event are both necessary; no keyword-only matching,
    web search, or arbitrary same-domain substitutes. No network here.
    """
    original=record.get("url")
    title=record.get("title") or ""
    named=entities(title)
    report_type=trade_report_type(title)
    if not isinstance(original,str) or (not named and not report_type):
        return None
    matches={}
    for other in records:
        if not isinstance(other,dict): continue
        url=other.get("url")
        if not isinstance(url,str) or url==original: continue
        host=_host(url)
        if host not in PRIMARY_DOMAINS or (verified_terms is not None and not verified_terms.get(host)): continue
        # Feed metadata must actually identify a primary document, not a
        # discovery headline pointing at the domain's home page.
        if other.get("origin") not in ("official_rss","regulatory_notice","official_event","edgar_8k","primary_release"):
            continue
        if host=="sec.gov" and (other.get("form")!="8-K" or other.get("energy_sector") is not True
                or not set(other.get("items") or ()) & {"1.01","2.01","2.03","8.01"}):
            continue
        if report_type:
            if not report_matches(record,other): continue
        else:
            if other.get("report_type"): continue
            if not (named & entities(other.get("title") or "")) or not same_event(record,other): continue
            if other.get("origin")=="primary_release":
                stamp=timestamp(record.get("observed_time_utc",""))
                if record.get("publisher_time_verified") is not True or not stamp or other.get("publication_date")!=stamp.astimezone(NY).date().isoformat():
                    continue
        try:
            check_rights(url,approved_path=approved_path)
        except AccessError:
            continue
        matches[url]=other
    # Multiple candidate filings/documents may refer to different legal acts;
    # prefer omission over arbitrary attribution.
    return next(iter(matches)) if len(matches)==1 else None


async def revise(target,prompt,draft,issues,evidence,*,fetcher=None,client=None,env=None):
    """Fetch independently, then draft with the injectable writer client.
    Returns evidence updates separately from public story copy. Never mutate
    the caller's evidence. An unavailable source cannot generate a story.
    """
    if target=="editor":
        return {"editor_issues":issues,"model_calls":0}
    beat=next(k for k,v in BEATS.items() if v==target)
    existing={s.get("source_url"):s for s in draft["stories"] if s.get("section")==beat}
    records=[r for r in evidence["records"] if isinstance(r,dict) and r.get("category")==beat
             and isinstance(r.get("url"),str) and (r.get("material") is True or r["url"] in existing)]
    env=os.environ if env is None else env
    # CI must never contact a live publisher or model by default.
    if fetcher is None and env.get("CI","").lower() not in ("true","1"):
        fetcher=EvidenceFetcher()
    async def one(r):
        old=existing.get(r["url"])
        flagged=any(i.get("location")==beat or i.get("location","").startswith(
            "stories["+str(n)+"]") for n,s in enumerate(draft["stories"])
            if s.get("source_url")==r["url"] and s.get("section")==beat for i in issues)
        if old and not flagged and candidate(r,old) is not None:
            return candidate(r,old),None,0,None
        if fetcher is None:
            return None,None,0,{"url":r["url"],"reason":"fetch_unavailable"}
        alternative=None
        if _host(r["url"]) in {"oilprice.com","world-nuclear-news.org","gcaptain.com"}:
            alternative=resolve_primary(r,[*evidence["records"],*evidence.get("primary_feed_records",[])],
                                        approved_path=getattr(fetcher,"approved_path",None))
        try:
            check_rights(r["url"],approved_path=getattr(fetcher,"approved_path",None))
        except AccessError:
            alternative=alternative or resolve_primary(r,[*evidence["records"],*evidence.get("primary_feed_records",[])],
                                        approved_path=getattr(fetcher,"approved_path",None))
            if alternative is None:
                return None,None,0,{"url":r["url"],"reason":"no_approved_primary_match"}
        packet=await asyncio.to_thread(fetcher.fetch,r["url"],alternative_url=alternative)
        updated=dict(r,**packet)
        if packet.get("evidence_status")!="available":
            return None,updated,0,{"url":r["url"],"reason":packet.get("access_error")}
        updated["source_date"]=packet.get("publication_date")
        result=await asyncio.to_thread(write_brief,prompt,updated,client=client,env=env)
        brief=result["brief"]
        if brief is None:
            return None,updated,result["model_calls"],{"url":r["url"],"reason":result["reason"]}
        item=candidate(updated,old,brief)
        if item is None:
            return None,updated,result["model_calls"],{"url":r["url"],"reason":"post_check_failed"}
        return item,updated,result["model_calls"],None
    outcomes=await asyncio.gather(*(one(r) for r in records))
    return {"section":beat,"stories":[s for s,_,_,_ in outcomes if s is not None],
            "evidence_updates":[u for _,u,_,_ in outcomes if u is not None],
            "model_calls":sum(n for _,_,n,_ in outcomes),
            "omissions":[m for _,_,_,m in outcomes if m is not None]}

def _event(s):
    return {"url":s.get("source_url"),"reviewed_source_url":s.get("reviewed_source_url"),"event_group":s.get("event_group"),
            "title":s.get("source_title") or s.get("title"),"observed_time_utc":s.get("observed_time_utc")}

def _numeric(value):
    return float(value) if type(value) in (int,float) and math.isfinite(value) else 0.0

def _fresh(s):
    try:
        d=datetime.fromisoformat(str(s.get("observed_time_utc")).replace("Z","+00:00"))
        return d.timestamp() if d.utcoffset() is not None else 0
    except (TypeError,ValueError,OverflowError):
        return 0

def _fit(s):
    explicit=_numeric(s.get("category_fit"))
    # Use shared taxonomy, not an isolated OPEC keyword override.
    title=s.get("source_title") or s.get("title") or ""
    return (explicit,int(s.get("section") in secondary_themes(title,None)))

def _rank(s):
    return (int(s.get("material") is True),_numeric(s.get("priority")),_fresh(s),
            str(s.get("source_url") or ""))

async def assemble(draft,changes,*,cap=8):
    if type(cap) is not int or cap<1:
        raise ValueError("Story cap must be a positive integer")
    old=digest(draft)
    pool=list(draft["stories"])
    gaps={}
    for key,value in changes.items():
        if key=="editor": continue
        beat=value["section"]
        pool=[x for x in pool if x.get("section")!=beat]+value["stories"]
        if value.get("omissions"): gaps[beat]=copy.deepcopy(value["omissions"])
    # Cluster using both explicit group and same_event. Merge overlapping groups
    # conservatively, retaining every member for category-fit comparison.
    clusters=[]
    for story in pool:
        if story.get("section") not in BEATS: continue
        matches=[i for i,g in enumerate(clusters) if any(same_record_event(_event(story),_event(x)) for x in g)]
        combined=[story]
        for i in reversed(matches): combined.extend(clusters.pop(i))
        clusters.append(combined)
    assigned={b:[] for b in BEATS}
    dropped=[]
    for group in clusters:
        winner=max(group,key=lambda s:(_fit(s),_rank(s),-list(BEATS).index(s["section"])))
        assigned[winner["section"]].append(winner)
        for other in group:
            if other is winner: continue
            dropped.append({"url":other.get("source_url"),"section":other.get("section"),
                            "retained_url":winner.get("source_url"),"retained_section":winner["section"]})
    selected=[]; sources=Counter()
    order=sorted(BEATS,key=lambda b:(len(assigned[b]),list(BEATS).index(b)))
    while len(selected)<cap and any(assigned.values()):
        for beat in order:
            if len(selected)>=cap: break
            if not assigned[beat]: continue
            best=max(assigned[beat],key=lambda s:(_rank(s)[0],_rank(s)[1],
                -sources[s.get("publisher")],_fresh(s),_rank(s)[3]))
            assigned[beat].remove(best); selected.append(best);sources[best.get("publisher")]+=1
    for beat in BEATS:
        if not any(s["section"]==beat for s in selected) and any(s.get("section")==beat for s in pool):
            gaps.setdefault(beat,[]).append({"reason":"no_distinct_event_selected"})
    draft["stories"]=selected
    draft["allocation"]={"duplicates":dropped,"omissions":gaps,"cap":cap}
    if digest(draft)!=old:
        draft["status"]="draft";draft["approval"]={}
        for s in draft["stories"]:
            s.update({k:False for k in APPROVAL_FIELDS})
            s["fact_check_evidence_urls"]=[];s["verification_notes"]=""
    return draft

def model_review(edition,evidence,baseline,model):
    """Optional private API call. Cannot weaken deterministic issues or statuses."""
    if os.environ.get("DRAFT_MODEL","").strip().casefold()==model.strip().casefold():
        raise RuntimeError("DRAFT_MODEL and REVIEWER_MODEL must differ")
    key=os.environ.get("OPENAI_API_KEY")
    if not key: raise RuntimeError("REVIEWER_MODEL requires OPENAI_API_KEY")
    prompt=(Path(__file__).parent/"agents/reviewer.md").read_text()
    payload={"model":model,"messages":[{"role":"system","content":prompt},{"role":"user","content":json.dumps({"edition":edition,"evidence":evidence,"baseline":baseline.model_dump()})}],"response_format":{"type":"json_object"}}
    req=Request("https://api.openai.com/v1/chat/completions",data=json.dumps(payload).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
    with urlopen(req,timeout=90) as response:
        raw=json.load(response)
    result=validate_report(json.loads(raw["choices"][0]["message"]["content"]))
    base=baseline.model_dump()
    # Never allow a model to dismiss a deterministic issue or declare a failed fetch quiet.
    for i in result.issues:
        if i.severity!="minor" and i.evidence not in json.dumps(evidence,ensure_ascii=False):
            continue
        if i.id not in {x["id"] for x in base["issues"]}: base["issues"].append(i.model_dump())
    for k,v in result.scores.items():
        if v.score<base["scores"][k]["score"]: base["scores"][k]=v.model_dump()
    if any(x["severity"]!="minor" for x in base["issues"]): base["verdict"]="revise"
    return validate_report(base)

def smtp_notice(result,report):
    env=os.environ
    from newsletter_delivery import address
    fields=("NEWSLETTER_REVIEW_TO","NEWSLETTER_FROM","SMTP_HOST","SMTP_USERNAME","SMTP_PASSWORD")
    if not all(env.get(k) for k in fields): raise RuntimeError("Missing protected reviewer SMTP configuration")
    msg=EmailMessage()
    msg["From"]=address(env["NEWSLETTER_FROM"]); msg["To"]=address(env["NEWSLETTER_REVIEW_TO"])
    msg["Subject"]="EnergyBrew reviewer: "+result["decision"]
    msg.set_content(json.dumps({"decision":result["decision"],"sent":result["sent"],"fetch_warnings":result["fetch_warnings"],"issues":report["issues"]},indent=2))
    port=int(env.get("SMTP_PORT","587"))
    if port==465:
        with smtplib.SMTP_SSL(env["SMTP_HOST"],port,timeout=20,context=ssl.create_default_context()) as s:
            s.login(env["SMTP_USERNAME"],env["SMTP_PASSWORD"]);s.send_message(msg)
    elif port==587:
        with smtplib.SMTP(env["SMTP_HOST"],port,timeout=20) as s:
            s.starttls(context=ssl.create_default_context());s.login(env["SMTP_USERNAME"],env["SMTP_PASSWORD"]);s.send_message(msg)
    else: raise ValueError("TLS SMTP port required")
