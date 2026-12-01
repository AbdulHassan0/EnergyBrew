import asyncio, copy, tempfile, unittest, json
from pathlib import Path
from reviewer import BEATS, review
from review_pipeline import run, decision

def fixture():
    b="Natural Gas"
    story={"section":b,"title":"Natural gas supply reaches 10 Bcf/d","summary":"Natural gas supply reached 10 Bcf/d, according to the reported measurement for the current period.","why_it_matters":"The reported supply level provides a reference for regional gas balances.","source_url":"https://example.org/gas","source_date":"2026-12-01","publisher":"Example"}
    record={"url":story["source_url"],"category":b,"title":story["title"],"facts":"10 Bcf/d","source_date":story["source_date"],"observed_time_utc":"2026-12-01T06:00:00+00:00","publisher":"Example","material":True,**{"reviewed_"+k:story[k] for k in ("title","summary","why_it_matters")}}
    return {"edition_date":"2026-12-01","stories":[story],"status":"draft"}, {"as_of":"2026-12-01T07:00:00+00:00","records":[record],"fetch_status":{b:"success" for b in BEATS}}
class ReviewerTests(unittest.TestCase):
    def test_clean_and_quiet(self):
        d,e=fixture();r=review(d,e);self.assertEqual(r.verdict,"approve");self.assertEqual(r.category_status["LNG"],"quiet_day")
    def test_wrong_number_and_unit(self):
        for text in ("11 Bcf/d","10 MMcf/d"):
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
            fixed=asyncio.run(run(d,e,p/"fixed"))
            self.assertEqual(fixed["decision"],"publish");self.assertEqual(fixed["rounds"],1);self.assertFalse(fixed["sent"])
            self.assertTrue((p/"fixed/review_v1.json").exists())
