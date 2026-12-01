"""Private run adapters for deterministic sector repair and optional model review."""
from __future__ import annotations
import asyncio, json, os, ssl, smtplib
from email.message import EmailMessage
from pathlib import Path
from urllib.request import Request, urlopen
from reviewer import BEATS, digest, validate_report

def candidate(record, previous=None):
    fields=("title","summary","why_it_matters")
    if not all(isinstance(record.get("reviewed_"+k),str) and record["reviewed_"+k].strip() for k in fields):
        return None
    if not record.get("source_date") or not record.get("publisher"):
        return None
    out=dict(previous or {})
    out.update({k:record["reviewed_"+k] for k in fields})
    out.update(section=record["category"],source_url=record["url"],source_date=record["source_date"],publisher=record["publisher"])
    # Human approvals are not transferable to changed prose or new stories.
    if any(out.get(k)!= (previous or {}).get(k) for k in ("title","summary","why_it_matters","section","source_url","source_date","publisher")):
        for k in ("original_source_checked","publisher_date_checked","facts_checked","summary_rights_checked"):
            out[k]=False
        out["fact_check_evidence_urls"]=[]
        out["verification_notes"]=""
    return out

async def revise(target,prompt,draft,issues,evidence):
    records={x["url"]:x for x in evidence["records"] if isinstance(x,dict) and "url" in x}
    if target=="editor":
        return {"editor_issues":issues}
    beat=next(k for k,v in BEATS.items() if v==target)
    existing=[s for s in draft["stories"] if s.get("section")==beat]
    relevant={s.get("source_url"):s for s in existing}
    revised=[]
    for r in records.values():
        if r.get("category")!=beat or not (r.get("material") is True or r["url"] in relevant): continue
        item=candidate(r,relevant.get(r["url"]))
        if item is not None: revised.append(item)
    return {"section":beat,"stories":revised}

async def assemble(draft,changes):
    from event_dedup import same_event
    old=digest(draft)
    for key,value in changes.items():
        if key=="editor": continue
        beat=value["section"]
        draft["stories"]=[x for x in draft["stories"] if x.get("section")!=beat]+value["stories"]
    seen=set(); unique=[]
    for s in draft["stories"]:
        url=s.get("source_url")
        if url not in seen:
            unique.append(s); seen.add(url)
    draft["stories"]=unique[:8]
    if digest(draft)!=old:
        draft["status"]="draft"
        draft["approval"]={}
    return draft

def model_review(edition,evidence,baseline,model):
    """Optional private API call. Cannot weaken deterministic issues or statuses."""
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
