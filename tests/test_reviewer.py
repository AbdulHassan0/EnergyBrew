"""Reviewer v2 handoff regression tests; all source and model data are synthetic."""
import asyncio
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

from evidence_fetch import _numbers
from reviewer import BEATS, review, validate_report
from review_adapters import model_review
from review_pipeline import run, decision


def fact(url,text):
    return {"id":hashlib.sha256((url+"\n"+text).encode()).hexdigest()[:24],
            "text":text,"numbers":_numbers(text)}


def fixture():
    b="Natural Gas"
    url="https://example.org/gas"
    spans=["Natural gas supply reaches 10 Bcf/d.",
           "Natural gas supply reached 10 Bcf/d, according to the reported measurement for the current period.",
           "The measured 10 Bcf/d supply level provides a reference for regional gas balances."]
    facts=[fact(url,t) for t in spans]
    story={"section":b,"title":spans[0].rstrip("."),"summary":spans[1],"why_it_matters":spans[2],
           "source_url":url,"reviewed_source_url":url,"source_kind":"original",
           "source_date":"2026-12-01","publisher":"Example",
           "fact_citations":{k:[[f["id"]]] for k,f in zip(("title","summary","why_it_matters"),facts)}}
    record={"url":url,"category":b,"title":story["title"],"facts":facts,
            "source_date":story["source_date"],"observed_time_utc":"2026-12-01T06:00:00+00:00",
            "publisher":"Example","material":True,"original_url":url,
            "reviewed_source_url":url,"source_kind":"original","publication_date":"2026-12-01",
            "publication_date_verified":True,"publication_date_basis":"publisher_metadata",
            "fetched_at_utc":"2026-12-01T06:30:00+00:00","access_error":None,"evidence_status":"available",
            **{"reviewed_"+k:story[k] for k in ("title","summary","why_it_matters")}}
    return {"edition_date":"2026-12-01","stories":[story],"status":"draft"}, {
        "as_of":"2026-12-01T07:00:00+00:00","records":[record],"fetch_status":{b:"success" for b in BEATS}}


class ReviewerTests(unittest.TestCase):
    def test_clean_and_quiet(self):
        d,e=fixture();r=review(d,e);self.assertEqual(r.verdict,"approve");self.assertEqual(r.category_status["LNG"],"quiet_day")

    def test_wrong_number_and_unit(self):
        for text in ("11 Bcf/d","10 MMcf/d","10 bcf/d","10.0 Bcf/d"):
            d,e=fixture();d["stories"][0]["summary"]=text
            self.assertTrue(any(x.severity=="blocker" and "numeric" in x.problem for x in review(d,e).issues))

    def test_scope_and_duplicate(self):
        d,e=fixture();d["stories"].append(dict(d["stories"][0],section="LNG"))
        r=review(d,e);self.assertTrue(any("Duplicate" in x.problem for x in r.issues));self.assertTrue(any("scope" in x.problem for x in r.issues))

    def test_omission(self):
        d,e=fixture();d["stories"]=[];self.assertEqual(review(d,e).category_status["Natural Gas"],"omission")

    def test_fetch_failure(self):
        d,e=fixture();e["fetch_status"]["LNG"]="failed";r=review(d,e);self.assertEqual(r.category_status["LNG"],"fetch_failure");self.assertEqual(r.verdict,"approve")

    def test_empty(self):
        d,e=fixture();d["stories"]=[];e["records"]=[];r=review(d,e)
        for policy,expected in (("skip","skip"),("notify_only","notify_only"),("send_quiet_edition","publish")):
            self.assertEqual(decision(r,empty=True,behavior=policy),expected)

    def test_revision_and_cap(self):
        d,e=fixture();d["stories"][0]["summary"]="Wrong 99 Bcf/d"
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            blocked=asyncio.run(run(d,e,p/"blocked",max_rounds=0))
            self.assertEqual(blocked["decision"],"block")
            from test_evidence_fetch import Replay, ORIGINAL
            replay=Replay()
            packet=replay.fetcher().fetch(ORIGINAL)
            r=e["records"][0];r.update(url=ORIGINAL,original_url=ORIGINAL,reviewed_source_url=ORIGINAL,
                source_date=packet["publication_date"],publisher=packet["publisher"],**{
                    k:v for k,v in packet.items() if k not in ("original_url","reviewed_source_url","publisher")})
            s=d["stories"][0];s.update(source_url=ORIGINAL,reviewed_source_url=ORIGINAL,source_date=packet["publication_date"],publisher=packet["publisher"])
            from unittest.mock import Mock
            f,g=packet["facts"]
            brief={"title":f["text"],"summary":f["text"],"why_it_matters":g["text"],
                "fact_citations":{"title":[[f["id"]]],"summary":[[f["id"]]],"why_it_matters":[[g["id"]]]}}
            fixed=asyncio.run(run(d,e,p/"fixed",fetcher=Replay().fetcher(),draft_client=Mock(return_value=brief),
                draft_env={"DRAFT_MODEL":"stub-draft","REVIEWER_MODEL":"stub-review"}))
            self.assertEqual(fixed["decision"],"publish");self.assertEqual(fixed["rounds"],1);self.assertFalse(fixed["sent"])
            self.assertTrue((p/"fixed/review_v1.json").exists())

    def test_handoff_independent_facts_not_reviewed_copy(self):
        d,e=fixture()
        for key in ("title","summary","why_it_matters"):
            e["records"][0]["reviewed_"+key]="Unrelated draft text"
        self.assertEqual(review(d,e).verdict,"approve")
        d["stories"][0]["summary"]="Natural gas supply reached 99 Bcf/d."
        e["records"][0]["reviewed_summary"]=d["stories"][0]["summary"]
        self.assertEqual(review(d,e).verdict,"revise")

    def test_handoff_date_and_publisher_mismatch(self):
        for key,value in (("source_date","2026-11-30"),("publisher","Wrong publisher"),
                          ("reviewed_source_url","https://example.org/unread"),("source_kind","alternative")):
            d,e=fixture();d["stories"][0][key]=value
            with self.subTest(field=key):
                self.assertTrue(any(i.severity=="blocker" for i in review(d,e).issues))

    def test_handoff_stale_and_unverified_dates(self):
        d,e=fixture();r=e["records"][0];r["publication_date_verified"]=False
        r["publication_date"]=None;r["publication_date_basis"]="not_verified"
        self.assertTrue(any("date" in i.problem.lower() and i.severity=="blocker" for i in review(d,e).issues))
        d,e=fixture();e["records"][0]["observed_time_utc"]="2026-11-20T00:00:00+00:00"
        self.assertTrue(any("Stale" in i.problem for i in review(d,e).issues))

    def test_handoff_qualitative_claim_reversal(self):
        d,e=fixture();d["stories"][0]["summary"]="Natural gas supply did not reach 10 Bcf/d."
        report=review(d,e)
        self.assertTrue(any("Qualitative" in i.problem and i.severity=="blocker" for i in report.issues))
        self.assertEqual(report.category_status["Natural Gas"],"omission")

    def test_handoff_missing_fact_ids(self):
        d,e=fixture();d["stories"][0].pop("fact_citations")
        self.assertTrue(any("fact IDs" in i.problem and i.severity=="blocker" for i in review(d,e).issues))

    def test_handoff_each_sentence_and_cited_fact_only(self):
        d,e=fixture();s=d["stories"][0]
        s["summary"]+=" A second claim is not cited."
        self.assertTrue(any("Every sentence" in i.problem for i in review(d,e).issues))
        d,e=fixture();d["stories"][0]["fact_citations"]["summary"]=[["unknown-fact"]]
        self.assertTrue(any("fact IDs" in i.problem for i in review(d,e).issues))

    def test_handoff_headline_only_cannot_ground_numbers(self):
        d,e=fixture();e["records"][0]["facts"]=[]
        r=review(d,e)
        self.assertTrue(any("numeric" in i.problem and i.severity=="blocker" for i in r.issues))
        self.assertEqual(r.category_status["Natural Gas"],"omission")

    def test_handoff_model_cannot_clear_blockers_or_coverage(self):
        d,e=fixture();d["stories"][0]["summary"]="Wrong 99 Bcf/d"
        e["fetch_status"]["LNG"]="failed"
        baseline=review(d,e)
        forged=baseline.model_dump()
        forged["issues"]=[]
        forged["verdict"]="approve"
        forged["category_status"]={b:"quiet_day" for b in BEATS}
        for s in forged["scores"].values(): s["score"]=5
        response=MagicMock()
        response.__enter__.return_value=response
        response.read.return_value=json.dumps({"choices":[{"message":{"content":json.dumps(forged)}}]})
        with patch.dict("os.environ",{"OPENAI_API_KEY":"unit-test-not-a-real-key"}), patch("review_adapters.urlopen",return_value=response) as client:
            result=model_review(d,e,baseline,"stub-reviewer")
        client.assert_called_once()
        self.assertEqual(result.verdict,"revise")
        self.assertEqual(result.category_status,baseline.category_status)
        self.assertEqual({i.id for i in result.issues},{i.id for i in baseline.issues})


    def test_span_verbatim_accepted(self):
        d,e=fixture()
        self.assertEqual(review(d,e).verdict,"approve")

    def test_span_changed_figure_rejected(self):
        d,e=fixture();d["stories"][0]["summary"]=d["stories"][0]["summary"].replace("10 Bcf/d","11 Bcf/d")
        self.assertTrue(any(i.severity=="blocker" and "numeric" in i.problem for i in review(d,e).issues))

    def test_span_changed_unit_rejected(self):
        d,e=fixture();d["stories"][0]["summary"]=d["stories"][0]["summary"].replace("10 Bcf/d","10 MMcf/d")
        self.assertTrue(any(i.severity=="blocker" and "numeric" in i.problem for i in review(d,e).issues))

    def test_span_direction_reversal_rejected(self):
        d,e=fixture();r=e["records"][0];s=d["stories"][0]
        original="Natural gas supply rose to 10 Bcf/d during the current reporting period."
        f=fact(r["url"],original);r["facts"][1]=f
        s["summary"]=original;s["fact_citations"]["summary"]=[[f["id"]]]
        self.assertEqual(review(d,e).verdict,"approve")
        s["summary"]=original.replace("rose","fell")
        self.assertTrue(any(i.severity=="blocker" and "Qualitative" in i.problem for i in review(d,e).issues))

    def test_strict_review_schema_rejects_extra_and_coerced_score(self):
        d,e=fixture();report=review(d,e).model_dump()
        report["unexpected"]=True
        with self.assertRaises(ValueError): validate_report(report)
        report=review(d,e).model_dump();report["scores"]["accuracy"]["score"]="5"
        with self.assertRaises(ValueError): validate_report(report)
