"""Authorized evidence coverage; never drafts, publishes newsletter copy or sends."""
import argparse
import asyncio
import base64
import gzip
import io
from collections import Counter
import json
import os
import zlib
from pathlib import Path
from evidence_fetch import (EvidenceFetcher, AccessError, ERROR_CODES, approved_publishers,
                            check_rights, capture_terms_snapshot, verify_terms_snapshot, private_path, _host, EvidenceError)
from evidence_integrations import ENDPOINTS, probe
from gate7_terms import TermsFetcher, TermsError, family
from primary_feeds import collect_primary, FEEDS, REPORTS
from gate7_smoke import smoke, SMOKE_PAGES
from review_adapters import PRIMARY_DOMAINS, resolve_primary
from review_pipeline import live_fetch_allowed, packet_from_desk, run
from reviewer import BEATS, CRITERIA

def require_manual(env):
    if env.get("CI","").lower() not in ("true","1") or not live_fetch_allowed(env):
        raise RuntimeError("Only the authorized Gate 7 workflow may run live coverage")
    if any(env.get(k) for k in ("DRAFT_MODEL","REVIEWER_MODEL","OPENAI_API_KEY")):
        raise RuntimeError("Model access is forbidden in coverage preview")

TERMS_BUNDLE_KEYS = ("EVIDENCE_TERMS_BUNDLE",) + tuple(
    f"EVIDENCE_TERMS_BUNDLE_{n}" for n in range(2, 13)
)
MAX_TERMS_BYTES = 2_000_000


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate host in terms bundle")
        result[key] = value
    return result


def _merge_terms_bundles(env):
    """Validate all chunks before capture; no host may be supplied twice."""
    merged = {}
    for key in TERMS_BUNDLE_KEYS:
        raw = env.get(key)
        if not raw:
            continue
        try:
            chunk = json.loads(raw, object_pairs_hook=_unique_object)
        except (ValueError, TypeError):
            # Do not leak any secret text, host names or parser context.
            raise ValueError("Invalid or duplicate-key terms bundle") from None
        if not isinstance(chunk, dict):
            raise ValueError("Invalid terms bundle")
        if merged.keys() & chunk.keys():
            raise ValueError("Duplicate host across terms bundles")
        merged.update(chunk)
    return merged


def _decode_terms_snapshot(value):
    """Decode original bytes with a hard output limit, never truncate."""
    if not isinstance(value, str):
        raise ValueError("Invalid terms snapshot")
    compressed = value.startswith("gz:")
    raw = base64.b64decode(value[3:] if compressed else value, validate=True)
    if compressed:
        # read(limit+1) bounds decompressed output even for highly compressible
        # input. Reading to EOF for accepted payloads validates gzip integrity.
        with gzip.GzipFile(fileobj=io.BytesIO(raw), mode="rb") as stream:
            body = stream.read(MAX_TERMS_BYTES + 1)
    else:
        body = raw
    if not 0 < len(body) <= MAX_TERMS_BYTES:
        raise ValueError("Invalid terms snapshot size")
    return body


def import_terms(env, runtime_fetcher=None, outcomes=None):
    grants = approved_publishers()
    bundle = _merge_terms_bundles(env)
    verified = {}
    for host, grant in grants.items():
        if grant["owner_confirmation"] != "confirmed":
            continue
        before = runtime_fetcher.requests if runtime_fetcher else 0
        source = "override" if host in bundle else "runtime" if runtime_fetcher else "none"
        reason = "not_attempted"
        ok = False
        try:
            if host in bundle:
                try:
                    body = _decode_terms_snapshot(bundle[host])
                except (ValueError, TypeError, OSError, EOFError, zlib.error):
                    raise TermsError("invalid_override") from None
            elif runtime_fetcher:
                body = runtime_fetcher.fetch(grant)
            else:
                continue
            try:
                capture_terms_snapshot(host, body)
            except UnicodeError:
                raise TermsError("invalid_encoding") from None
            except EvidenceError as exc:
                raise TermsError("missing_clause" if str(exc) == "Terms clause absent from snapshot"
                                 else "snapshot_invalid") from None
            except OSError:
                raise TermsError("snapshot_write_failed") from None
            ok = verify_terms_snapshot(grant)
            reason = "verified" if ok else "snapshot_verification_failed"
        except TermsError as exc:
            reason = exc.reason
        except (ValueError, TypeError, OSError, AccessError):
            reason = "snapshot_invalid"
        finally:
            verified[host] = ok
            if outcomes is not None:
                outcomes[host] = {"status": "verified" if ok else "blocked",
                                  "reason": reason, "source": source,
                                  "requests": (runtime_fetcher.requests - before) if runtime_fetcher else 0}
    return verified


def primary_records(payload):
    records=[]
    for row in payload.get("articles",[]):
        if not isinstance(row,dict) or row.get("source_class")!="official_agency":
            continue
        if not isinstance(row.get("url"),str): continue
        records.append(dict(row,origin="official_event",observed_time_utc=row.get("observed_time_utc") or row.get("published_utc")))
    return records

async def coverage(desk,official,fetcher,private_output,terms,env,terms_outcomes=None, *, live_primary=False):
    packet=packet_from_desk(desk)
    evidence=packet["evidence"]
    records=evidence["records"]
    pool=records+primary_records(official)
    primary_leads=[]; feed_results={}
    if live_primary:
        primary_leads,feed_results=collect_primary(fetcher,terms,evidence['as_of'])
        pool+=primary_leads
    evidence['primary_feed_records']=primary_leads
    feed_requests=dict(fetcher.request_counts)
    primary_by_category={b:sum(r['category']==b for r in primary_leads) for b in BEATS}
    commercial={b:{'attempted':0,'with_facts':0} for b in BEATS}
    commercial_attempted_hosts=set()
    grants=approved_publishers(fetcher.approved_path)
    categories={b:{"collected":0,"eligible":0,"approved_primary":0,"facts":0,"omission_reasons":Counter()} for b in BEATS}
    domains={h:{"worked":0,"robots_denied":0,"access_error":0,"no_facts":0} for h,g in grants.items() if g["owner_confirmation"]=="confirmed"}
    for s in desk.get("stories",[]):
        if not isinstance(s,dict): continue
        b=s.get("category")
        if b=="Natural Gas & LNG": b="Natural Gas"
        if b in categories: categories[b]["collected"]+=1
    unique=set(); matches=set(); factual=set(); documents=set()
    for r in records:
        url=r["url"]; unique.add(url)
        stats=categories[r["category"]]; stats["eligible"]+=1
        chosen=None
        try:
            if _host(url) in PRIMARY_DOMAINS and r.get("origin") in ("official_rss","regulatory_notice","official_event","edgar_8k","primary_release"):
                check_rights(url,fetcher.policy_path,fetcher.approved_path)
                if not live_primary or terms.get(_host(url)): chosen=url
        except AccessError:
            pass
        if chosen is None:
            chosen=resolve_primary(r,pool,approved_path=fetcher.approved_path,verified_terms=terms if live_primary else None)
        if not chosen or _host(chosen) not in domains:
            stats["omission_reasons"]["no_approved_primary_match"]+=1
            host=_host(url)
            # Approved trade publishers are original-source evidence only, not
            # primary matches. Bound expensive five-minute hosts to one lead.
            if live_primary and host in {"oilprice.com","world-nuclear-news.org","gcaptain.com"} and terms.get(host) and host not in commercial_attempted_hosts:
                try: check_rights(url,fetcher.policy_path,fetcher.approved_path)
                except AccessError: continue
                commercial_attempted_hosts.add(host)
                commercial[r["category"]]["attempted"]+=1
                e=fetcher.fetch(url); r.update(e)
                if e.get("evidence_status")=="available" and e.get("facts"):
                    commercial[r["category"]]["with_facts"]+=1
                    domains[host]["worked"]+=1
                    r["source_date"]=e.get("publication_date")
                else:
                    code=(e.get("access_error") or {}).get("code")
                    domains[host]["robots_denied" if code=="robots_denied" else "no_facts" if code=="no_facts" else "access_error"]+=1
            continue
        matches.add(url); documents.add(chosen); stats["approved_primary"]+=1
        if terms_outcomes is not None and not terms.get(_host(chosen), False):
            domains[_host(chosen)]["access_error"]+=1
            stats["omission_reasons"]["rights_policy_unavailable"]+=1
            continue
        e=fetcher.fetch(url,alternative_url=None if chosen==url else chosen)
        # Rolling report facts must still refer to the release matched by date.
        matched=next((item for item in primary_leads if item["url"]==chosen and item.get("report_type")),None)
        if matched and e.get("evidence_status")=="available" and (not e.get("publication_date_verified") or e.get("publication_date")!=matched["publication_date"]):
            domains[_host(chosen)]["access_error"]+=1
            stats["omission_reasons"]["rights_policy_unavailable"]+=1
            continue
        r.update(e)
        code=(e.get("access_error") or {}).get("code")
        if e.get("evidence_status")=="available" and e.get("facts"):
            stats["facts"]+=1; factual.add(url); outcome="worked"; reason="no_drafting_model"
            r["source_date"]=e.get("publication_date")
        elif code=="robots_denied":
            outcome="robots_denied"; reason=code
        elif code=="no_facts":
            outcome="no_facts"; reason=code
        else:
            outcome="access_error"; reason=code if code in ERROR_CODES else "unknown_error"
        domains[_host(chosen)][outcome]+=1
        stats["omission_reasons"][reason]+=1
    for stats in categories.values():
        stats["omission_reasons"]["excluded_invalid_or_duplicate"]=stats["collected"]-stats["eligible"]
    # No model, no revisions, no transport to email recipients.
    result=await run(packet["edition"],evidence,private_output,mode="preview",max_rounds=0,
                     behavior="skip",force=False,model=None,send=None,notify=None,fetcher=fetcher,draft_env={})
    report=json.loads((private_output/"review_v0.json").read_text())
    story_requests={h:n-feed_requests.get(h,0) for h,n in fetcher.request_counts.items() if n>feed_requests.get(h,0)}
    smoke_results=smoke(fetcher,terms) if live_primary else {}
    integrations={name:probe(name,fetcher,env) for name in ENDPOINTS}
    return {"schema_version":1,"categories":categories,"domains":domains,
            "terms_verified":{h:bool(terms.get(h)) for h in domains},
            "unique_eligible_urls":len(unique),"unique_urls_with_primary":len(matches),
            "unique_primary_documents":len(documents),"unique_urls_with_facts":len(factual),
            "approved_primary_share":len(matches)/len(unique) if unique else None,
            "story_requests":story_requests,"integrations":integrations,
            "primary_feeds":feed_results,"primary_leads_by_category":primary_by_category,
            "primary_feed_requests":sum(feed_requests.values()),"commercial":commercial,"smoke":smoke_results,
            "total_requests":sum(fetcher.request_counts.values()),
            "reviewer_scores":{k:report["scores"][k]["score"] for k in CRITERIA},
            "category_status":{b:report["category_status"][b] for b in BEATS},
            "reviewer_verdict":report["verdict"],"decision":result["decision"],"sent":result["sent"],
            "draft_model_calls":result["draft_model_calls"],"reviewer_model_calls":result["reviewer_model_calls"]}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--desk",type=Path,required=True); p.add_argument("--official",type=Path,required=True)
    p.add_argument("--articles",type=Path,required=True)
    p.add_argument("--private-output",type=Path,required=True); p.add_argument("--status",type=Path,required=True)
    a=p.parse_args()
    require_manual(os.environ)
    status=private_path(a.status); output=private_path(a.private_output)
    if status==output or output in status.parents: raise RuntimeError("Status must be separate from private output")
    terms_outcomes={}
    runtime=TermsFetcher()
    terms=import_terms(os.environ, runtime_fetcher=runtime, outcomes=terms_outcomes)
    official=json.loads(a.official.read_text())
    official["articles"]+=json.loads(a.articles.read_text()).get("articles",[])
    fetcher=EvidenceFetcher(max_wait=300)
    # Honor the same interval across the terms/evidence boundary for same-family hosts.
    for host,grant in approved_publishers().items():
        try: root=family(grant["permission_reference"])
        except TermsError: continue
        if root in runtime.next_at and (host==root or host.endswith("."+root)):
            fetcher.next_at[host]=runtime.next_at[root]
    data=asyncio.run(coverage(json.loads(a.desk.read_text()),official,
                             fetcher,output,terms,os.environ,terms_outcomes,live_primary=True))
    data["terms_capture"]=terms_outcomes
    data["terms_requests"]=sum(x["requests"] for x in terms_outcomes.values())
    from gate7_status import validate_status, run_metadata
    data.update(run_metadata(os.environ))
    validate_status(data)
    status.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
    print("Coverage status created; private evidence excluded.")

if __name__=="__main__":
    main()
