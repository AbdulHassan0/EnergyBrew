"""Review the exact website morning selection, not just the research queue.

This is a structural readiness gate over independently supplied editorial
drafts. It is not a source-reading or independent fact-check service.
"""
from datetime import datetime, timedelta
from collections import Counter
from briefing import STATUS, valid_url
from reviewer import BEATS, review
from news_quality import BLOCKED_EDITORIAL_FLAGS
from event_dedup import same_event

def instant(value):
    try:
        d=datetime.fromisoformat(str(value).replace("Z","+00:00"))
        return d if d.utcoffset() is not None else None
    except (TypeError, ValueError):
        return None

def ready(s):
    return (s.get("brief_status")==STATUS and s.get("evidence_url")==s.get("url")
            and valid_url(s.get("url")) and valid_url(s.get("reviewed_source_url",s.get("url")))
            and all(isinstance(s.get(k),str) and 25<=len(s[k])<=n and
                    len(s[k].split())<=words for k,n,words in
                    (("summary",240,40),("market_takeaway",190,30)))
            and s["summary"]!=s["market_takeaway"])

def same(a,b):
    return (bool(a.get("event_group")) and a.get("event_group")==b.get("event_group")) or same_event(a,b)

def build_morning(stories, as_of, fetch_status=None):
    cutoff=instant(as_of)
    eligible=[]
    if cutoff:
        for s in stories:
            stamp=instant(s.get("observed_time_utc"))
            if (s.get("category") in BEATS and stamp and
                timedelta(0)<=cutoff-stamp<=timedelta(hours=48) and
                not set(s.get("needs_editor_review") or []) & BLOCKED_EDITORIAL_FLAGS):
                eligible.append(s)
    groups={b:[s for s in eligible if s["category"]==b and ready(s)] for b in BEATS}
    # Scarce sectors first, then round robin. No sector quota or duplicate events.
    order=sorted(BEATS,key=lambda b:len(groups[b]))
    selected=[]; counts=Counter()
    for slot in range(3):
        for beat in order:
            if len(selected)>=8 or counts[beat]>slot: continue
            candidate=next((s for s in groups[beat] if not any(same(s,x) for x in selected)),None)
            if candidate:
                selected.append(candidate); counts[beat]+=1
    coverage={}; tasks=[]
    for b,slug in BEATS.items():
        leads=[s for s in eligible if s["category"]==b]
        missing=[s for s in leads if not ready(s) and not any(same(s,x) for x in selected)]
        if missing:
            for s in missing:
                tasks.append({"target":slug,"category":b,"url":s["url"],"title":s["title"],
                              "required_fix":"Read authorized original evidence; return concise summary, market takeaway and reviewed source link."})
        coverage[b]={"selected":counts[b],"recent_leads":len(leads),"pending":len(missing),
                     "status":"omission" if missing else "populated" if counts[b] else
                     "fetch_failure" if (fetch_status or {}).get(b)!="success" else "quiet_day"}
    # Use the existing Reviewer for evidence matching on publisher-dated records.
    # Discovery timestamps cannot be promoted to verified original publication dates.
    records=[]; edition_stories=[]
    for s in eligible:
        if not s.get("publisher_time_verified"): continue
        rec={"url":s["url"],"category":s["category"],"title":s["title"],"publisher":s["source"],
             "source_date":instant(s["observed_time_utc"]).date().isoformat(),
             "observed_time_utc":s["observed_time_utc"],"event_group":s.get("event_group"),
             "material":not ready(s)}
        if ready(s):
            rec.update(reviewed_title=s["title"],reviewed_summary=s["summary"],
                       reviewed_why_it_matters=s["market_takeaway"],
                       facts=" ".join((s["summary"],s.get("key_signal",""))))
        records.append(rec)
        if s in selected:
            edition_stories.append({"source_url":s["url"],"section":s["category"],"title":s["title"],
                                    "publisher":s["source"],"source_date":rec["source_date"],
                                    "summary":s["summary"],"why_it_matters":s["market_takeaway"]})
    report=None
    if cutoff:
        report=review({"edition_date":cutoff.date().isoformat(),"stories":edition_stories},
                      {"as_of":as_of,"records":records,"fetch_status":fetch_status or {}}).model_dump()
    return {"selected_urls":[s["url"] for s in selected],"coverage":coverage,"revision_tasks":tasks,
            "review":report,"status":"needs_revision" if tasks or not cutoff or (report and report["verdict"]=="revise") else "structural_review_complete",
            "publication_approved":False}
