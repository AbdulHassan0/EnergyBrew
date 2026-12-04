import asyncio
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from evidence_fetch import EvidenceFetcher
from evidence_integrations import count_rows, probe
from live_evidence_preview import coverage, require_manual
from review_pipeline import live_fetch_allowed
from test_evidence_fetch import Replay, ORIGINAL

MANUAL={"CI":"true","ENERGYBREW_ALLOW_LIVE":"1","GITHUB_EVENT_NAME":"workflow_dispatch",
        "GITHUB_WORKFLOW_REF":"AbdulHassan0/EnergyBrew/.github/workflows/live-evidence-preview.yml@refs/heads/main"}

class LivePreviewTests(unittest.TestCase):
    def test_ci_stays_off_without_exact_manual_opt_in(self):
        for env in ({"CI":"true"},dict(MANUAL,ENERGYBREW_ALLOW_LIVE="0"),
                    dict(MANUAL,GITHUB_EVENT_NAME="push"),
                    dict(MANUAL,GITHUB_WORKFLOW_REF="other")):
            self.assertFalse(live_fetch_allowed(env))
            with self.assertRaises(RuntimeError): require_manual(env)
        self.assertTrue(live_fetch_allowed(MANUAL))
        require_manual(MANUAL)

    def test_models_forbidden_even_with_manual_opt_in(self):
        for key in ("DRAFT_MODEL","REVIEWER_MODEL","OPENAI_API_KEY"):
            with self.assertRaises(RuntimeError): require_manual(dict(MANUAL,**{key:"synthetic"}))

    def test_missing_credentials_or_contact_makes_no_requests(self):
        f=Replay().fetcher()
        for name in ("ercot","agsi","alsi","edgar"):
            row=probe(name,f,{})
            self.assertEqual(row["status"],"omission")
            self.assertEqual(row["requests"],0)
        self.assertEqual(f.request_counts,{})

    def test_ofac_unapproved_does_not_fetch(self):
        f=Replay().fetcher()
        self.assertEqual(probe("ofac",f,{})["reason"],"unapproved_host")
        self.assertFalse(f.request_counts)

    def test_endpoint_parsers_are_bounded_and_reject_unknown_shape(self):
        self.assertEqual(count_rows("agsi",b'{"data":[{}]}'),1)
        self.assertEqual(count_rows("ercot",b'{"data":[]}'),0)
        self.assertEqual(count_rows("edgar",b'<feed xmlns="http://www.w3.org/2005/Atom"><entry/></feed>'),1)
        self.assertEqual(count_rows("ofac",b'<a href="/recent-actions/20261203">notice</a>'),1)
        with self.assertRaises(ValueError): count_rows("alsi",b'{"unknown":[]}')
        with self.assertRaises(ValueError): count_rows("edgar",b'<!DOCTYPE feed><feed/>')

    def test_fixture_coverage_artifact_excludes_private_evidence_and_delivery(self):
        replay=Replay()
        desk={"generated_utc":"2026-12-01T07:00:00+00:00","stories":[
            {"category":"Natural Gas","url":ORIGINAL,"title":"Private fixture headline",
             "origin":"official_rss","observed_time_utc":"2026-12-01T05:00:00+00:00"}]}
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"private"
            with patch("review_pipeline.model_review",side_effect=AssertionError("model forbidden")), patch("review_pipeline.smtp_notice",side_effect=AssertionError("email forbidden")):
                data=asyncio.run(coverage(desk,{},replay.fetcher(),out,{},{}))
            self.assertTrue((out/"evidence.json").exists())
            public=json.dumps(data)
            self.assertNotIn("Private fixture headline",public)
            self.assertNotIn(ORIGINAL,public)
            self.assertNotIn("12.5",public)
            self.assertFalse(data["sent"])
            self.assertEqual(data["draft_model_calls"],0)
            self.assertEqual(data["reviewer_model_calls"],0)
            self.assertEqual(data["categories"]["Natural Gas"]["approved_primary"],1)
            self.assertEqual(data["categories"]["Natural Gas"]["facts"],1)
            self.assertEqual(data["unique_primary_documents"],1)
            self.assertEqual(data["total_requests"],2)

    def test_workflow_has_only_manual_trigger_and_status_artifact(self):
        yml=(Path(__file__).resolve().parents[1]/".github/workflows/live-evidence-preview.yml").read_text()
        self.assertIn("on:\n  workflow_dispatch:",yml)
        self.assertIn("contents: read",yml)
        self.assertIn("persist-credentials: false",yml)
        self.assertIn("path: ${{ runner.temp }}/energybrew-status.json",yml)
        for forbidden in ("git push","newsletter_delivery","--send-test","schedule:","contents: write"):
            self.assertNotIn(forbidden,yml)
