"""Morning handoff evidence records real scans, not emails or page deployments."""
import unittest
from datetime import datetime, timedelta, timezone
from morning_handoff_history import issue_receipt
from test_precutoff_integrity import CUT, evidence
from sector_source_coverage import audit


class MorningHandoffHistoryTests(unittest.TestCase):
    def test_valid_original_cutoff_recorded_without_false_delivery_claim(self):
        state,scan,desk,cov=evidence()
        history,receipt=issue_receipt({},state,scan,desk,cov,
                                      now=CUT+timedelta(minutes=3))
        self.assertEqual(history["schema_version"],1)
        self.assertEqual(len(history["receipts"]),1)
        self.assertEqual(receipt["source_publisher_feeds_connected"],14)
        self.assertFalse(receipt["website_deployment_verified"])
        self.assertFalse(receipt["publication_approved"])
        self.assertFalse(receipt["newsletter_sent"])
        self.assertEqual(receipt["chicago_local_date"],"2026-12-01")
        self.assertEqual(len(receipt["desk_snapshot_sha256"]),64)

    def test_same_scan_repeat_is_idempotent_not_second_proof(self):
        state,scan,desk,cov=evidence()
        history,receipt=issue_receipt({},state,scan,desk,cov,
                                      now=CUT+timedelta(minutes=3))
        after,again=issue_receipt(history,state,scan,desk,cov,
                                  now=CUT+timedelta(minutes=4))
        self.assertEqual(len(after["receipts"]),1)
        self.assertEqual(again,receipt)

    def test_rewritten_snapshot_of_same_scan_cannot_overwrite_evidence(self):
        state,scan,desk,cov=evidence()
        history,_=issue_receipt({},state,scan,desk,cov,
                                now=CUT+timedelta(minutes=3))
        # Unverified rank is intentionally not part of source attribution.
        # Still cannot rewrite an already committed research snapshot.
        desk["stories"][0]["rank"]=999
        with self.assertRaisesRegex(ValueError,"Conflicting"):
            issue_receipt(history,state,scan,desk,cov,
                          now=CUT+timedelta(minutes=4))

    def test_corrupt_history_fails_closed(self):
        state,scan,desk,cov=evidence()
        with self.assertRaisesRegex(ValueError,"schema"):
            issue_receipt({"schema_version":2,"receipts":[]},
                          state,scan,desk,cov,now=CUT+timedelta(minutes=3))
        with self.assertRaisesRegex(ValueError,"historical"):
            issue_receipt({"schema_version":1,"receipts":[{"status":"fabricated"}]},
                          state,scan,desk,cov,now=CUT+timedelta(minutes=3))

    def test_0650_research_finish_is_too_late_for_morning_pilot(self):
        late=datetime(2026,12,1,12,29,tzinfo=timezone.utc)
        state,scan,desk,cov=evidence(late)
        with self.assertRaisesRegex(ValueError,"outside 05:05-06:49"):
            issue_receipt({},state,scan,desk,cov,
                          now=late+timedelta(minutes=21))

    def test_invalid_source_link_does_not_generate_receipt(self):
        state,scan,desk,cov=evidence()
        desk["stories"][0]["title"]="Completely invented LNG market report"
        with self.assertRaisesRegex(ValueError,"matching original source"):
            issue_receipt({},state,scan,desk,cov,
                          now=CUT+timedelta(minutes=3))


if __name__ == "__main__":
    unittest.main()
