"""Local/private review orchestration. Existing human and SMTP gates remain authoritative."""
from __future__ import annotations
import argparse, asyncio, copy, csv, json, os
from pathlib import Path
from datetime import datetime, timezone
from reviewer import BEATS, CRITERIA, digest, review
from evidence_fetch import EvidenceFetcher, private_path
from review_adapters import revise as default_revise, assemble, model_review, smtp_notice
from newsletter import render_html, render_text, validate_approved, EditorialError

def save(path,obj):
    path.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
def decision(report, *, empty, behavior, force=False):
    if behavior not in ("send_quiet_edition","skip","notify_only"): raise ValueError("Invalid ALL_EMPTY_BEHAVIOR")
    if any(i.severity=="blocker" for i in report.issues) and not force: return "block"
    if empty and behavior!="send_quiet_edition": return behavior
    return "publish"

async def run(edition,evidence,output,*,mode="from-json",threshold=4,max_rounds=2,behavior="send_quiet_edition",force=False,revise=default_revise,editor=assemble,send=None,notify=None,model=None,fetcher=None,draft_client=None,draft_env=None,story_cap=8):
    if mode not in ("full","preview","dry-run","from-json"): raise ValueError("Invalid mode")
    if type(max_rounds) is not int or not 0<=max_rounds<=10: raise ValueError("Invalid revision cap")
    output=private_path(output); output.mkdir(parents=True,exist_ok=False,mode=0o700)
    draft=copy.deepcopy(edition); frozen=copy.deepcopy(evidence)
    draft_calls=0; reviewer_calls=0
    if fetcher is None and os.getenv("CI","").lower() not in ("true","1"):
        fetcher=EvidenceFetcher()
    save(output/"evidence.json",frozen)
    save(output/"draft_v0.json",draft)
    for round_no in range(max_rounds+1):
        report=review(draft,frozen,threshold=threshold)
        if model:
            report=await asyncio.to_thread(model_review,draft,frozen,report,model)
            reviewer_calls+=1
        save(output/f"review_v{round_no}.json",report.model_dump())
        if report.verdict=="approve" or round_no==max_rounds or revise is None: break
        targets={}
        for item in report.issues:
            if item.severity!="minor": targets.setdefault(item.target,[]).append(item.model_dump())
        if not targets: break
        async def one(target,issues):
            prompt=Path(__file__).with_name("agents")/(target+".md")
            original=prompt.read_text(encoding="utf-8") if prompt.exists() else "Assemble source-reviewed sector drafts without inventing facts."
            args=(target,original,copy.deepcopy(draft),issues,copy.deepcopy(frozen))
            if revise is default_revise:
                return target,await revise(*args,fetcher=fetcher,client=draft_client,env=draft_env)
            return target,await revise(*args)
        changes=dict(await asyncio.gather(*(one(k,v) for k,v in targets.items())))
        if editor is None: raise ValueError("Revision requires editor reassembly callback")
        updates={(r['url'],r['category']):r for v in changes.values() for r in v.get('evidence_updates',[])}
        frozen['records']=[updates.get((r.get('url'),r.get('category')),r) for r in frozen['records']]
        draft_calls+=sum(v.get('model_calls',0) for v in changes.values())
        save(output/f'evidence_v{round_no+1}.json',frozen)
        draft=await editor(copy.deepcopy(draft),changes,cap=story_cap) if editor is assemble else await editor(copy.deepcopy(draft),changes)
        save(output/f"draft_v{round_no+1}.json",draft)
    action=decision(report,empty=not draft["stories"],behavior=behavior,force=force)
    warnings=[b for b,s in report.category_status.items() if s=="fetch_failure"]
    draft["category_notes"]={b:("No material developments." if s=="quiet_day" else "Source coverage incomplete." ) for b,s in report.category_status.items() if s in ("quiet_day","fetch_failure")}
    save(output/"final.json",draft)
    save(output/"review.json",report.model_dump())
    with (output/"scores.csv").open("w",newline="",encoding="utf-8") as f:
        writer=csv.writer(f); writer.writerow(["edition_date","round","verdict",*CRITERIA,*BEATS])
        for n in range(round_no+1):
            row=json.loads((output/f"review_v{n}.json").read_text())
            writer.writerow([draft["edition_date"],n,row["verdict"],*[row["scores"][k]["score"] for k in CRITERIA],*[row["category_status"][k] for k in BEATS]])
    result={"decision":action,"mode":mode,"rounds":round_no,"sent":False,"fetch_warnings":warnings,"draft_sha256":digest(draft),"evidence_sha256":digest(frozen),"forced":force,"draft_model_calls":draft_calls,"reviewer_model_calls":reviewer_calls}
    save(output/"decision.json",result)
    if mode in ("preview","dry-run","from-json"):
        (output/"preview.html").write_text(render_html(draft,preview=True),encoding="utf-8")
        (output/"preview.txt").write_text(render_text(draft,preview=True),encoding="utf-8")
    elif action=="publish" and send is not None:
        validate_approved(draft)
        await send(draft)
        result["sent"]=True
        save(output/"decision.json",result)
    if mode=="full" and notify is not None and (warnings or report.issues or action=="notify_only"):
        await notify(result,report.model_dump())
    save(output/"decision.json",result)
    return result

def main():
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=("full","preview","dry-run","from-json"))
    p.add_argument("--input",type=Path,required=True,help="Private JSON with edition and evidence")
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--threshold",type=int,default=int(os.getenv("REVIEW_THRESHOLD","4")))
    p.add_argument("--max-rounds",type=int,default=int(os.getenv("REVIEW_MAX_ROUNDS","2")))
    p.add_argument("--all-empty-behavior",default=os.getenv("ALL_EMPTY_BEHAVIOR","send_quiet_edition"))
    p.add_argument("--force-publish",action="store_true")
    p.add_argument("--reviewer-model",default=os.getenv("REVIEWER_MODEL"))
    p.add_argument("--send-test",action="store_true",help="Full mode only; existing approved single-mailbox gate")
    a=p.parse_args(); packet=json.loads(a.input.read_text(encoding="utf-8"))
    if a.send_test and a.mode!="full": p.error("--send-test requires full mode")
    async def send(draft):
        from newsletter_delivery import deliver_test
        await asyncio.to_thread(deliver_test,draft,evidence=packet["evidence"],force=a.force_publish)
    async def notify(result,report):
        await asyncio.to_thread(smtp_notice,result,report)
    result=asyncio.run(run(packet["edition"],packet["evidence"],a.out,mode=a.mode,threshold=a.threshold,max_rounds=a.max_rounds,behavior=a.all_empty_behavior,force=a.force_publish,model=a.reviewer_model,send=send if a.send_test else None,notify=notify if a.mode=="full" and os.getenv("NEWSLETTER_REVIEW_TO") else None))
    print(json.dumps(result)); return int(result["decision"]=="block")
if __name__=="__main__": raise SystemExit(main())
