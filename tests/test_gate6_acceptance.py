"""Gate 6 numbered acceptance gaps: offline callbacks only, never real delivery or models."""
import asyncio
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

from morning_review import ready
from reviewer import BEATS, digest, review
from review_pipeline import decision, run
from site_builder import build_data
from test_evidence_fetch import Replay
from test_reviewer import fixture
from test_gate6_handoff import fixture as projection_fixture
from test_morning_review import story as research_story


def execute(draft, evidence, output, **kwargs):
    return asyncio.run(run(draft, evidence, output, fetcher=Replay().fetcher(),
                           draft_env={}, model=None, **kwargs))


class Gate6AcceptanceTests(unittest.TestCase):
    def test_clean_first_pass_no_revision(self):
        d,e=fixture()
        revise=AsyncMock(side_effect=AssertionError("clean edition must not revise"))
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"run"
            result=execute(d,e,out,revise=revise,mode="preview")
            self.assertEqual(result["rounds"],0)
            self.assertEqual(result["decision"],"publish")
            self.assertEqual(json.loads((out/"review.json").read_text())["verdict"],"approve")
            self.assertFalse((out/"review_v1.json").exists())
            self.assertFalse(result["sent"])
        revise.assert_not_called()

    def test_missing_material_targets_only_affected_sector(self):
        d,e=fixture()
        correct=copy.deepcopy(d["stories"][0])
        d["stories"]=[]
        called=[]
        async def revise(target,prompt,draft,issues,evidence):
            called.append(target)
            self.assertTrue(issues)
            self.assertTrue(all(i["location"]=="Natural Gas" for i in issues))
            return {"section":"Natural Gas","stories":[correct],"model_calls":0}
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"run"
            result=execute(d,e,out,revise=revise,max_rounds=1)
            first=json.loads((out/"review_v0.json").read_text())
            last=json.loads((out/"review_v1.json").read_text())
            final=json.loads((out/"final.json").read_text())
            self.assertEqual(first["category_status"]["Natural Gas"],"omission")
            self.assertEqual(last["verdict"],"approve")
            self.assertEqual(last["issues"],[])
            self.assertEqual(last["category_status"]["Natural Gas"],"populated")
            self.assertEqual(len(final["stories"]),1)
            self.assertEqual(final["stories"][0]["source_url"],correct["source_url"])
            self.assertEqual(final["stories"][0]["summary"],correct["summary"])
            self.assertEqual(final["stories"][0]["why_it_matters"],correct["why_it_matters"])
            self.assertIn("allocation",final)
            self.assertEqual(result["rounds"],1)
        self.assertEqual(called,[BEATS["Natural Gas"]])

    def test_new_error_detected_after_revision(self):
        d,e=fixture()
        revised=copy.deepcopy(d["stories"][0])
        revised["publisher"]="Wrong publisher"
        d["stories"][0]["summary"]="Wrong 99 Bcf/d"
        async def revise(*args):
            return {"section":"Natural Gas","stories":[revised],"model_calls":0}
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"run"
            result=execute(d,e,out,revise=revise,max_rounds=1)
            before=json.loads((out/"review_v0.json").read_text())["issues"]
            after=json.loads((out/"review_v1.json").read_text())["issues"]
            self.assertTrue(any("numeric" in i["problem"] for i in before))
            self.assertFalse(any("numeric" in i["problem"] for i in after))
            self.assertTrue(any(i["problem"]=="Publisher mismatch" and i["severity"]=="blocker"
                                and i["id"] not in {x["id"] for x in before} for i in after))
            self.assertEqual(result["decision"],"block")

    def test_blocker_after_revision_cap_never_sends(self):
        d,e=fixture()
        d["stories"][0]["summary"]="Wrong 99 Bcf/d"
        async def revise(target,prompt,draft,issues,evidence):
            return {"section":"Natural Gas","stories":draft["stories"],"model_calls":0}
        send=AsyncMock(side_effect=AssertionError("blocked edition must never send"))
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"run"
            result=execute(d,e,out,revise=revise,max_rounds=2,mode="full",send=send)
            self.assertEqual(result["rounds"],2)
            self.assertEqual(result["decision"],"block")
            self.assertFalse(result["sent"])
            report=json.loads((out/"review.json").read_text())
            self.assertTrue(any(i["severity"]=="blocker" for i in report["issues"]))
        send.assert_not_called()

    def test_major_decision_and_preview_publication_policy(self):
        d,e=fixture()
        d["stories"]=[]
        report=review(d,e)
        self.assertTrue(any(i.severity=="major" for i in report.issues))
        self.assertFalse(any(i.severity=="blocker" for i in report.issues))
        for behavior,expected in (("skip","skip"),("notify_only","notify_only"),
                                  ("send_quiet_edition","publish")):
            self.assertEqual(decision(report,empty=True,behavior=behavior),expected)
            # Existing nonempty policy is fixed, not a separate configurable major policy.
            self.assertEqual(decision(report,empty=False,behavior=behavior),"publish")
        desk,final,r,receipt=projection_fixture()
        r["verdict"]="revise"
        r["issues"]=[dict(id="major",severity="major",target="editor",location="stories[0]",
                          problem="Takeaway repeats summary",evidence="fixture",required_fix="Revise")]
        blocked=build_data(desk,final=final,report=r,receipt=dict(receipt,review_sha256=digest(r)))
        self.assertEqual(blocked["reviewed_stories"],[])
        self.assertEqual(blocked["morning_review"]["status"],"review_blocked")
        r["issues"][0]["problem"]="Material fetched development omitted"
        allowed=build_data(desk,final=final,report=r,receipt=dict(receipt,review_sha256=digest(r)))
        self.assertEqual(len(allowed["reviewed_stories"]),len(final["stories"]))
        self.assertFalse(allowed["morning_review"]["publication_approved"])

    def test_missing_brief_fields_not_ready_or_projectable(self):
        for field,final_field in (("summary","summary"),("market_takeaway","why_it_matters")):
            with self.subTest(field=field):
                lead=research_story("Natural Gas","gas","gas")
                self.assertTrue(ready(lead))
                lead.pop(field)
                self.assertFalse(ready(lead))
                desk,f,r,d=projection_fixture()
                f["stories"][0][final_field]=""
                with self.assertRaisesRegex(ValueError,"Unsafe or incomplete"):
                    build_data(desk,final=f,report=r,receipt=dict(d,draft_sha256=digest(f)))

    def test_invalid_links_not_ready_or_projectable(self):
        for bad in ("javascript:alert(1)","http://example.org/story","https://u:p@example.org/story"):
            with self.subTest(url=bad):
                lead=research_story("Natural Gas","gas","gas")
                lead.update(url=bad,evidence_url=bad)
                # Legacy research readiness permits HTTP; the reviewed public
                # projection is stricter and requires HTTPS for both links.
                if not bad.startswith("http:"):
                    self.assertFalse(ready(lead))
                    lead=research_story("Natural Gas","gas","gas")
                    lead["reviewed_source_url"]=bad
                    self.assertFalse(ready(lead))
                for field in ("source_url","reviewed_source_url"):
                    desk,f,r,d=projection_fixture()
                    f["stories"][0][field]=bad
                    with self.assertRaisesRegex(ValueError,"Unsafe or incomplete"):
                        build_data(desk,final=f,report=r,receipt=dict(d,draft_sha256=digest(f)))

    def test_preview_and_dry_run_never_deliver(self):
        d,e=fixture()
        send=AsyncMock(side_effect=AssertionError("preview delivery forbidden"))
        notify=AsyncMock(side_effect=AssertionError("preview notification forbidden"))
        with tempfile.TemporaryDirectory() as tmp:
            for mode in ("preview","dry-run"):
                out=Path(tmp)/mode
                result=execute(d,e,out,mode=mode,send=send,notify=notify,max_rounds=0)
                self.assertEqual(result["decision"],"publish")
                self.assertFalse(result["sent"])
                self.assertEqual(result["draft_model_calls"],0)
                self.assertEqual(result["reviewer_model_calls"],0)
                self.assertTrue((out/"preview.html").exists())
                self.assertTrue((out/"preview.txt").exists())
        send.assert_not_called()
        notify.assert_not_called()

    def test_public_projection_rejects_credential_sentinels(self):
        for field,value in (("summary","api_key=synthetic-fixture-key"),
                            ("why_it_matters","Bearer synthetic-fixture-token"),
                            ("reviewed_source_url","https://example.com/source/0?access_token=synthetic")):
            with self.subTest(field=field):
                desk,f,r,d=projection_fixture()
                f["stories"][0][field]=value
                with self.assertRaises(ValueError):
                    build_data(desk,final=f,report=r,receipt=dict(d,draft_sha256=digest(f)))
