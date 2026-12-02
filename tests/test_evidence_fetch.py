"""Gate 2: deterministic offline HTTP fixture and real git safety tests."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from evidence_fetch import EvidenceFetcher, EvidenceError, private_path, save_evidence, validate_record

FIXTURES = json.loads((Path(__file__).parent / "fixtures/evidence_http.json").read_text())
ORIGINAL = "https://www.eia.gov/article"
ALT = "https://www.energy.gov/article"


class Replay:
    def __init__(self, article="article", robots="robots"):
        self.article, self.robots = article, robots
        self.calls = []
        self.now = 100.0

    def sleep(self, seconds):
        self.now += seconds

    def __call__(self, url, timeout, limit):
        self.calls.append((url, self.now, timeout, limit))
        key = self.robots if url.endswith("/robots.txt") else self.article
        if key == "timeout":
            raise TimeoutError("synthetic socket timeout")
        response = FIXTURES[key]
        return response["status"], response["headers"], response["body"].encode()

    def fetcher(self):
        return EvidenceFetcher(transport=self, clock=lambda: self.now, sleeper=self.sleep)


class FetchTests(unittest.TestCase):
    def test_success_and_exact_units(self):
        replay = Replay()
        record = replay.fetcher().fetch(ORIGINAL)
        self.assertEqual(record["evidence_status"], "available")
        self.assertEqual(record["source_kind"], "original")
        self.assertEqual(record["original_url"], record["reviewed_source_url"])
        self.assertEqual(record["publication_date"], "2026-11-30")
        self.assertTrue(record["publication_date_verified"])
        self.assertEqual(record["facts"][0]["numbers"], [{"value": "12.5", "unit": "Bcf/d"}])
        self.assertEqual(record["facts"][1]["numbers"], [{"value": "950", "unit": "MMcf/d"}])
        self.assertEqual(len(replay.calls), 2)
        self.assertGreaterEqual(replay.calls[1][1] - replay.calls[0][1], 2)
        validate_record(record)


    def test_sentence_end_unit_and_invalid_numeric_tokens(self):
        from evidence_fetch import _numbers, _Page, _extract
        page = _Page()
        page.feed("<main><p>Reported gas supply reached 10 Bcf/d.</p>"
                  "<p>Additional synthetic background is intentionally long enough "
                  "to support the bounded extraction policy without copying the page.</p></main>")
        facts = _extract(page, ORIGINAL)
        self.assertEqual(facts[0]["numbers"], [{"value": "10", "unit": "Bcf/d"}])
        for bad in ("5.2.3", "10.5x"):
            self.assertFalse(any(n["unit"] for n in _numbers(bad)))

    def test_paywall(self):
        replay = Replay("paywall")
        fetcher = replay.fetcher()
        result = fetcher.fetch(ORIGINAL)
        self.assertEqual(result["access_error"]["code"], "paywall")
        self.assertIsNone(result["reviewed_source_url"])
        self.assertFalse(result["facts"])
        self.assertEqual(fetcher.fetch(ORIGINAL)["access_error"]["code"], "cooldown")
        self.assertEqual(len(replay.calls), 2)

    def test_structured_paywall(self):
        record = Replay("structured_paywall").fetcher().fetch(ORIGINAL)
        self.assertEqual(record["access_error"]["code"], "paywall")
        self.assertFalse(record["facts"])

    def _http_error(self, fixture, code):
        replay = Replay(fixture)
        fetcher = replay.fetcher()
        result = fetcher.fetch(ORIGINAL)
        self.assertEqual(result["access_error"], {"code": "http_" + str(code), "http_status": code})
        self.assertFalse(result["facts"])
        self.assertIsNone(result["reviewed_source_url"])
        self.assertEqual(fetcher.fetch(ORIGINAL)["access_error"]["code"], "cooldown")
        self.assertEqual(len(replay.calls), 2)
        validate_record(result)

    def test_401(self):
        self._http_error("unauthorized", 401)

    def test_403(self):
        self._http_error("forbidden", 403)

    def test_429(self):
        self._http_error("throttled", 429)

    def test_rights_block_before_network(self):
        replay = Replay()
        for url in ("https://www.rigzone.com/article", "https://www.ogj.com/article",
                    "https://lngprime.com/article", "https://www.powermag.com/article",
                    "https://oilprice.com/article", "https://www.offshore-energy.biz/article",
                    "https://example.org/article"):
            with self.subTest(url=url):
                result = replay.fetcher().fetch(url)
                self.assertEqual(result["access_error"]["code"], "rights_blocked")
                self.assertFalse(result["facts"])
        self.assertEqual(replay.calls, [])

    def test_missing_rights_document_fails_closed(self):
        replay = Replay()
        with tempfile.TemporaryDirectory() as tmp:
            fetcher = EvidenceFetcher(transport=replay, policy_path=Path(tmp) / "missing.md")
            self.assertEqual(fetcher.fetch(ORIGINAL)["access_error"]["code"], "rights_policy_unavailable")
        self.assertFalse(replay.calls)

    def test_alternative_label(self):
        replay = Replay()
        record = replay.fetcher().fetch("https://www.rigzone.com/article", alternative_url=ALT)
        self.assertEqual(record["source_kind"], "alternative")
        self.assertEqual(record["original_url"], "https://www.rigzone.com/article")
        self.assertEqual(record["reviewed_source_url"], ALT)
        self.assertEqual(record["publisher"], "DOE Energy News")
        self.assertTrue(record["facts"])
        self.assertTrue(all("energy.gov" in call[0] for call in replay.calls))
        validate_record(record)

    def test_same_domain_alternative_denied(self):
        replay = Replay()
        result = replay.fetcher().fetch(ORIGINAL, alternative_url="https://eia.gov/other")
        self.assertEqual(result["access_error"]["code"], "alternative_not_independent")
        self.assertFalse(replay.calls)

    def test_robots_denied_before_article(self):
        replay = Replay(robots="blocked_robots")
        result = replay.fetcher().fetch(ORIGINAL)
        self.assertEqual(result["access_error"]["code"], "robots_denied")
        self.assertEqual(len(replay.calls), 1)

    def test_robots_403(self):
        replay = Replay(robots="forbidden")
        result = replay.fetcher().fetch(ORIGINAL)
        self.assertEqual(result["access_error"]["code"], "http_403")
        self.assertEqual(len(replay.calls), 1)

    def test_timeout(self):
        replay = Replay("timeout")
        result = replay.fetcher().fetch(ORIGINAL)
        self.assertEqual(result["access_error"]["code"], "timeout")
        self.assertFalse(result["facts"])
        self.assertEqual(len(replay.calls), 2)

    def test_redirect_not_followed(self):
        replay = Replay("redirect")
        result = replay.fetcher().fetch(ORIGINAL)
        self.assertEqual(result["access_error"], {"code": "redirect", "http_status": 302})
        self.assertEqual(len(replay.calls), 2)

    def test_unverified_date_not_guessed(self):
        record = Replay("undated").fetcher().fetch(ORIGINAL)
        self.assertTrue(record["facts"])
        self.assertIsNone(record["publication_date"])
        self.assertFalse(record["publication_date_verified"])
        validate_record(record)

    def test_no_facts_means_omission(self):
        record = Replay("no_facts").fetcher().fetch(ORIGINAL)
        self.assertEqual(record["evidence_status"], "no_facts")
        self.assertEqual(record["access_error"]["code"], "no_facts")
        self.assertFalse(record["facts"])
        validate_record(record)

    def test_sensitive_facts_excluded(self):
        record = Replay("sensitive").fetcher().fetch(ORIGINAL)
        self.assertFalse(record["facts"])
        self.assertNotIn("example@example.org", json.dumps(record))
        self.assertNotIn("example-secret", json.dumps(record))

    def test_invalid_credential_url_not_persisted(self):
        replay = Replay()
        result = replay.fetcher().fetch("https://user:password@www.eia.gov/article")
        self.assertEqual(result["access_error"]["code"], "invalid_url")
        self.assertIsNone(result["original_url"])
        self.assertFalse(replay.calls)


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "repository"
        self.root.mkdir()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / ".gitignore").write_text("/.evidence-private/\n/tests/private/\n", encoding="utf-8")
        (self.root / "tests").mkdir()
        (self.root / "tests/tracked.py").write_text("# tracked\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "add", ".gitignore", "tests/tracked.py"], check=True)
        self.record = Replay().fetcher().fetch(ORIGINAL)

    def test_tracked_path_hard_fail_even_if_ignored(self):
        for path in (self.root, self.root / "tests/private", self.root / "tests/tracked.py",
                     self.root / "collector-state/private", self.root / "not-ignored"):
            with self.subTest(path=path):
                with self.assertRaises(EvidenceError):
                    private_path(path, repo_root=self.root)

    def test_symlink_to_tracked_path_hard_fail(self):
        link = self.root / ".evidence-private"
        link.symlink_to(self.root / "tests", target_is_directory=True)
        with self.assertRaises(EvidenceError):
            private_path(link, repo_root=self.root)

    def test_private_store_no_body_persisted(self):
        with patch.dict(os.environ, {"EVIDENCE_STORE_DIR": ".evidence-private"}):
            target = save_evidence(self.record, repo_root=self.root)
        data = target.read_text(encoding="utf-8")
        self.assertEqual(json.loads(data), self.record)
        self.assertNotIn("unrelated explanatory background", data)
        self.assertNotIn("<html>", data)
        self.assertNotIn(FIXTURES["article"]["body"], data)
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)
        self.assertEqual(target.parent.stat().st_mode & 0o777, 0o700)
        tracked = subprocess.check_output(["git", "-C", str(self.root), "ls-files"], text=True)
        self.assertNotIn(".evidence-private", tracked)
        status = subprocess.check_output(["git", "-C", str(self.root), "status", "--porcelain", "--ignored"], text=True)
        self.assertIn("!! .evidence-private/", status)

    def test_reject_body_field(self):
        with self.assertRaises(EvidenceError):
            save_evidence(dict(self.record, article_body="not allowed"), repo_root=self.root)
        self.assertFalse((self.root / ".evidence-private").exists())

    def test_reject_sensitive_record(self):
        with self.assertRaises(EvidenceError):
            save_evidence(dict(self.record, publisher="person@example.org"), repo_root=self.root)

    def test_reject_changed_units(self):
        self.record["facts"][0]["numbers"][0]["unit"] = "MMcf/d"
        with self.assertRaises(EvidenceError):
            save_evidence(self.record, repo_root=self.root)

    def test_external_private_store(self):
        path = Path(self.tmp.name) / "outside"
        target = save_evidence(self.record, directory=path, repo_root=self.root)
        self.assertEqual(target.parent, path)
        self.assertTrue(target.is_file())


if __name__ == "__main__":
    unittest.main()
