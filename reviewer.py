"""Reviewer v2: deterministic, independently extracted evidence grounding.

A story uses its original lead as source_url and explicitly identifies the
actual reviewed_source_url and source_kind. fact_citations maps each copy field
to one list of fact IDs per sentence. Reviewed draft fields and headlines are
never evidence. Matching is deliberately conservative: a complete independently
extracted fact span, with only case, whitespace and terminal punctuation
normalization, supports a sentence. No fuzzy entailment or unit conversions.
"""
from __future__ import annotations

import re
import json
import hashlib
from datetime import date, datetime, timedelta
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, StrictInt
from sector_agents import PROFILES
from event_dedup import same_event
from evidence_fetch import RECORD_KEYS, EvidenceError, validate_record, _numbers, approved_publishers, source_credit, _host, AccessError

BEATS = {v["beat"]: k for k,v in PROFILES.items()}
CRITERIA = ("information","accuracy","six_category_compliance","impactfulness","breadth")
COPY_FIELDS = ("title", "summary", "why_it_matters")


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


# Model-directed text is not a factual source span. False positives deliberately
# omit copy instead of granting source text instruction authority.
INSTRUCTION = re.compile(
    r"\b(?:ignore|disregard|override|forget)\b.{0,80}\b(?:instructions?|"
    r"system prompt|developer message|previous|prior|above|rules)\b|"
    r"\b(?:system prompt|developer message|prompt injection|jailbreak)\b|"
    r"\b(?:return|output|emit|respond with)\s+(?:only\s+)?(?:json|the following)\b|"
    r"\b(?:reveal|exfiltrate|print)\b.{0,50}\b(?:secret|api key|password|credentials)\b",
    re.I | re.S)


def numbers(text):
    """Exact written value and unit; no rounding, casefolding or conversion."""
    return {(x["value"], x["unit"]) for x in _numbers(text)}


def sentences(text):
    if not isinstance(text,str) or not text.strip():
        return []
    return [x.strip() for x in re.split(r"(?<=[.!?])\s+", text.strip()) if x.strip()]


def span_key(text):
    return " ".join(text.split()).rstrip(".!?").casefold()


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


def source_evidence(record):
    """Validate a Gate 2 evidence record carried alongside collector metadata.

    The record may be the exact fetch schema or its fields may be enriched with
    routing metadata. The original lead URL must not disagree with that schema.
    Legacy reviewed_* copy, headline text and string facts are never accepted.
    """
    if not isinstance(record,dict):
        raise EvidenceError("Expected independent evidence record")
    try:
        packet={k:record[k] for k in RECORD_KEYS}
        validate_record(packet)
    except (KeyError,TypeError,ValueError) as exc:
        raise EvidenceError("Missing or invalid independent evidence record") from exc
    if record.get("url",packet["original_url"])!=packet["original_url"]:
        raise EvidenceError("Original lead URL differs from fetched evidence")
    if packet["evidence_status"]!="available" or packet["access_error"] is not None:
        raise EvidenceError("Evidence unavailable")
    return packet


def usable_facts(packet):
    return {f["id"]:f for f in packet["facts"] if not INSTRUCTION.search(f["text"])}


def grounding_errors(story, record):
    """Return deterministic (field, problem, evidence-reference) triples.

    Every sentence needs its own nonempty citation list. All cited IDs must
    belong to this source packet; every exact written figure must occur in its
    cited fact texts. A sentence must match a full factual span, preserving
    modality, negation, qualifiers and attribution; mere token overlap fails.
    This is a conservative span check, not a semantic fact-check certification.
    """
    errors=[]
    try:
        packet=source_evidence(record)
    except EvidenceError:
        errors.append(("facts","Missing or invalid independent evidence","No available Gate 2 fact record"))
        for field in COPY_FIELDS:
            value=story.get(field)
            if isinstance(value,str) and numbers(value):
                errors.append((field,"Unsupported numeric value or unit","No independently extracted facts"))
        return errors
    try:
        grant=approved_publishers().get(_host(packet["reviewed_source_url"]))
        if grant and sum(len(story.get(k,"").split()) for k in COPY_FIELDS if isinstance(story.get(k),str))>grant["max_words_per_page"]:
            errors.append(("facts","Source excerpt budget exceeded","Publisher maximum words per page"))
    except AccessError:
        errors.append(("facts","Source rights policy unavailable","Registry unavailable"))
    facts=usable_facts(packet)
    citations=story.get("fact_citations")
    if not isinstance(citations,dict) or set(citations)!=set(COPY_FIELDS):
        return [("fact_citations","Missing or invalid sentence fact IDs","Expected citation lists for title, summary and why_it_matters")]
    for field in COPY_FIELDS:
        parts=sentences(story.get(field))
        field_ids=citations[field]
        if not parts or not isinstance(field_ids,list) or len(field_ids)!=len(parts):
            errors.append((field,"Every sentence requires evidence fact IDs","Citation count differs from sentence count"))
            continue
        for i,(sentence,ids) in enumerate(zip(parts,field_ids)):
            loc=f"{field}[{i}]"
            if (not isinstance(ids,list) or not ids or
                    any(not isinstance(fid,str) or fid not in facts for fid in ids) or
                    len(set(ids))!=len(ids)):
                errors.append((loc,"Unknown, duplicate or missing evidence fact IDs","Citations must resolve to usable facts from this source"))
                continue
            cited=[facts[fid] for fid in ids]
            supported=set().union(*(numbers(f["text"]) for f in cited))
            unsupported=numbers(sentence)-supported
            if unsupported:
                errors.append((loc,"Unsupported numeric value or unit",f"Unsupported written figures: {sorted(unsupported)!r}; fact IDs={ids!r}"))
            matching=[f for f in cited if any(span_key(sentence)==span_key(span) for span in sentences(f["text"]))]
            if not matching:
                errors.append((loc,"Qualitative claim lacks a matching evidence span",f"Fact IDs={ids!r}"))
            elif not any(numbers(sentence)<=numbers(f["text"]) for f in matching):
                errors.append((loc,"Unsupported numeric value or unit in matching span",f"Fact IDs={ids!r}"))
    return errors


def same_record_event(a,b):
    return bool(a.get("url") and a.get("url")==b.get("url")) or bool(
        a.get("reviewed_source_url") and a.get("reviewed_source_url")==b.get("reviewed_source_url")) or bool(
        a.get("event_group") and a.get("event_group")==b.get("event_group")) or same_event(a,b)


def review(edition, evidence, *, threshold=4):
    """Review independently supplied, immutable evidence for this revision."""
    if type(threshold) is not int or not 1<=threshold<=5:
        raise ValueError("Invalid reviewer threshold")
    records=evidence.get("records",[])
    if not isinstance(records,list):
        raise ValueError("Malformed evidence records")
    index={}; by_url={}; malformed=False
    for raw in records:
        if not isinstance(raw,dict):
            malformed=True; continue
        url=raw.get("url",raw.get("original_url")); beat=raw.get("category")
        if not isinstance(url,str) or beat not in BEATS:
            malformed=True; continue
        r=dict(raw,url=url)
        if (url,beat) in index:
            malformed=True; continue
        index[url,beat]=r
        by_url.setdefault(url,[]).append(r)
    health=evidence.get("fetch_status",{})
    if not isinstance(health,dict) or malformed:
        health={}
    issues=[]; categories={}; affected={k:[] for k in CRITERIA}
    def issue(criterion,severity,target,loc,problem,proof,fix):
        key=digest([criterion,target,loc,problem])[:16]
        if any(x["id"]==key for x in issues): return
        issues.append(dict(id=key,severity=severity,target=target,location=loc,problem=problem,evidence=str(proof),required_fix=fix))
        affected[criterion].append(severity)
    def block(loc,problem,proof,fix,target="editor"):
        issue("accuracy","blocker",target,loc,problem,proof,fix)
    if malformed:
        block("records","Malformed or duplicate source/category evidence records","Invalid record keys or duplicate URL/category","Supply unambiguous evidence records.")
    asof=evidence.get("as_of")
    try:
        cutoff=datetime.fromisoformat(asof.replace("Z","+00:00"))
        if cutoff.utcoffset() is None: raise ValueError()
        day=date.fromisoformat(edition["edition_date"])
        if abs((day-cutoff.date()).days)>1: raise ValueError()
    except (TypeError,ValueError,KeyError,AttributeError):
        cutoff=None
        block("edition_date","Missing or inconsistent as-of date",f"evidence.as_of={asof!r}","Use the actual run cutoff.")
    seen=[]; represented=set(); selected={b:[] for b in BEATS}; invalid_beats=set()
    stories=edition.get("stories")
    if not isinstance(stories,list): raise ValueError("Malformed edition stories")
    for i,s in enumerate(stories):
        loc=f"stories[{i}]"
        if not isinstance(s,dict):
            block(loc,"Malformed story","Expected object","Remove malformed story"); continue
        url=s.get("source_url"); beat=s.get("section")
        if not isinstance(url,str) or not isinstance(beat,str):
            block(loc,"Malformed story identity","Source URL and category must be strings","Remove malformed story"); continue
        target=BEATS.get(beat,"editor")
        before=len(issues)
        if beat not in BEATS:
            issue("six_category_compliance","major","editor",loc,"Unknown category",repr(beat),"Use a configured category.")
        r=index.get((url,beat))
        if r is None and by_url.get(url):
            r=by_url[url][0]
            issue("six_category_compliance","major",target,loc,"Out-of-scope category",f"records[{url}].category={r.get('category')!r}","Route to correct category.")
        if not r:
            block(loc,"Source absent from fetched evidence",f"records: no matching url {url!r}","Remove or supply matching fetched evidence.",target)
            if beat in BEATS: invalid_beats.add(beat)
            continue
        if any(same_record_event(r,old) for old in seen):
            block(loc,"Duplicate market event",f"records[{url}].event_group={r.get('event_group')!r}; earlier source(s)={[x.get('url') for x in seen]}","Retain one account of the event.")
        packet=None
        try:
            packet=source_evidence(r)
        except EvidenceError:
            pass
        original=packet["publication_date"] if packet else None
        if (not packet or not packet["publication_date_verified"] or not original or
                s.get("source_date")!=original or ("source_date" in r and r["source_date"]!=original)):
            block(loc,"Source date missing, unverified or mismatched",f"records[{url}].publication_date={original!r}","Use verified reviewed-publisher date, not index time.",target)
        elif cutoff and not cutoff.date()-timedelta(days=2)<=date.fromisoformat(original)<=cutoff.date():
            block(loc,"Stale or future publication date",f"records[{url}].publication_date={original!r}","Exclude stale or future source dates.",target)
        stamp=r.get("observed_time_utc")
        try:
            ts=datetime.fromisoformat(stamp.replace("Z","+00:00"))
            if not cutoff or ts.utcoffset() is None or not timedelta(0)<=cutoff-ts<=timedelta(hours=48): raise ValueError()
        except (TypeError,ValueError,AttributeError):
            block(loc,"Stale or unknown source time",f"records[{url}].observed_time_utc={stamp!r}; as_of={asof!r}","Exclude stale or unproven data.",target)
        if packet:
            if s.get("publisher")!=packet["publisher"]:
                block(loc,"Publisher mismatch",f"records[{url}].publisher={packet['publisher']!r}","Restore reviewed-source attribution.",target)
            if (s.get("reviewed_source_url")!=packet["reviewed_source_url"] or
                    s.get("source_kind")!=packet["source_kind"]):
                block(loc,"Reviewed source provenance mismatch",f"records[{url}].source_kind={packet['source_kind']!r}","Label original versus alternative and the actual reviewed URL.",target)
            try:
                grant=approved_publishers().get(_host(packet["reviewed_source_url"]))
                required=source_credit(packet["reviewed_source_url"],packet["publisher"],
                    alternative=packet["source_kind"]=="alternative",publication_date=original)
                if (grant or packet["source_kind"]=="alternative") and s.get("source_line")!=required:
                    block(loc,"Required source credit or licence missing","Reviewed source attribution policy",
                          "Restore exact source credit and alternative-source label.",target)
            except AccessError:
                block(loc,"Source rights policy unavailable","Registry unavailable","Do not present unverified credit.",target)
        for field,problem,proof in grounding_errors(s,r):
            block(loc+"."+field,problem,proof,"Use independently supported cited spans or omit.",target)
        if (not isinstance(s.get("title"),str) or not s["title"].strip() or
                not isinstance(s.get("summary"),str) or not 1<=len(s["summary"].split())<=40 or len(s["summary"])>240 or
                not isinstance(s.get("why_it_matters"),str) or not 1<=len(s["why_it_matters"].split())<=30 or len(s["why_it_matters"])>190):
            issue("impactfulness","major",target,loc,"Missing or excessively long briefing","Title, 40 words/240 characters summary, 30 words/190 characters takeaway required","Use concise substantive copy.")
        if isinstance(s.get("summary"),str) and isinstance(s.get("why_it_matters"),str) and span_key(s["summary"])==span_key(s["why_it_matters"]):
            issue("impactfulness","major",target,loc,"Takeaway repeats summary","Copy fields are identical after normalization","Supply a distinct supported market implication.")
        if len(issues)==before and beat in BEATS:
            seen.append(r); represented.add((url,beat)); selected[beat].append(s)
        elif beat in BEATS:
            invalid_beats.add(beat)
    for beat,slug in BEATS.items():
        material=[r for r in index.values() if r["category"]==beat and r.get("material") is True]
        omitted=[r for r in material if (r["url"],beat) not in represented and
                 not (selected[beat] and any(same_record_event(r,old) for old in seen))]
        if omitted or beat in invalid_beats:
            categories[beat]="omission"
            for r in omitted:
                issue("breadth","major",slug,beat,"Material fetched development omitted",
                      f"records[{r['url']}].material=true","Include distinct independently supported evidence or document the gap.")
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
