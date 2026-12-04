"""Offline Gate 7 acceptance: synthetic permission pages and isolated Git trees only."""
import asyncio
import base64
import copy
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from evidence_fetch import approved_publishers, verify_terms_snapshot
from gate7_terms import TermsFetcher, TermsError, MAX_TERMS_BYTES, http_read
from gate7_status import (REPO, REF, REMOTE, STATUS_PATH, build_status_commit,
                          git_call, publish_status, run_metadata, validate_status, verify_request)
from live_evidence_preview import coverage, import_terms
from primary_feeds import FEEDS
from gate7_smoke import SMOKE_PAGES
from reviewer import BEATS
from test_evidence_fetch import Replay, ORIGINAL

ENV={"GITHUB_REPOSITORY":REPO,"GITHUB_RUN_ID":"12345","GITHUB_SHA":"a"*40,
     "GITHUB_REF":"refs/heads/main","GITHUB_EVENT_NAME":"push",
     "GITHUB_WORKFLOW_REF":REPO+"/.github/workflows/live-evidence-preview.yml@refs/heads/main",
     "DRAFT_MODEL":"","REVIEWER_MODEL":"","OPENAI_API_KEY":""}


def original(grant):
    return b"<html><p>"+grant["clause"].encode("utf-8")+b"</p></html>\r\n"


class PermissionPageTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.audit=Path(tmp.name)/"terms"
        env=patch.dict("os.environ",{"EVIDENCE_TERMS_DIR":str(self.audit)})
        env.start()
        self.addCleanup(env.stop)
        self.grants={h:g for h,g in approved_publishers().items()
                     if g["owner_confirmation"]=="confirmed"}

    def test_runtime_capture_and_override_preserve_original_hash(self):
        override="eia.gov"
        calls=[]
        class Runtime:
            requests=0
            def fetch(inner,grant):
                inner.requests+=1
                calls.append(grant["host"])
                return original(grant)
        body=original(self.grants[override])+b" "
        env={"EVIDENCE_TERMS_BUNDLE":json.dumps({override:base64.b64encode(body).decode()})}
        outcomes={}
        verified=import_terms(env,Runtime(),outcomes)
        self.assertEqual(set(calls),set(self.grants)-{override})
        self.assertTrue(all(verified.values()))
        self.assertEqual(outcomes[override],dict(status="verified",reason="verified",
                                                 source="override",requests=0))
        for host,grant in self.grants.items():
            self.assertTrue(verify_terms_snapshot(grant,self.audit))
            row=json.loads((self.audit/(host+".json")).read_text())
            expected=body if host==override else original(grant)
            self.assertEqual(bytes.fromhex(row["body_hex"]),expected)
            self.assertEqual(row["sha256"],hashlib.sha256(expected).hexdigest())
            if host!=override:
                self.assertEqual(outcomes[host]["requests"],1)
                self.assertEqual(outcomes[host]["source"],"runtime")

    def test_runtime_failures_report_exact_reason_and_leave_host_blocked(self):
        reasons={"eia.gov":"missing_page","energy.gov":"off_domain_redirect",
                 "ercot.com":"response_too_large","weather.gov":"robots_denied",
                 "cftc.gov":"missing_clause"}
        class Runtime:
            requests=0
            def fetch(inner,grant):
                inner.requests+=1
                reason=reasons.get(grant["host"])
                if reason=="missing_clause": return b"<p>Unrelated text</p>"
                if reason: raise TermsError(reason)
                return original(grant)
        outcomes={}
        verified=import_terms({},Runtime(),outcomes)
        for host,reason in reasons.items():
            self.assertFalse(verified[host])
            self.assertEqual(outcomes[host]["status"],"blocked")
            self.assertEqual(outcomes[host]["reason"],reason)
            self.assertFalse((self.audit/(host+".json")).exists())
        for host in ("oilprice.com","world-nuclear-news.org","gcaptain.com"):
            self.assertEqual(outcomes[host]["status"],"verified")
            self.assertEqual(outcomes[host]["source"],"runtime")
            self.assertTrue(verified[host])

    def test_redirects_stay_in_registered_family_and_respect_robots(self):
        grant=self.grants["eia.gov"]
        for target,expected in (("https://eia.gov/permission",None),
                                ("https://eia.gov.evil.example/permission","off_domain_redirect"),
                                ("http://eia.gov/permission","off_domain_redirect"),
                                ("https://energy.gov/permission","off_domain_redirect")):
            calls=[]
            def transport(url,limit):
                calls.append(url)
                if url.endswith("/robots.txt"): return 200,None,b"User-agent: *\nDisallow:\n"
                if url==grant["permission_reference"]: return 302,target,b""
                self.assertEqual(url,target)
                return 200,None,original(grant)
            fetcher=TermsFetcher(transport=transport,clock=lambda:0,sleeper=lambda x:None)
            if expected:
                with self.assertRaisesRegex(TermsError,expected): fetcher.fetch(grant)
                self.assertNotIn(target,calls)
            else:
                self.assertEqual(fetcher.fetch(grant),original(grant))
                self.assertIn(target,calls)
        calls=[]
        def denied(url,limit):
            calls.append(url)
            return 200,None,b"User-agent: *\nDisallow: /\n"
        with self.assertRaisesRegex(TermsError,"robots_denied"):
            TermsFetcher(transport=denied,clock=lambda:0,sleeper=lambda x:None).fetch(grant)
        self.assertEqual(len(calls),1)
        self.assertTrue(calls[0].endswith("/robots.txt"))

    def test_http_response_cap_rejects_overflow_without_truncation(self):
        class Response(io.BytesIO):
            status=200
            def __init__(inner,body,headers):
                super().__init__(body); inner.headers=headers
        url=self.grants["eia.gov"]["permission_reference"]
        for size,headers,expected in (
                (MAX_TERMS_BYTES,{},None),
                (MAX_TERMS_BYTES+1,{},"response_too_large"),
                (1,{"Content-Length":str(MAX_TERMS_BYTES+1)},"response_too_large"),
                (1,{"Content-Length":"2"},"incomplete_response")):
            with self.subTest(size=size,headers=headers):
                opener=Mock()
                opener.open.return_value=Response(b"x"*size,headers)
                with patch("gate7_terms.build_opener",return_value=opener):
                    if expected:
                        with self.assertRaisesRegex(TermsError,expected):
                            http_read(url,MAX_TERMS_BYTES)
                    else:
                        self.assertEqual(http_read(url,MAX_TERMS_BYTES)[2],b"x"*size)


class StatusTests(unittest.TestCase):
    def fixture(self,with_story=False):
        hosts={h for h,g in approved_publishers().items() if g["owner_confirmation"]=="confirmed"}
        terms={h:False for h in hosts}
        outcomes={h:dict(status="blocked",reason="missing_page",source="runtime",requests=1)
                  for h in hosts}
        desk={"generated_utc":"2026-12-01T07:00:00+00:00","stories":[]}
        if with_story:
            desk["stories"].append(dict(category="Natural Gas",url=ORIGINAL,
                title="Private fixture headline",origin="official_rss",
                observed_time_utc="2026-12-01T05:00:00+00:00"))
        replay=Replay()
        with tempfile.TemporaryDirectory() as tmp:
            from review_pipeline import run as real_run
            async def guarded(*args,**kwargs):
                self.assertEqual(kwargs["mode"],"preview")
                self.assertEqual(kwargs["max_rounds"],0)
                self.assertIsNone(kwargs["send"])
                self.assertIsNone(kwargs["notify"])
                self.assertIsNone(kwargs["model"])
                self.assertEqual(kwargs["draft_env"],{})
                self.assertFalse(kwargs["force"])
                return await real_run(*args,**kwargs)
            with patch("live_evidence_preview.run",side_effect=guarded), \
                 patch("review_pipeline.model_review",side_effect=AssertionError("model forbidden")), \
                 patch("review_pipeline.smtp_notice",side_effect=AssertionError("delivery forbidden")), \
                 patch("newsletter_delivery.deliver_test",side_effect=AssertionError("send forbidden")):
                data=asyncio.run(coverage(desk,{},replay.fetcher(),Path(tmp)/"private",
                                          terms,{},outcomes))
        self.assertEqual(replay.calls,[])
        data.update(terms_capture=outcomes,terms_requests=len(hosts),**run_metadata(ENV))
        # Publication requires every live feed/smoke slot, even when blocked.
        data["primary_feeds"]={k:dict(status="blocked",reason="rights_policy_unavailable",leads=0,requests=0) for k in FEEDS}
        data["smoke"]={k:dict(status="blocked",reason="rights_policy_unavailable",facts=0,units_preserved=None,requests=0) for k in SMOKE_PAGES}
        return validate_status(data)

    def test_blocked_terms_never_fetch_evidence_and_no_delivery_reachable(self):
        data=self.fixture(with_story=True)
        row=data["categories"]["Natural Gas"]
        self.assertEqual(row["eligible"],1)
        self.assertEqual(row["approved_primary"],1)
        self.assertEqual(row["facts"],0)
        self.assertEqual(row["omission_reasons"]["rights_policy_unavailable"],1)
        self.assertEqual(data["total_requests"],0)
        self.assertFalse(data["sent"])
        self.assertEqual(data["draft_model_calls"],0)
        self.assertEqual(data["reviewer_model_calls"],0)
        for name in ("ercot","agsi","alsi","edgar"):
            self.assertEqual(data["integrations"][name]["status"],"unavailable")
            self.assertEqual(data["integrations"][name]["requests"],0)

    def test_orphan_commit_contains_exactly_one_status_file(self):
        data=self.fixture()
        with tempfile.TemporaryDirectory() as tmp:
            commit=build_status_commit(tmp,data)
            self.assertEqual(git_call(tmp,"ls-tree","-r","--name-only",commit),STATUS_PATH)
            self.assertEqual(git_call(tmp,"rev-list","--parents","-n","1",commit),commit)
            self.assertEqual(json.loads(git_call(tmp,"show",commit+":"+STATUS_PATH)),data)

    def test_private_sentinels_rejected_in_keys_and_values(self):
        data=self.fixture()
        variants=[]
        for key,value in (("terms_text","PRIVATE TERMS"),("facts",["PRIVATE EVIDENCE"]),
                          ("credential","synthetic secret"),("email","private@example.com")):
            changed=copy.deepcopy(data); changed[key]=value; variants.append(changed)
        for value in ("PRIVATE TERMS","private@example.com","api_key=synthetic",
                      "Bearer synthetic","https://unapproved.example/private"):
            changed=copy.deepcopy(data)
            changed["terms_capture"]["eia.gov"]["reason"]=value
            variants.append(changed)
        changed=copy.deepcopy(data); changed["story_requests"]["private.example"]=1; variants.append(changed)
        for changed in variants:
            with self.assertRaises(ValueError): validate_status(changed)

    def test_delivery_and_model_counts_must_be_exact_zero(self):
        data=self.fixture()
        for key,value in (("sent",True),("sent",0),("draft_model_calls",1),
                          ("reviewer_model_calls",1),("reviewer_model_calls",False)):
            with self.subTest(key=key,value=value), self.assertRaises(ValueError):
                validate_status(dict(data,**{key:value}))
        for key in ("DRAFT_MODEL","REVIEWER_MODEL","OPENAI_API_KEY"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                publish_status(data,dict(ENV,GATE7_PUSH_TOKEN="synthetic",**{key:"forbidden"}))

    def test_publish_uses_only_fixed_branch_ref_and_validated_metadata(self):
        data=self.fixture()
        commit="b"*40
        old="c"*40
        with patch("gate7_status.build_status_commit",return_value=commit), \
             patch("gate7_status.git_call",side_effect=[old+"\t"+REF,""]) as git:
            publish_status(data,dict(ENV,GATE7_PUSH_TOKEN="synthetic"))
            self.assertEqual(git.call_count,2)
            self.assertEqual(git.call_args_list[0].args[1:],("ls-remote","--refs",REMOTE,REF))
            self.assertEqual(git.call_args_list[1].args[1:],
                             ("push","--force-with-lease="+REF+":"+old,REMOTE,commit+":"+REF))
            self.assertNotIn("GATE7_PUSH_TOKEN",git.call_args_list[1].kwargs["env"])
        with patch("gate7_status.git_call") as git:
            with self.assertRaises(ValueError):
                publish_status(data,dict(ENV,GITHUB_SHA="f"*40,GATE7_PUSH_TOKEN="synthetic"))
            git.assert_not_called()

    def test_request_commit_must_touch_exactly_authorized_path_and_name_parent(self):
        parent="d"*40
        marker="utc=2026-12-03T23:00:00Z\nhead_sha="+parent+"\n"
        def check(args,text):
            if args[-1]=="HEAD^": return parent
            if args[1]=="diff-tree": return "ops/gate7-run-request.txt\n"
            return ENV["GITHUB_SHA"]
        with patch("gate7_status.subprocess.check_output",side_effect=check), \
             patch("gate7_status.Path.read_text",return_value=marker):
            verify_request(ENV)
        with patch("gate7_status.subprocess.check_output",
                   side_effect=[ENV["GITHUB_SHA"],parent,"ops/gate7-run-request.txt\napp.py\n"]), \
             patch("gate7_status.Path.read_text",return_value=marker):
            with self.assertRaises(ValueError): verify_request(ENV)
        with patch("gate7_status.subprocess.check_output",side_effect=check), \
             patch("gate7_status.Path.read_text",return_value=marker.replace(parent,"f"*40)):
            with self.assertRaises(ValueError): verify_request(ENV)
        with self.assertRaises(ValueError):
            verify_request(dict(ENV,GITHUB_REF="refs/heads/collector-state"))
        with self.assertRaises(ValueError):
            verify_request(dict(ENV,GITHUB_EVENT_NAME="schedule"))
        verify_request(dict(ENV,GITHUB_EVENT_NAME="workflow_dispatch"))
