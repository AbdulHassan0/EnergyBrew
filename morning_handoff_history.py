"""Immutable, source-derived evidence of an ACTUAL pre-07:00 research handoff.

Not evidence that GitHub Pages deployed, a newsletter was fact-checked or an
email was sent. Receipt is saved atomically with matching public collector data.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timedelta, time, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from precutoff_integrity import instant, validate_research

SCHEMA_VERSION = 1
ZONE = ZoneInfo("America/Chicago")
MAX_HISTORY_DAYS = 7


def digest(value):
    content = json.dumps(value, sort_keys=True, ensure_ascii=False,
                         separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(content).hexdigest()


def issue_receipt(history, state, scan, desk, coverage, *, discovery=None, releases=None, now=None):
    """Only a validated, matched real scan produces a persisted receipt."""
    now = now or datetime.now(timezone.utc)
    if now.utcoffset() is None:
        raise ValueError("Receipt clock must be timezone-aware")
    now = now.astimezone(timezone.utc)
    result = validate_research(state, scan, desk, coverage,\n                               discovery=discovery, releases=releases, now=now)
    cutoff = instant(result["scan_completed_utc"])
    local_finish = now.astimezone(ZONE)
    # After 06:50 there is insufficient time for a meaningful pre-07 editorial
    # preparation review. Do not claim an on-time morning desk merely because
    # the *source scan* itself was early.
    if not time(5, 5) <= local_finish.time().replace(tzinfo=None) < time(6, 50):
        raise ValueError("Research handoff finished outside 05:05-06:49 Chicago")
    if not isinstance(history, dict) or (
            history and history.get("schema_version") != SCHEMA_VERSION):
        raise ValueError("Unknown handoff history schema; never reset evidence silently")
    raw = history.get("receipts", [])
    if not isinstance(raw, list):
        raise ValueError("Handoff history receipts must be an array")
    cutoff_day = (now-timedelta(days=MAX_HISTORY_DAYS)).date()
    valid = []
    for prev in raw:
        if not isinstance(prev, dict) or prev.get("status") != "valid_scan_and_research_handoff":
            raise ValueError("Unrecognized historical handoff; cannot rewrite provenance")
        when = instant(prev.get("scan_completed_utc"))
        handoff = instant(prev.get("handoff_completed_utc"))
        if when is None or handoff is None or when > handoff:
            raise ValueError("Corrupt historical handoff timestamps")
        if handoff.date() >= cutoff_day:
            valid.append(prev)
    receipt = {
        "status": "valid_scan_and_research_handoff",
        "scan_completed_utc": cutoff.isoformat(),
        "handoff_completed_utc": now.isoformat(),
        "chicago_local_date": cutoff.astimezone(ZONE).date().isoformat(),
        "chicago_research_completed_local": local_finish.isoformat(),
        "source_publisher_feeds_connected": result["publisher_feeds_connected"],
        "source_publisher_feeds_checked": scan["feeds_checked"],
        "selected_research_leads": result["selected_leads"],
        "articles_snapshot_sha256": digest(state.get("articles")),
        "desk_snapshot_sha256": digest(desk),
        "coverage_snapshot_sha256": digest(coverage),
        "publisher_reuse_rights_verified": False,
        "story_facts_verified": False,
        "website_deployment_verified": False,
        "newsletter_sent": False,
        "publication_approved": False,
        "note": "Proof of saved-source research generation only; no claim that website deployed or email was delivered.",
    }
    for prev in valid:
        if prev["scan_completed_utc"] == receipt["scan_completed_utc"]:
            if (prev["articles_snapshot_sha256"] != receipt["articles_snapshot_sha256"]
                    or prev["desk_snapshot_sha256"] != receipt["desk_snapshot_sha256"]
                    or prev["coverage_snapshot_sha256"] != receipt["coverage_snapshot_sha256"]):
                raise ValueError("Conflicting research evidence for same original source scan")
            # Same evidence is idempotent: do not fabricate a second handoff.
            return {"schema_version":SCHEMA_VERSION, "receipts":valid}, prev
    if valid and cutoff <= max(instant(x["scan_completed_utc"]) for x in valid):
        raise ValueError("Backward source scan cannot be counted as a new morning proof")
    valid.append(receipt)
    if len(valid) > 100:
        valid = valid[-100:]
    return {"schema_version":SCHEMA_VERSION, "receipts":valid}, receipt


def main(argv=None):
    parser = argparse.ArgumentParser()
    for arg in ("state","scan","desk","coverage","output"):
        parser.add_argument("--"+arg, type=Path, required=True)
    parser.add_argument("--prior-history", type=Path)
    parser.add_argument("--discovery-state", type=Path)
    parser.add_argument("--releases-state", type=Path)
    args = parser.parse_args(argv)
    def load(path):
        val = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(val, dict):
            raise ValueError("Expected research JSON object: "+str(path))
        return val
    history = load(args.prior_history) if args.prior_history and args.prior_history.exists() else {}
    discovery = load(args.discovery_state) if args.discovery_state else {}
    releases = load(args.releases_state) if args.releases_state else {}
    updated, receipt = issue_receipt(history, load(args.state), load(args.scan),
                                     load(args.desk), load(args.coverage),
                                     discovery=discovery,releases=releases)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(updated, indent=2, ensure_ascii=False)+"\n",encoding="utf-8")
    print(json.dumps({"receipt":receipt, "total_receipts":len(updated["receipts"]),
                      "website_deployment_verified":False},indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
