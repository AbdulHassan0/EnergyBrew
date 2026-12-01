"""Evidence-bound newsletter review. No source fetches or implied fact-check approval."""
from __future__ import annotations
import re
import json
import hashlib
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, StrictInt
from sector_agents import PROFILES
from event_dedup import same_event

BEATS = {v["beat"]: k for k,v in PROFILES.items()}
CRITERIA = ("information","accuracy","six_category_compliance","impactfulness","breadth")
class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
class Score(Strict):
    score: StrictInt = Field(ge=1,le=5)
    justification: str = Field(min_length=1)
class Issue(Strict):
    id: str
    severity: Literal["blocker","major","minor"]
    target: str
    location: str
    problem: str
    evidence: str = Field(min_length=1)
    required_fix: str
class Review(Strict):
    verdict: Literal["approve","revise"]
    scores: dict[str,Score]
    category_status: dict[str,Literal["populated","quiet_day","omission","fetch_failure"]]
    issues: list[Issue]

NUM = re.compile(r"(?<![\w.])(?P<currency>\$)?(?P<n>[+-]?\d[\d,]*(?:\.\d+)?)(?:\s*(?P<u>million\s+bpd|billion\s+bpd|million\s+tonnes|billion|million|MMBtu/d|MMBtu|MMcf/d|Bcf/d|MMcf|Bcf|mtpa|GWh|TWh|GW|MW|bpd|kbpd|%|bn|mbpd))?(?![\w.])",re.I)
def numbers(text):
    return {(Decimal(m["n"].replace(",","")), (m["currency"] or "")+(m["u"] or "").lower()) for m in NUM.finditer(text)}
def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()
def validate_report(raw):
    report=Review.model_validate(raw)
    if set(report.scores)!=set(CRITERIA) or set(report.category_status)!=set(BEATS):
        raise ValueError("Reviewer requires all criteria and six categories")
    if any(x.target not in {"editor",*BEATS.values()} for x in report.issues):
        raise ValueError("Invalid issue target")
    if len({x.id for x in report.issues})!=len(report.issues):
        raise ValueError("Duplicate review issue ID")
    return report

def review(edition, evidence, *, threshold=4):
    """Evidence records are immutable caller-supplied source data, never model outputs.
    A verified excerpt/fact record is required for copy not supported by the headline.
    """
    if type(threshold) is not int or not 1<=threshold<=5:
        raise ValueError("Invalid reviewer threshold")
    records=evidence.get("records",[])
    if not isinstance(records,list):
        raise ValueError("Malformed evidence records")
    index={r["url"]:r for r in records if isinstance(r,dict) and isinstance(r.get("url"),str)}
    health=evidence.get("fetch_status",{})
    if not isinstance(health,dict): health={}
    malformed=any(not isinstance(r,dict) or not isinstance(r.get("url"),str) or r.get("category") not in BEATS for r in records)
    if malformed: health={}
    if len(index)!=len(records): health={}
    issues=[]; categories={}; affected={k:[] for k in CRITERIA}
    def issue(criterion,severity,target,loc,problem,proof,fix):
        key=digest([criterion,target,loc,problem])[:16]
        if any(x["id"]==key for x in issues): return
        issues.append(dict(id=key,severity=severity,target=target,location=loc,problem=problem,evidence=str(proof),required_fix=fix))
        affected[criterion].append(severity)
    def block(loc,problem,proof,fix,target="editor"):
        issue("accuracy","blocker",target,loc,problem,proof,fix)
    asof=evidence.get("as_of")
    try:
        cutoff=datetime.fromisoformat(asof.replace("Z","+00:00"))
        if cutoff.utcoffset() is None: raise ValueError()
        day=date.fromisoformat(edition["edition_date"])
        if abs((day-cutoff.date()).days)>1: raise ValueError()
    except (TypeError,ValueError,KeyError,AttributeError):
        cutoff=None
        block("edition_date","Missing or inconsistent as-of date",f"evidence.as_of={asof!r}","Use the actual run cutoff.")
    seen=[]; represented=set(); selected={b:[] for b in BEATS}
    stories=edition.get("stories")
    if not isinstance(stories,list): raise ValueError("Malformed edition stories")
    for i,s in enumerate(stories):
        loc=f"stories[{i}]"
        if not isinstance(s,dict): 
            block(loc,"Malformed story","Expected object","Remove malformed story"); continue
        url=s.get("source_url"); beat=s.get("section"); r=index.get(url)
        target=BEATS.get(beat,"editor")
        if beat not in BEATS:
            issue("six_category_compliance","major","editor",loc,"Unknown category",repr(beat),"Use a configured category.")
        else: selected[beat].append(s)
        if not r:
            block(loc,"Source absent from fetched evidence",f"records: no matching url {url!r}","Remove or supply matching fetched evidence.",target); continue
        represented.add(url)
        if r.get("category")!=beat:
            issue("six_category_compliance","major",target,loc,"Out-of-scope category",f"records[{url}].category={r.get('category')!r}","Route to correct category.")
        if any(r.get("url")==old.get("url") or (r.get("event_group") and r.get("event_group")==old.get("event_group")) or same_event(r,old) for old in seen):
            block(loc,"Duplicate market event",f"records[{url}].event_group={r.get('event_group')!r}; earlier source(s)={[x.get('url') for x in seen]}","Retain one account of the event.")
        seen.append(r)
        original=r.get("source_date")
        if not original or s.get("source_date")!=original:
            block(loc,"Source date missing or mismatched",f"records[{url}].source_date={original!r}","Use evidenced original date, not index time.",target)
        stamp=r.get("observed_time_utc")
        try:
            ts=datetime.fromisoformat(stamp.replace("Z","+00:00"))
            if not cutoff or ts.utcoffset() is None or not timedelta(0)<=cutoff-ts<=timedelta(hours=48): raise ValueError()
        except (TypeError,ValueError,AttributeError):
            block(loc,"Stale or unknown source time",f"records[{url}].observed_time_utc={stamp!r}; as_of={asof!r}","Exclude stale or unproven data.",target)
        if s.get("publisher")!=r.get("publisher"):
            block(loc,"Publisher mismatch",f"records[{url}].publisher={r.get('publisher')!r}","Restore source attribution.",target)
        text=" ".join(str(s.get(k,"")) for k in ("title","summary","why_it_matters"))
        facts=r.get("facts","")
        supported=str(r.get("title",""))+" "+str(facts)+" "+str(original or "")
        unsupported=numbers(text)-numbers(supported)
        if unsupported:
            block(loc,"Unsupported numeric value or unit",f"records[{url}].title/facts/source_date={supported[:900]!r}; unsupported={sorted(map(str,unsupported))}","Correct or remove every unsupported figure.",target)
        # Exact, independently supplied reviewed copy is the conservative offline
        # basis for qualitative claims. A URL or a headline is not sufficient.
        for field in ("title","summary","why_it_matters"):
            expected=r.get("reviewed_"+field)
            if not isinstance(expected,str) or s.get(field)!=expected:
                block(loc+"."+field,"Copy not supported by reviewed run evidence",f"records[{url}].reviewed_{field}={expected!r}","Use only evidence-backed copy or omit.",target)
        if not 1<=len(str(s.get("summary","")).split())<=40 or not 1<=len(str(s.get("why_it_matters","")).split())<=30:
            issue("impactfulness","major",target,loc,"Missing or excessively long briefing",f"summary/takeaway word counts={len(str(s.get('summary','')).split())}/{len(str(s.get('why_it_matters','')).split())}","Use concise substantive copy.")
        if s.get("summary")==s.get("why_it_matters"):
            issue("impactfulness","major",target,loc,"Takeaway repeats summary",f"records[{url}].reviewed_summary={r.get('reviewed_summary')!r}","Supply a distinct supported market implication.")
    for beat,slug in BEATS.items():
        material=[r for r in index.values() if r.get("category")==beat and r.get("material") is True]
        omitted=[r for r in material if r["url"] not in represented and not any((r.get("event_group") and r.get("event_group")==old.get("event_group")) or same_event(r,old) for old in seen)]
        if omitted:
            categories[beat]="omission"
            for r in omitted:
                issue("breadth","major",slug,beat,"Material fetched development omitted",f"records[{r['url']}].material=true; title={r.get('title')!r}","Include if evidence supports it; otherwise document evidence gap.")
        elif health.get(beat)!="success":
            categories[beat]="fetch_failure"
        elif selected[beat]: categories[beat]="populated"
        else: categories[beat]="quiet_day"
    scores={}
    for k in CRITERIA:
        failures=affected[k]
        score=1 if "blocker" in failures else 3 if "major" in failures else 5
        related=[x["problem"] for x in issues if x["severity"] in failures]
        scores[k]={"score":score,"justification":("; ".join(dict.fromkeys(related))[:700] if failures else "No issue detected by available evidence checks; quiet categories excluded.")}
    verdict="revise" if any(x["severity"]!="minor" for x in issues) or any(v["score"]<threshold for v in scores.values()) else "approve"
    return validate_report(dict(verdict=verdict,scores=scores,category_status=categories,issues=issues))
