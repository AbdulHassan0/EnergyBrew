"""Gate 5 behavior tests: recorded HTTP and stub models, no live calls."""
import asyncio
import copy
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from evidence_fetch import EvidenceFetcher, check_rights, AccessError
from reviewer import BEATS, review
from review_adapters import revise, assemble
from review_pipeline import run
from test_evidence_fetch import Replay, ORIGINAL, ALT

ENV={"DRAFT_MODEL":"stub-draft","REVIEWER_MODEL":"stub-review"}
ASOF="2026-12-01T07:00:00+00:00"
OBS="2026-12-01T05:00:00+00:00"

def lead(url=ORIGINAL,beat="Natural Gas",**kw):
    return dict({"url":url,"category":beat,"title":"Reported gas production",
                 "observed_time_utc":OBS,"material":True},**kw)

def packet(records):
    return {"as_of":ASOF,"records":records,"fetch_status":{b:"success" for b in BEATS}}

def edition(stories=None):
    return {"edition_date":"2026-12-01","stories":stories or [],"status":"draft"}

def stub(model,messages,key):
    facts=json.loads(messages[1]["content"])["facts"]
    a,b=facts[:2]
    return {"title":a["text"],"summary":a["text"],"why_it_matters":b["text"],
            "fact_citations":{"title":[[a["id"]]],"summary":[[a["id"]]],"why_it_matters":[[b["id"]]]}}

def story(url,beat,title,group=None,**kw):
    return dict({"source_url":url,"section":beat,"title":title,"source_title":title,
                 "event_group":group,"observed_time_utc":OBS,"publisher":"Example",
                 "material":True},**kw)

class RevisionTests(unittest.TestCase):
    def test_end_to_end_omission_repaired(self):
        d=edition();e=packet([lead()])
        initial=review(d,e)
        self.assertEqual(initial.category_status["Natural Gas"],"omission")
        self.assertTrue(initial.issues)
        client=Mock(side_effect=stub); replay=Replay()
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"run"
            result=asyncio.run(run(d,e,out,fetcher=replay.fetcher(),draft_client=client,draft_env=ENV,max_rounds=1))
            final=json.loads((out/"final.json").read_text())
            rereview=json.loads((out/"review.json").read_text())
            self.assertEqual(rereview["verdict"],"approve")
            self.assertEqual(rereview["category_status"]["Natural Gas"],"populated")
            self.assertEqual(final["stories"][0]["reviewed_summary"],final["stories"][0]["summary"])
            self.assertEqual(result["draft_model_calls"],1)
            self.assertEqual(result["reviewer_model_calls"],0)
            self.assertEqual(len(replay.calls),2)
            self.assertFalse(result["sent"])
        client.assert_called_once()
        self.assertNotIn("facts",e["records"][0])

    def test_end_to_end_unavailable_preserves_issue(self):
        d=edition();e=packet([lead()])
        before=review(d,e)
        client=Mock(side_effect=stub)
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"run"
            result=asyncio.run(run(d,e,out,fetcher=Replay("forbidden").fetcher(),draft_client=client,draft_env=ENV,max_rounds=1))
            final=json.loads((out/"final.json").read_text())
            report=json.loads((out/"review.json").read_text())
            self.assertEqual(final["stories"],[])
            self.assertIn(report["category_status"]["Natural Gas"],("omission","fetch_failure"))
            self.assertTrue({i.id for i in before.issues} <= {i["id"] for i in report["issues"]})
            self.assertEqual(result["draft_model_calls"],0)
            self.assertEqual(result["reviewer_model_calls"],0)
        client.assert_not_called()

    def test_normal_run_model_attempts_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            result=asyncio.run(run(edition(),packet([]),Path(tmp)/"run",max_rounds=1))
            self.assertEqual((result["draft_model_calls"],result["reviewer_model_calls"]),(0,0))

    def test_concurrent_independent_categories_and_no_unrelated_fetch(self):
        barrier=threading.Barrier(2,timeout=5)
        calls=[]
        class ParallelFetcher:
            def fetch(self,url,**kw):
                calls.append(url)
                barrier.wait()
                return Replay().fetcher().fetch(url)
        d=edition();e=packet([lead(),lead(ALT,"LNG"),lead("https://www.nrc.gov/unrelated","Power & Electricity",material=False)])
        with tempfile.TemporaryDirectory() as tmp:
            result=asyncio.run(run(d,e,Path(tmp)/"run",fetcher=ParallelFetcher(),draft_client=Mock(side_effect=stub),draft_env=ENV,max_rounds=1))
            self.assertEqual(result["draft_model_calls"],2)
        self.assertCountEqual(calls,[ORIGINAL,ALT])

    def test_no_model_output_omits(self):
        change=asyncio.run(revise(BEATS["Natural Gas"],"gas",edition(),[],packet([lead()]),
                                  fetcher=Replay().fetcher(),client=Mock(return_value={}),env=ENV))
        self.assertEqual(change["stories"],[])
        self.assertEqual(change["model_calls"],1)
        self.assertEqual(change["omissions"][0]["reason"],"no_model_output")

class AllocationTests(unittest.TestCase):
    def test_opec_distinct_backfill(self):
        oil=story("https://example.org/oil","Oil & Energy","OPEC cuts production quotas", "opec")
        geo=story("https://example.org/geo","Geopolitics","OPEC cuts production quotas","opec")
        alt=story("https://example.org/alt","Geopolitics","Sanctions restrict tanker access","sanctions")
        out=asyncio.run(assemble(edition([geo,alt,oil]),{}))
        self.assertEqual({s["source_url"] for s in out["stories"]},{oil["source_url"],alt["source_url"]})
        self.assertEqual(len(out["allocation"]["duplicates"]),1)

    def test_opec_without_backfill_honest_omission(self):
        oil=story("https://example.org/oil","Oil & Energy","OPEC cuts production quotas","opec")
        geo=story("https://example.org/geo","Geopolitics","OPEC cuts production quotas","opec")
        out=asyncio.run(assemble(edition([geo,oil]),{}))
        self.assertEqual([s["section"] for s in out["stories"]],["Oil & Energy"])
        self.assertIn("Geopolitics",out["allocation"]["omissions"])

    def test_same_event_without_explicit_group(self):
        title="OPEC ministers agree output cuts extending existing production quotas"
        a=story("https://example.org/a","Oil & Energy",title)
        b=story("https://example.org/b","Geopolitics",title)
        out=asyncio.run(assemble(edition([a,b]),{}))
        self.assertEqual(len(out["stories"]),1)

    def test_cap_scarce_and_material_first(self):
        rows=[story("https://example.org/a"+str(i),"Natural Gas","Gas development "+str(i),str(i),priority=i) for i in range(10)]
        rows.append(story("https://example.org/lng","LNG","LNG delivery contracts","lng"))
        out=asyncio.run(assemble(edition(rows),{},cap=2))
        self.assertEqual({s["source_url"] for s in out["stories"]},{"https://example.org/a9","https://example.org/lng"})

    def test_approval_reset_and_provenance(self):
        s=story("https://example.org/a","Natural Gas","Gas development",source_kind="alternative",
                reviewed_source_url="https://example.org/alt",facts_checked=True)
        d=edition([s]);d["status"]="approved";d["approval"]={"editor":"example"}
        out=asyncio.run(assemble(d,{}))
        self.assertEqual(out["status"],"draft");self.assertEqual(out["approval"],{})
        self.assertFalse(out["stories"][0]["facts_checked"])
        self.assertEqual(out["stories"][0]["reviewed_source_url"],"https://example.org/alt")

class PublisherTests(unittest.TestCase):
    def test_empty_registry_no_new_permission(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"sources.json";path.write_text(json.dumps({"schema_version":2,"publishers":[]}))
            with self.assertRaises(AccessError):check_rights("https://publisher.example/article",approved_path=path)
            self.assertTrue(check_rights(ORIGINAL,approved_path=path))

    def test_user_grant_and_block_precedence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"sources.json"
            path.write_text(json.dumps({"schema_version":2,"publishers":[
                {"host":h,"publisher":"Synthetic publisher","permission_reference":"https://publisher.example/terms","approved_by_user":True,
                 "clause":"Synthetic permission","licence_name":"Synthetic licence","attribution_required":"Synthetic credit",
                 "path_allow":["/*"],"path_deny":[],"min_interval_seconds":2,"max_words_per_page":150,
                 "tier":"A","owner_confirmation":"confirmed","access_mode":"html"}
                for h in ("publisher.example","ogj.com")]}))
            replay=Replay()
            f=EvidenceFetcher(transport=replay,clock=lambda:replay.now,sleeper=replay.sleep,approved_path=path)
            self.assertEqual(f.fetch("https://publisher.example/article")["evidence_status"],"available")
            n=len(replay.calls)
            self.assertEqual(f.fetch("https://ogj.com/article")["access_error"]["code"],"rights_blocked")
            self.assertEqual(len(replay.calls),n)
