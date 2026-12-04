"""Gate 6 public projection and workflow authorization behavior."""
import copy
import json
import unittest
from pathlib import Path
from reviewer import BEATS, CRITERIA, digest
from site_builder import build_data

ROOT=Path(__file__).resolve().parents[1]
def fixture():
    stories=[]
    for i,b in enumerate(("LNG","Natural Gas")):
        u=f"https://example.com/source/{i}"
        stories.append(dict(section=b,title=f"Reviewed development {i}",summary="Reviewed factual summary.",
            why_it_matters="Distinct reviewed market implication.",source_url=u,reviewed_source_url=u,
            source_kind="original",publisher="Example",source_date="2026-12-01",
            source_line="Example | licence",observed_time_utc="2026-12-01T12:00:00+00:00",
            fact_citations={"private":["private-fact-id"]},verification_notes="private review notes"))
    f={"edition_date":"2026-12-01","stories":stories}
    r={"verdict":"approve","scores":{k:{"score":5,"justification":"private score rationale"} for k in CRITERIA},
       "category_status":{k:"populated" if k in ("LNG","Natural Gas") else "quiet_day" for k in BEATS},"issues":[]}
    d={"mode":"preview","sent":False,"forced":False,"decision":"publish","draft_sha256":digest(f),"review_sha256":digest(r)}
    desk={"generated_utc":"2026-12-01T12:00:00+00:00","stories":[
        {"title":"Untrusted lead","url":stories[0]["source_url"],"category":"Oil & Energy",
         "origin":"official_rss","summary":"UNTRUSTED COPY","market_takeaway":"UNTRUSTED COPY"}]}
    return desk,f,r,d

class Gate6HandoffTests(unittest.TestCase):
    def test_exact_final_selection_and_copy(self):
        desk,f,r,d=fixture()
        out=build_data(desk,final=f,report=r,receipt=d)
        self.assertEqual(out["morning_review"]["selected_urls"],[s["source_url"] for s in f["stories"]])
        self.assertEqual([s["title"] for s in out["reviewed_stories"]],[s["title"] for s in f["stories"]])
        self.assertEqual([s["summary"] for s in out["reviewed_stories"]],[s["summary"] for s in f["stories"]])
        self.assertEqual([s["market_takeaway"] for s in out["reviewed_stories"]],[s["why_it_matters"] for s in f["stories"]])
        self.assertEqual([s["url"] for s in out["reviewed_stories"]],[s["source_url"] for s in f["stories"]])
        self.assertEqual([s["reviewed_source_url"] for s in out["reviewed_stories"]],[s["reviewed_source_url"] for s in f["stories"]])
        self.assertEqual([s["category"] for s in out["reviewed_stories"]],[s["section"] for s in f["stories"]])
        self.assertEqual(out["morning_review"]["coverage"],r["category_status"])
        self.assertFalse(out["morning_review"]["publication_approved"])
    def test_untrusted_desk_copy_ignored(self):
        desk,f,r,d=fixture()
        self.assertEqual(build_data(desk)["reviewed_stories"],[])
        self.assertNotIn("UNTRUSTED COPY",json.dumps(build_data(desk,final=f,report=r,receipt=d)))
    def test_mismatched_receipt_and_blocker(self):
        desk,f,r,d=fixture()
        with self.assertRaises(ValueError): build_data(desk,final=f,report=r,receipt=dict(d,draft_sha256="wrong"))
        with self.assertRaises(ValueError): build_data(desk,final=f,report=r,receipt=dict(d,forced=True))
        r["verdict"]="revise"
        r["issues"]=[dict(id="b",severity="blocker",target="editor",location="stories[0]",problem="Unsupported",evidence="private",required_fix="Remove")]
        out=build_data(desk,final=f,report=r,receipt=dict(d,review_sha256=digest(r),decision="block"))
        self.assertEqual(out["reviewed_stories"],[])
    def test_public_projection_excludes_private_data(self):
        desk,f,r,d=fixture()
        out=json.dumps(build_data(desk,final=f,report=r,receipt=d))
        for token in ("private-fact-id","private review notes","private score rationale","fact_citations","verification_notes","draft_sha256"):
            self.assertNotIn(token,out)
        f["stories"][0]["summary"]="Contact secret@example.com"
        with self.assertRaises(ValueError): build_data(desk,final=f,report=r,receipt=dict(d,draft_sha256=digest(f)))
    def test_delivery_workflows_require_owner_authorization(self):
        for p in (ROOT/".github/workflows").glob("*.yml"):
            content=p.read_text()
            calls=[l.strip() for l in content.splitlines() if not l.lstrip().startswith("#") and
                   ("python newsletter_delivery.py" in l or "review_pipeline.py full" in l or "--send-test" in l)]
            if not calls: continue
            self.assertEqual(p.name,"newsletter-test-send.yml",calls)
            self.assertIn("workflow_dispatch:",content)
            self.assertNotIn("  push:",content)
            self.assertNotIn("  schedule:",content)
            self.assertIn("NEWSLETTER_ALLOW_TEST_SEND",content)
        for name in ("morning-editorial.yml","site-preview.yml"):
            s=(ROOT/".github/workflows"/name).read_text()
            self.assertIn("review_pipeline.py preview --desk",s)
            self.assertIn('--reviewer-model ""',s)
            self.assertNotIn("python newsletter_delivery.py",s)
