"""Fail-closed, editor-supplied EnergyBrew market brief overlays.

Publisher RSS contains only metadata. No headlines-only model creates facts
or automatic market price conclusions. Source-reviewed ORIGINAL drafts live in
a separate registry and are attached only when URL, exact headline and
publisher-source timestamp all match the collector item. Newsletter approval
and commercial reuse permissions remain a separate step.
"""
from __future__ import annotations
import json
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

STATUS = "source_reviewed_draft_not_approved"
FIELDS = ("summary", "market_takeaway", "watch")
MAX_CHARS = {"summary": 460, "market_takeaway": 320, "watch": 220}

def valid_url(value):
    if not isinstance(value, str) or len(value) > 2048:
        return False
    parsed = urlsplit(value)
    return parsed.scheme in ("http", "https") and bool(parsed.hostname) and not parsed.username and not parsed.password

def clean_field(value, field):
    if not isinstance(value, str):
        raise ValueError(f"Missing briefing field: {field}")
    cleaned = " ".join(value.strip().split())
    if (len(cleaned) < 25 or len(cleaned) > MAX_CHARS[field] or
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
        if cleaned["market_takeaway"] == cleaned["summary"]:
            raise ValueError("Market impact must add information, not duplicate summary")
        entries[url] = {
            "title": title,
            "source_observed_time_utc": timestamp.isoformat(),
            "evidence_url": evidence,
            "source_review_date": str(reviewed),
            "brief_status": STATUS,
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
