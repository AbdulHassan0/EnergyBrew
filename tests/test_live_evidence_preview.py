import asyncio
import base64
import gzip
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from evidence_fetch import EvidenceFetcher, approved_publishers, verify_terms_snapshot
from evidence_integrations import count_rows, probe
from live_evidence_preview import coverage, require_manual, import_terms, MAX_TERMS_BYTES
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
        push = dict(MANUAL, GITHUB_EVENT_NAME="push", GITHUB_REF="refs/heads/main",
                    ENERGYBREW_GATE7_REQUEST_VALIDATED="1")
        self.assertTrue(live_fetch_allowed(push))
        require_manual(push)
        for env in (dict(push, GITHUB_REF="refs/heads/collector-state"),
                    dict(push, ENERGYBREW_GATE7_REQUEST_VALIDATED="0"),
                    dict(push, GITHUB_EVENT_NAME="schedule"),
                    dict(push, GITHUB_WORKFLOW_REF="other")):
            self.assertFalse(live_fetch_allowed(env))
            with self.assertRaises(RuntimeError): require_manual(env)

    def test_models_forbidden_even_with_manual_opt_in(self):
        for key in ("DRAFT_MODEL","REVIEWER_MODEL","OPENAI_API_KEY"):
            with self.assertRaises(RuntimeError): require_manual(dict(MANUAL,**{key:"synthetic"}))

    def test_missing_credentials_or_contact_makes_no_requests(self):
        f=Replay().fetcher()
        for name in ("ercot","agsi","alsi","edgar"):
            row=probe(name,f,{})
            self.assertEqual(row["status"],"unavailable")
            self.assertEqual(row["reason"],"missing_contact" if name=="edgar" else "missing_credentials")
            self.assertEqual(row["rows"],0)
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
        trigger=yml.split("\non:\n",1)[1].split("\npermissions:",1)[0]
        self.assertEqual(trigger, '  workflow_dispatch:\n  push:\n    branches: [main]\n    paths: ["ops/gate7-run-request.txt"]')
        self.assertIn("permissions:\n  contents: read\n",yml)
        preview,publish=yml.split("\n  publish:\n",1)
        self.assertIn("python gate7_status.py validate-request",preview)
        # runner.temp is available in step env, not job-level env.
        self.assertNotIn("runner.temp",preview.split("    steps:",1)[0])
        self.assertIn("        env:\n          EVIDENCE_TERMS_DIR: ${{ runner.temp }}/energybrew-terms",preview)
        self.assertIn("ENERGYBREW_GATE7_REQUEST_VALIDATED=1",preview)
        self.assertNotIn("contents: write",preview)
        self.assertIn("needs: preview",publish)
        self.assertIn("permissions:\n      contents: write",publish)
        self.assertEqual(yml.count("contents: write"),1)
        self.assertEqual(yml.count("if: github.ref == 'refs/heads/main'"),2)
        self.assertEqual(yml.count("persist-credentials: false"),2)
        for job in (preview,publish):
            for key in ("DRAFT_MODEL","REVIEWER_MODEL","OPENAI_API_KEY"):
                self.assertIn("      "+key+": ''",job)
        for n in range(1, 13):
            key = "EVIDENCE_TERMS_BUNDLE" + (f"_{n}" if n > 1 else "")
            self.assertIn("      " + key + ": ${{ secrets." + key + " }}", preview)
            self.assertNotIn(key,publish)
        self.assertIn("path: ${{ runner.temp }}/energybrew-status.json",preview)
        self.assertIn("python gate7_status.py publish --status",publish)
        self.assertNotIn("GATE7_PUSH_TOKEN",preview)
        self.assertIn("GATE7_PUSH_TOKEN: ${{ github.token }}",publish)
        for forbidden in ("git push","newsletter_delivery","--send-test","schedule:",
                          "pull_request:","workflow_run:","repository_dispatch:"):
            self.assertNotIn(forbidden,yml)



class TermsBundleTests(unittest.TestCase):
    """Synthetic owner snapshots only; exercise real private capture and hash checks."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.audit = Path(tmp.name) / "terms"
        env = patch.dict("os.environ", {"EVIDENCE_TERMS_DIR": str(self.audit)})
        env.start()
        self.addCleanup(env.stop)
        self.grants = approved_publishers()

    def original(self, host="eia.gov"):
        return b"<!doctype html>\n<p>" + self.grants[host]["clause"].encode("utf-8") + b"</p>\r\n"

    @staticmethod
    def encoded(body, compressed=True):
        raw = gzip.compress(body, mtime=0) if compressed else body
        return ("gz:" if compressed else "") + base64.b64encode(raw).decode("ascii")

    @staticmethod
    def bundle(host, value):
        return json.dumps({host: value})

    def assert_snapshot(self, host, original, status):
        self.assertIs(status[host], True)
        self.assertTrue(verify_terms_snapshot(self.grants[host], self.audit))
        record = json.loads((self.audit / (host + ".json")).read_text())
        self.assertEqual(bytes.fromhex(record["body_hex"]), original)
        self.assertEqual(record["sha256"], hashlib.sha256(original).hexdigest())

    def assert_unavailable(self, host, status):
        self.assertIs(status[host], False)
        self.assertFalse(verify_terms_snapshot(self.grants[host], self.audit))
        self.assertFalse((self.audit / (host + ".json")).exists())

    def test_gzip_roundtrip_hashes_original_bytes_across_chunks(self):
        originals = {host: self.original(host) for host in ("eia.gov", "energy.gov", "weather.gov")}
        # The cap is inclusive. A full page at the limit must not be truncated.
        body = originals["weather.gov"]
        originals["weather.gov"] = body + b" " * (MAX_TERMS_BYTES - len(body))
        env = {
            key: self.bundle(host, self.encoded(originals[host]))
            for key, host in zip(
                ("EVIDENCE_TERMS_BUNDLE", "EVIDENCE_TERMS_BUNDLE_2", "EVIDENCE_TERMS_BUNDLE_12"),
                originals,
            )
        }
        status = import_terms(env)
        for host, original in originals.items():
            with self.subTest(host=host):
                self.assert_snapshot(host, original, status)

    def test_invalid_gzip_rejected(self):
        host = "eia.gov"
        valid = gzip.compress(self.original(host), mtime=0)
        corrupt_crc = valid[:-8] + bytes([valid[-8] ^ 1]) + valid[-7:]
        for raw in (b"not gzip", valid[:-5], corrupt_crc):
            with self.subTest(raw_length=len(raw)):
                value = "gz:" + base64.b64encode(raw).decode("ascii")
                status = import_terms({"EVIDENCE_TERMS_BUNDLE": self.bundle(host, value)})
                self.assert_unavailable(host, status)

    def test_oversize_decompression_rejected_without_truncation(self):
        host = "eia.gov"
        body = self.original(host)
        oversized = body + b" " * (MAX_TERMS_BYTES + 1 - len(body))
        self.assertEqual(len(oversized), 2_000_001)
        value = self.encoded(oversized)
        self.assertLess(len(value), 48 * 1024)
        status = import_terms({"EVIDENCE_TERMS_BUNDLE": self.bundle(host, value)})
        self.assert_unavailable(host, status)

    def test_duplicate_host_across_secrets_rejected_before_capture(self):
        host = "eia.gov"
        value = self.encoded(self.original(host))
        first = json.dumps({
            "energy.gov": self.encoded(self.original("energy.gov")),
            host: value,
        })
        env = {"EVIDENCE_TERMS_BUNDLE": first,
               "EVIDENCE_TERMS_BUNDLE_12": self.bundle(host, value)}
        with self.assertRaisesRegex(ValueError, "Duplicate host across terms bundles"):
            import_terms(env)
        self.assertFalse(self.audit.exists())

    def test_missing_permission_clause_rejected(self):
        host = "eia.gov"
        for compressed in (True, False):
            with self.subTest(compressed=compressed):
                value = self.encoded(b"<p>Unrelated synthetic text</p>", compressed)
                status = import_terms({"EVIDENCE_TERMS_BUNDLE_2": self.bundle(host, value)})
                self.assert_unavailable(host, status)

    def test_legacy_uncompressed_snapshot_still_accepted(self):
        host = "eia.gov"
        original = self.original(host)
        value = self.encoded(original, compressed=False)
        self.assertFalse(value.startswith("gz:"))
        status = import_terms({"EVIDENCE_TERMS_BUNDLE": self.bundle(host, value)})
        self.assert_snapshot(host, original, status)
