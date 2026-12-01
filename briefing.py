"""Fail-closed, editor-supplied EnergyBrew market brief overlays.

Publisher RSS contains only metadata. No headlines-only model creates facts
or automatic market price conclusions. Source-reviewed ORIGINAL drafts live in
a separate registry and are attached only when URL, exact headline and
publisher-source timestamp all match the collector item. Newsletter approval
and commercial reuse permissions remain a separate step.
"""
from __future__ import annotations
import json
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

STATUS = "source_reviewed_draft_not_approved"
FIELDS = ("summary", "market_takeaway", "watch")
MAX_CHARS = {"summary": 240, "market_takeaway": 190, "watch": 220}
MAX_WORDS = {"summary": 40, "market_takeaway": 30, "watch": 40}
SIGNAL_KINDS = frozenset(("Forecast", "Investment decision", "Negotiation",
                         "Reported possibility", "Company plan", "Approved grid plan",
                         "Preliminary vote", "Reported disruption", "Acquisition agreement", "Financing close"))
MARKET_LENSES = frozenset(("US LNG feedgas", "US gas-fired power",
                          "OPEC+ crude supply", "Global LNG flows",
                          "US power grid", "Asian LNG demand", "Global LNG supply", "European power supply", "Permian processing", "Mexico power investment"))
TIME_HORIZONS = frozenset(("Near term", "2027 transition", "June 2027 decision",
                          "2028+", "Multi-year transition", "Multi-year build",
                          "Through 2035"))

def valid_url(value):
    if not isinstance(value, str) or len(value) > 2048:
        return False
    parsed = urlsplit(value)
    return parsed.scheme in ("http", "https") and bool(parsed.hostname) and not parsed.username and not parsed.password

def clean_field(value, field):
    if not isinstance(value, str):
        raise ValueError(f"Missing briefing field: {field}")
    cleaned = " ".join(value.strip().split())
    if (len(cleaned) < 25 or len(cleaned) > MAX_CHARS[field] or len(cleaned.split()) > MAX_WORDS[field] or
            "<" in cleaned or ">" in cleaned or "\\x00" in cleaned):
        raise ValueError(f"Briefing field does not meet source-draft bounds: {field}")
    return cleaned

def load_registry(source):
    if source is None:
        return {}
    if isinstance(source, (str, Path)):
        source = json.loads(Path(source).read_text(encoding="utf-8"))
    if not isinstance(source, dict) or source.get("schema_version") != 1 or not isinstance(source.get("briefs"), list):
        raise ValueError("Invalid or unversioned editorial briefing registry")
    entries = {}
    for row in source["briefs"]:
        if not isinstance(row, dict):
            raise ValueError("Invalid briefing entry")
        url = row.get("url")
        title = row.get("title")
        basis = row.get("source_observed_time_utc")
        evidence = row.get("evidence_url")
        reviewed = row.get("source_review_date")
        corroboration = row.get("reviewed_source_url", url)
        if not valid_url(corroboration):
            raise ValueError("Invalid reviewed source URL")
        if not valid_url(url) or url != evidence or url in entries:
            raise ValueError("Briefing requires one unique original source URL as evidence")
        if not isinstance(title, str) or not 18 <= len(title) <= 300 or title != title.strip():
            raise ValueError("Briefing must match the original headline")
        try:
            timestamp = datetime.fromisoformat(str(basis).replace("Z", "+00:00"))
            check_date = datetime.strptime(str(reviewed), "%Y-%m-%d")
            if timestamp.tzinfo is None or check_date.year < 2025:
                raise ValueError("Missing sourced timestamp")
        except (ValueError, TypeError):
            raise ValueError("Briefing needs a dated, timezone-aware source")
        cleaned = {k: clean_field(row.get(k), k) for k in FIELDS}
        key_signal = row.get("key_signal")
        signal_kind = row.get("signal_kind")
        market_lens = row.get("market_lens")
        time_horizon = row.get("time_horizon")
        event_group = row.get("event_group")
        if (not isinstance(key_signal,str) or not 20 <= len(key_signal) <= 140
                or key_signal != key_signal.strip() or "<" in key_signal or ">" in key_signal):
            raise ValueError("Brief key signal requires a concise source-backed fact or labeled forecast")
        if signal_kind not in SIGNAL_KINDS or market_lens not in MARKET_LENSES or time_horizon not in TIME_HORIZONS:
            raise ValueError("Brief must classify status, affected market and time horizon")
        if not isinstance(event_group,str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*",event_group) or len(event_group)>80:
            raise ValueError("Brief must provide a stable event grouping key")
        if cleaned["market_takeaway"] == cleaned["summary"]:
            raise ValueError("Market impact must add information, not duplicate summary")
        entries[url] = {
            "title": title,
            "source_observed_time_utc": timestamp.isoformat(),
            "evidence_url": evidence,
            "reviewed_source_url": corroboration,
            "source_review_date": str(reviewed),
            "brief_status": STATUS,
            "key_signal":key_signal,
            "signal_kind":signal_kind,
            "market_lens":market_lens,
            "time_horizon":time_horizon,
            "event_group":event_group,
            **cleaned,
        }
    return entries

def match_brief(story, registry):
    if not isinstance(story, dict):
        return None
    brief = registry.get(story.get("url"))
    if not brief or brief["title"] != story.get("title"):
        return None
    try:
        observed = datetime.fromisoformat(str(story.get("observed_time_utc")).replace("Z", "+00:00"))
        if observed.tzinfo is None or observed.isoformat() != brief["source_observed_time_utc"]:
            return None
    except (ValueError, TypeError):
        return None
    return {k:v for k,v in brief.items() if k != "title" and k != "source_observed_time_utc"}

def attach_briefs(stories, source):
    registry = load_registry(source)
    matched = 0
    for story in stories:
        if brief := match_brief(story, registry):
            story.update(brief)
            matched += 1
    return matched

def main(argv=None):
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--registry", type=Path, required=True)
    p.add_argument("--desk", type=Path, required=True)
    args = p.parse_args(argv)
    registry = load_registry(args.registry)
    desk = json.loads(args.desk.read_text(encoding="utf-8"))
    stories = desk.get("stories") or []
    attached = sum(bool(match_brief(s, registry)) for s in stories)
    print(f"Source-reviewed, unapproved drafts: {attached}/{len(stories)} matched; no invented summaries; no newsletter approval.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
