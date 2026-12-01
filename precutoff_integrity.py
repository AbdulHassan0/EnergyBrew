"""Fail-closed handoff from pre-06:30 CT publisher collection to the research desk.

Only validates original publisher scans and metadata-only research outputs.
Does not fetch sources, approve stories, send email or grant reuse rights.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, time, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from source_catalog import DAILY_SOURCES, REFERENCE_SOURCES, PARKED_SOURCES
from research_desk import HELD_FROM_MAIN_STORYLIST

CHICAGO = ZoneInfo("America/Chicago")
MIN_CONNECTED_SHARE = 0.80
MAX_HANDOFF_LAG = timedelta(minutes=25)


def instant(raw):
    if not isinstance(raw, str):
        return None
    try:
        value = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    return value.astimezone(timezone.utc) if value.utcoffset() is not None else None


def validate_scan(state, scan, *, now=None):
    """A scan qualifies only if its ACTUAL completion preceded local 06:30."""
    now = now or datetime.now(timezone.utc)
    if now.utcoffset() is None:
        raise ValueError("Validation clock requires a timezone")
    now = now.astimezone(timezone.utc)
    completed = instant(scan.get("completed_utc"))
    if completed is None or not timedelta(0) <= now - completed <= MAX_HANDOFF_LAG:
        raise ValueError("Missing, future or stale real publisher completion timestamp")
    local = completed.astimezone(CHICAGO).time().replace(tzinfo=None)
    if not time(5, 5) <= local < time(6, 30):
        raise ValueError("Publisher RSS finished outside 05:05-06:29 Chicago; do not claim pre-cutoff delivery")
    expected = {name for name, _ in DAILY_SOURCES}
    sources = scan.get("sources")
    if not isinstance(sources, list) or len(sources) != len(expected):
        raise ValueError("Publisher scan does not contain all configured daily-source results")
    labels = [row.get("source") for row in sources if isinstance(row, dict)]
    if len(labels) != len(expected) or set(labels) != expected:
        raise ValueError("Missing/duplicate/unknown daily publisher in scan evidence")
    connected = sum(row.get("connected") is True for row in sources)
    if (scan.get("feeds_checked") != len(expected) or
            scan.get("feeds_connected") != connected or
            connected < (len(expected) * MIN_CONNECTED_SHARE) or
            scan.get("scan_state") not in ("healthy", "degraded")):
        raise ValueError("Real publisher quorum or collector status was not established")
    runs = state.get("runs")
    if not isinstance(runs, list) or not runs or instant(runs[-1].get("completed_utc")) != completed:
        raise ValueError("RSS state history does not contain the matching completed source scan")
    if not isinstance(state.get("articles"), list):
        raise ValueError("RSS metadata history missing")
    return completed


def validate_research(state, scan, desk, coverage, *, now=None):
    completed = validate_scan(state, scan, now=now)
    if instant(desk.get("generated_utc")) != completed:
        raise ValueError("Desk uses a different or fabricated research cutoff")
    if instant(coverage.get("generated_utc")) != completed:
        raise ValueError("Coverage evidence does not match real publisher scan")
    if desk.get("status") != "research_only_not_approved" or not isinstance(desk.get("stories"), list):
        raise ValueError("Missing explicit unapproved desk research status")
    stories = desk["stories"]
    if not stories:
        raise ValueError("No suitable research leads; keep previous public desk and report gap")
    refs = set(dict(REFERENCE_SOURCES)) | set(PARKED_SOURCES)
    urls = set()
    for row in stories:
        if not isinstance(row, dict):
            raise ValueError("Invalid research item")
        if row.get("editorial_status") != "research_only_not_approved":
            raise ValueError("Publication approval must not be inferred")
        if set(row.get("needs_editor_review") or ()) & HELD_FROM_MAIN_STORYLIST:
            raise ValueError("Held source leaked into main research shortlist")
        if row.get("origin") == "official_rss" and row.get("source") in refs:
            raise ValueError("Weekly or parked reference feed promoted to daily story")
        if not isinstance(row.get("url"), str) or not row["url"].startswith(("https://", "http://")) or row["url"] in urls:
            raise ValueError("Duplicate or unsafe research URL")
        urls.add(row["url"])
        for date_field in ("observed_time_utc", "first_collector_observed_utc"):
            value = row.get(date_field)
            if value is not None and (instant(value) is None or instant(value) > completed):
                raise ValueError("A future-observed/published lead appeared before editorial cutoff")
    return {"scan_completed_utc": completed.isoformat(), "selected_leads": len(stories),
            "publisher_feeds_connected": scan["feeds_connected"],
            "publication_approved": False, "newsletter_sent": False}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--state", type=Path, required=True)
    p.add_argument("--scan", type=Path, required=True)
    p.add_argument("--desk", type=Path)
    p.add_argument("--coverage", type=Path)
    args = p.parse_args(argv)
    state = json.loads(args.state.read_text(encoding="utf-8"))
    scan = json.loads(args.scan.read_text(encoding="utf-8"))
    completed = validate_scan(state, scan)
    if args.desk or args.coverage:
        if not (args.desk and args.coverage):
            p.error("--desk and --coverage must be supplied together")
        desk = json.loads(args.desk.read_text(encoding="utf-8"))
        cov = json.loads(args.coverage.read_text(encoding="utf-8"))
        print(json.dumps(validate_research(state, scan, desk, cov), indent=2))
    else:
        print(json.dumps({"eligible_research_cutoff_utc": completed.isoformat(),
                          "newsletter_sent": False}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
