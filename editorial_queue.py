"""Offline, evidence-first EnergyBrew editorial source-review queue.

This reads only the saved research desk and manually source-read brief registry.
It does not fetch copyrighted article bodies, write summaries, corroborate claims,
approve publication, or silently turn index times into publisher timestamps.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from briefing import STATUS, load_registry, match_brief
from site_builder import CATEGORIES
from market_intelligence import headline_intelligence
from news_quality import BLOCKED_EDITORIAL_FLAGS
from briefing import valid_url
import math
from collections import Counter

MAX_MORNING_AGE_HOURS = 48
REVIEW_LIMIT_PER_BEAT = 5


def instant(raw):
    if not isinstance(raw, str):
        return None
    try:
        value = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return value.astimezone(timezone.utc) if value.tzinfo else None
    except ValueError:
        return None


def freshness(story, as_of):
    observed = instant(story.get("observed_time_utc"))
    if not observed:
        return None
    hours = (as_of - observed).total_seconds() / 3600
    return round(hours, 2) if 0 <= hours <= MAX_MORNING_AGE_HOURS else None


def current_brief(story, registry, as_of):
    return freshness(story, as_of) is not None and match_brief(story, registry) is not None


def review_queue(desk, briefs, *, now=None, max_per_beat=REVIEW_LIMIT_PER_BEAT):
    if not isinstance(desk, dict) or not isinstance(desk.get("stories"), list):
        raise ValueError("Missing real desk research stories")
    cutoff = instant(desk.get("generated_utc"))
    if not cutoff:
        raise ValueError("Source desk missing timezone-aware scan cutoff")
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None or now < cutoff:
        raise ValueError("Cannot create current editorial review from a future scan")
    if not 1 <= max_per_beat <= 25:
        raise ValueError("Review candidates per beat out of range")
    registry = load_registry(briefs)
    selected = desk["stories"]
    used_urls = set()
    normalized = []
    for story in selected:
        if not isinstance(story, dict):
            continue
        url = story.get("url")
        if not valid_url(url) or url in used_urls:
            continue
        if not isinstance(story.get("title"), str) or story.get("category") not in CATEGORIES:
            continue
        if story.get("source_role") == "official_data_product_notification" or set(story.get("needs_editor_review") or ()) & BLOCKED_EDITORIAL_FLAGS:
            continue
        used_urls.add(url)
        normalized.append(story)

    # Do not disguise a stale index as a fresh review backlog. A snapshot older
    # than 24h must explicitly report stale source coverage even if some
    # article timestamps happen to fall inside a 48h article window.
    snapshot_age = round((now - cutoff).total_seconds() / 3600, 2)
    as_of = max(now, cutoff)
    by_beat = {}
    chosen_events = set()
    for beat in ("Geopolitics", *(b for b in CATEGORIES if b != "Geopolitics")):
        stories = [x for x in normalized if x["category"] == beat]
        matched = [x for x in stories if current_brief(x, registry, as_of)]
        brief_selection = []
        for story in matched:
            event_key = match_brief(story, registry)["event_group"]
            if event_key not in chosen_events and len(brief_selection) < 3:
                chosen_events.add(event_key)
                brief_selection.append(story)

        stale_briefs = [x for x in stories if match_brief(x, registry) and freshness(x, as_of) is None]
        pending = []
        for story in stories:
            if match_brief(story, registry) or freshness(story, as_of) is None:
                continue
            original_date = story.get("publisher_time_verified") is True and story.get("origin") == "official_rss"
            rank = story.get("relevance_score")
            rank = max(0, min(int(rank), 100)) if isinstance(rank, (int, float)) and not isinstance(rank, bool) and math.isfinite(rank) else 0
            intelligence = headline_intelligence(story["title"], beat)
            pending.append({
                "title": story["title"],
                "original_source_url": story["url"],
                "publisher_or_provider": story.get("source") or story.get("domain") or "Unverified source",
                "source_date_basis": story.get("time_basis") or "unknown",
                "source_date_utc": story.get("observed_time_utc"),
                "source_age_hours_on_own_basis": freshness(story, as_of),
                "source_time_status": "publisher_rss_time" if original_date else "provider_index_or_unverified_time",
                "original_publisher_time_verified": bool(original_date),
                "collector_relevance_heuristic": rank,
                "market_intelligence": intelligence,
                "review_required": [
                    "Read original and confirm publisher identity, facts, numbers and event date",
                    intelligence["research_question"],
                    "Explain supply/demand, prices or infrastructure pathways without inventing impacts",
                    "Write an original summary, conditional market takeaway and measurable watch item",
                ],
                "newsletter_approved": False,
            })
        # Qualified publisher timestamps are easier to prioritize than
        # discovery links, but do NOT become evidence of editorial approval.
        pending.sort(key=lambda x: (
            not x["original_publisher_time_verified"],
            x["market_intelligence"]["editorial_triage"] != "priority_source_verification",
            -x["collector_relevance_heuristic"],
            x["source_age_hours_on_own_basis"],
            x["title"],
        ))
        by_beat[beat] = {
            "selected_source_links": len(stories),
            "current_source_read_briefs": len(brief_selection),
            "older_source_read_briefs": len(stale_briefs),
            "current_unreviewed_leads": len(pending),
            "priority_verification_leads": sum(x["market_intelligence"]["editorial_triage"] == "priority_source_verification" for x in pending),
            "event_stage_counts": dict(Counter(x["market_intelligence"]["event_stage"] for x in pending)),
            "coverage_action": ("review_available_sources" if pending else "expand_source_coverage") if not brief_selection else "maintain_coverage",
            "coverage_gap": len(brief_selection) == 0,
            "candidates": pending[:max_per_beat],
            "further_candidates_not_shown": max(0, len(pending) - max_per_beat),
        }

    groups = sorted(CATEGORIES, key=lambda c: (
        not by_beat[c]["coverage_gap"],
        -by_beat[c]["priority_verification_leads"],
        -by_beat[c]["current_unreviewed_leads"],
        CATEGORIES.index(c),
    ))
    queue = {
        "status": "source_metadata_only_editorial_review_queue",
        "source_desk_cutoff_utc": cutoff.isoformat(),
        "review_report_generated_utc": now.isoformat(),
        "source_snapshot_age_hours": snapshot_age,
        "snapshot_current": snapshot_age <= 24,
        "brief_registry_count": len(registry),
        "current_briefs_without_duplicate_market_events": len(chosen_events),
        "beats_with_current_briefs": sum(bool(by_beat[b]["current_source_read_briefs"]) for b in CATEGORIES),
        "beats_with_zero_current_briefs": [b for b in CATEGORIES if by_beat[b]["coverage_gap"]],
        "total_current_unreviewed_leads": sum(by_beat[b]["current_unreviewed_leads"] for b in CATEGORIES),
        "review_priority_order": groups,
        "total_priority_verification_leads": sum(by_beat[b]["priority_verification_leads"] for b in CATEGORIES),
        "beats_needing_source_expansion": [b for b in CATEGORIES if by_beat[b]["coverage_action"] == "expand_source_coverage"],
        "by_beat": by_beat,
        "source_requests_made": 0,
        "article_bodies_retrieved": 0,
        "summaries_generated": 0,
        "editorial_approval_granted": False,
        "newsletter_sent": False,
        "notes": [
            "Counts represent source-linked research, not verified, approved news.",
            "Article freshness uses each record's stated timestamp basis. GDELT index time is not a publisher publication time.",
            "Old source-read drafts may stay in the editor registry but do not count as current morning news.",
            "This review queue alone does not authorize article body scraping, syndication, or sending emails.",
        ],
    }
    return queue


def markdown_report(q):
    lines = [
        "# EnergyBrew — source-review priorities",
        "",
        f"Original saved research cutoff: {q['source_desk_cutoff_utc']}",
        f"Queue calculated at: {q['review_report_generated_utc']}",
        f"Snapshot age: {q['source_snapshot_age_hours']} hours; current within 24h: {q['snapshot_current']}",
        f"Current distinct market briefs: {q['current_briefs_without_duplicate_market_events']}; sectors covered: {q['beats_with_current_briefs']}/6",
        f"Fresh unreviewed source links: {q['total_current_unreviewed_leads']}",
        f"Urgent source-verification leads: {q['total_priority_verification_leads']}",
        "Headline event labels and quantities are unverified screening signals, not market conclusions.",
        "**Not approved for publishing. No source scraping, fact-checking claims or newsletter delivery.**",
        "",
    ]
    for beat in q["review_priority_order"]:
        section = q["by_beat"][beat]
        lines += [
            f"## {beat}",
            f"Current briefs: {section['current_source_read_briefs']} | Older briefs: {section['older_source_read_briefs']} | Pending recent leads: {section['current_unreviewed_leads']}",
            f"Coverage action: {section['coverage_action']} | Priority verification leads: {section['priority_verification_leads']}",
            "",
        ]
        if not section["candidates"]:
            lines.append("No recent unreviewed leads in the saved source shortlist. Expand sources if coverage is missing; never invent an article.")
            lines.append("")
            continue
        for i, story in enumerate(section["candidates"], 1):
            intel = story["market_intelligence"]
            lines += [
                f"{i}. **{story['title']}**",
                f"   - Source: {story['publisher_or_provider']} | {story['source_time_status']} | {story['source_date_utc']}",
                f"   - [Read original]({story['original_source_url']})",
                f"   - Collector relevance heuristic: {story['collector_relevance_heuristic']} (not an editorial rating)",
                f"   - Headline-only event label: {intel['event_stage']}",
                f"   - Figures to check: {', '.join(intel['quantities_quoted_from_headline']) or 'None stated'}",
                f"   - Verify: {intel['research_question']}",
            ]
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--desk", type=Path, required=True)
    p.add_argument("--briefs", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--markdown", type=Path, required=True)
    args = p.parse_args(argv)
    desk = json.loads(args.desk.read_text(encoding="utf-8"))
    briefs = json.loads(args.briefs.read_text(encoding="utf-8"))
    result = review_queue(desk, briefs)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.markdown.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    args.markdown.write_text(markdown_report(result), encoding="utf-8")
    print(f"Editorial queue: {result['current_briefs_without_duplicate_market_events']} current unique market briefs; "
          f"{result['total_current_unreviewed_leads']} recent leads awaiting source review; "
          f"{len(result['beats_with_zero_current_briefs'])} uncovered sectors. "
          f"No article text fetched, no summaries invented, no email sent.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
