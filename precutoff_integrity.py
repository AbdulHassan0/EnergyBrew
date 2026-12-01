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
from collector import clean_url
from sector_source_coverage import audit as source_coverage_audit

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


def _origin_index(state, discovery, releases):
    """Canonical URL and origin must resolve to actual saved source metadata."""
    raw_sets = (
        ("official_rss", state.get("articles", [])),
        ("regulatory_notice", state.get("articles", [])),
        ("global_discovery", (discovery or {}).get("leads", [])),
        ("company_announcement", (releases or {}).get("leads", [])),
    )
    records = {}
    for origin, rows in raw_sets:
        if not isinstance(rows, list):
            raise ValueError("Invalid source metadata records for " + origin)
        for source in rows:
            if not isinstance(source, dict):
                continue
            if origin == "official_rss" and source.get("published_precision","timestamp") != "timestamp":
                continue
            if origin == "regulatory_notice" and source.get("published_precision") != "day":
                continue
            url = clean_url(str(source.get("url") or ""))
            if not url:
                continue
            records.setdefault((origin,url), []).append(source)
    return records


def _matching_source(lead, index):
    origin, link = lead.get("origin"), lead.get("url")
    # Preserve source-reported dates and source attribution, not just URL.
    title = " ".join(str(lead.get("title") or "").split())
    published = instant(lead.get("observed_time_utc"))
    first_seen = instant(lead.get("first_collector_observed_utc"))
    for source in index.get((origin, link), []):
        raw_title = " ".join(str(source.get("title") or "").split())[:300]
        raw_first = instant(source.get("first_collector_observed_utc")
                            or source.get("first_collected_utc"))
        if origin in ("official_rss","regulatory_notice"):
            timestamp = instant(source.get("published_utc"))
            label = source.get("source")
        elif origin == "company_announcement":
            timestamp = instant(source.get("feed_published_utc"))
            label = source.get("provider") or "Research provider"
        else:
            timestamp = instant(source.get("google_news_feed_utc")
                                if source.get("discovery_provider")=="Google News RSS Search"
                                else source.get("gdelt_first_seen_utc"))
            label = source.get("provider") or source.get("discovery_provider") or "Research provider"
        if (raw_title == title and timestamp == published and
                raw_first == first_seen and str(label) == str(lead.get("source"))):
            return True
    return False


def validate_research(state, scan, desk, coverage, *, discovery=None, releases=None, now=None):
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
    source_index = _origin_index(state, discovery, releases)
    # Recompute independent coverage from the SAME retained RSS state so
    # fabricated publisher counts cannot turn a morning readiness report green.
    actual_coverage = source_coverage_audit(state, scan, now=completed)
    if not isinstance(coverage.get("beat_health"), dict):
        raise ValueError("Missing genuine publisher diversity audit evidence")
    for beat, observed in actual_coverage["beat_health"].items():
        saved = coverage["beat_health"].get(beat)
        if not isinstance(saved, dict) or any(
            saved.get(field) != observed.get(field)
            for field in ("status", "publisher_dated_leads_24h",
                          "independent_editorial_publisher_count",
                          "independent_editorial_domain_count",
                          "distinct_editorial_events_24h")
        ):
            raise ValueError("Publisher source diversity report mismatches actual RSS evidence: "+beat)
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
        if not _matching_source(row, source_index):
            raise ValueError("Research story has no matching original source URL, title, origin, timestamp and attribution")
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
    p.add_argument("--discovery-state", type=Path)
    p.add_argument("--releases-state", type=Path)
    args = p.parse_args(argv)
    state = json.loads(args.state.read_text(encoding="utf-8"))
    scan = json.loads(args.scan.read_text(encoding="utf-8"))
    completed = validate_scan(state, scan)
    if args.desk or args.coverage:
        if not (args.desk and args.coverage):
            p.error("--desk and --coverage must be supplied together")
        desk = json.loads(args.desk.read_text(encoding="utf-8"))
        cov = json.loads(args.coverage.read_text(encoding="utf-8"))
        disc = json.loads(args.discovery_state.read_text(encoding="utf-8")) if args.discovery_state else {}
        release = json.loads(args.releases_state.read_text(encoding="utf-8")) if args.releases_state else {}
        print(json.dumps(validate_research(state, scan, desk, cov,
                                            discovery=disc,releases=release), indent=2))
    else:
        print(json.dumps({"eligible_research_cutoff_utc": completed.isoformat(),
                          "newsletter_sent": False}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
