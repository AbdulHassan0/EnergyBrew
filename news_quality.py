"""Metadata-only news selection and short-copy quality controls.

The compact focus queue is NOT a completed newsletter, published article
summary, or fact-checked source. It prevents unverified discovery dates and
issuer claims from being silently promoted to primary editorial news.

Source-evidence notes for the summary checker are processed in memory only:
do not persist licensed article text or editorial notes on a public branch.
"""
from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from event_dedup import same_event

BEATS = (
    "Natural Gas", "LNG", "Power & Electricity", "Oil & Energy",
    "Infrastructure & Investment", "Geopolitics",
)
FOCUS_MAX_STORIES = 18
FOCUS_MAX_PER_DOMAIN = 2
FOCUS_MAX_PER_BEAT = 4
FOCUS_WINDOW_HOURS = 30
REVIEW_WINDOW_HOURS = 24

BLOCKED_EDITORIAL_FLAGS = frozenset({
    "promotional_or_generic_marketing", "low_commercial_impact",
    "translation_and_source_review", "energy_market_exposure_inferred",
    "speculative_geopolitical_headline",
    "scheduled_statistical_product_notification_not_news",
    "reference_source_no_daily_news",
})
# These patterns identify explicitly stated market-moving actions, not
# inferred outcomes or a guarantee of market impact.
SIGNAL_PATTERNS = (
    ("supply_change", re.compile(
        r"\b(?:shut.?in|shutdown|halts?|suspends?|resumes?|restart|"
        r"disrupt(?:ed|ion|s)?|curtail(?:ment|s)?|outage|shortage|"
        r"production cut|supply cut|capacity cut|export ban)\b", re.I), 18),
    ("investment_decision", re.compile(
        r"\b(?:final investment decision|reaches fid|takes fid|"
        r"greenlights?|approves? construction|sanctions? project)\b", re.I), 17),
    ("regulatory_decision", re.compile(
        r"\b(?:ferc (?:approves?|rejects?|orders?)|"
        r"(?:permit|authorization|certificate) (?:approved|denied|issued)|"
        r"regulator (?:approves?|rejects?)|new sanctions?)\b", re.I), 15),
    ("commercial_contract", re.compile(
        r"\b(?:signs?|secures?|extends?|renews?)\b.{0,60}"
        r"\b(?:agreement|contract|offtake|supply deal)\b", re.I), 12),
    ("material_capacity", re.compile(
        r"\b\d+(?:\.\d+)?\s*(?:b(?:illion)?|million|mmcf/d|bcf/d|"
        r"mtpa|gw|mw|bpd|kbpd|mbpd)\b", re.I), 10),
    ("commodity_price", re.compile(
        r"\b(?:henry hub|wti|brent|ttf|crude|natural gas|lng)\b"
        r".{0,55}\b(?:prices?|futures?|benchmark)\b", re.I), 8),
)
SOURCE_BONUS = {
    "official_agency": 14,
    "system_operator_primary": 10,
    "specialist_publisher": 6,
}


def _as_utc(value):
    if not isinstance(value, str):
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return stamp.astimezone(timezone.utc) if stamp.tzinfo else None


def _priority(row, now):
    title = str(row.get("title") or "")
    stamp = _as_utc(row.get("observed_time_utc"))
    if not title or stamp is None:
        return None
    hours = (now - stamp).total_seconds() / 3600
    if hours < 0:
        return None
    signals = [tag for tag, pattern, _ in SIGNAL_PATTERNS if pattern.search(title)]
    market_bonus = sum(points for _, pattern, points in SIGNAL_PATTERNS
                       if pattern.search(title))
    age_penalty = min(25, int(hours // 6) * 3)
    score = int(row.get("relevance_score", 0) or 0) + market_bonus
    score += SOURCE_BONUS.get(row.get("source_class"), 0)
    score -= age_penalty
    return score, signals, hours


def _compact(row, priority, signals):
    """Only retain public metadata, never publisher bodies or generated facts."""
    return {
        "title": row["title"],
        "headline_word_count": len(re.findall(r"\b[\w]+(?:[-'][\w]+)*\b", row["title"])),
        "headline_needs_condensing": (
            len(row["title"]) > 110 or
            len(re.findall(r"\b[\w]+(?:[-'][\w]+)*\b", row["title"])) > 17
        ),
        "url": row["url"],
        "domain": row.get("domain"),
        "category": row["category"],
        "source": row.get("source"),
        "source_class": row.get("source_class"),
        "origin": row["origin"],
        "timestamp_basis": row.get("time_basis"),
        "observed_time_utc": row["observed_time_utc"],
        "priority_score": priority,
        "explicit_market_signals": signals,
        "source_facts_verified": False,
        "summary_status": "not_authored_requires_source_evidence",
        "suggested_summary_word_range": [30, 65],
        "estimated_original_article_read_minutes": None,
        "editorial_status": "candidate_only_not_approved",
        "related_reports": [],
    }


def _choose(candidates, *, limit, beat_limit, domain_limit):
    """Select diverse stories without creating stories for missing beats."""
    chosen = []
    counters = Counter()
    domains = Counter()
    seen = set()
    duplicates = 0

    def add(item):
        nonlocal duplicates
        row = item["row"]
        url, cat = row["url"], row["category"]
        domain = (row.get("domain") or urlsplit(url).hostname or "").lower()
        if url in seen:
            return False
        existing = next((x for x in chosen if same_event(x, row)), None)
        if existing is not None:
            existing["related_reports"].append({
                "url": url, "title": row["title"],
                "note": "Possible same event, not independent corroboration",
            })
            seen.add(url)
            duplicates += 1
            return False
        if counters[cat] >= beat_limit or domains[domain] >= domain_limit:
            return False
        x = _compact(row, item["priority"], item["signals"])
        chosen.append(x)
        counters[cat] += 1
        domains[domain] += 1
        seen.add(url)
        return True

    # A six-beat product benefits from breadth, but only if a qualifying
    # article actually exists; low-value filler is never invented.
    for beat in BEATS:
        if len(chosen) >= limit:
            break
        for item in candidates:
            if item["row"]["category"] == beat and add(item):
                break
    for item in candidates:
        if len(chosen) >= limit:
            break
        add(item)
    chosen.sort(key=lambda x: (-x["priority_score"], x["url"]))
    return chosen, duplicates


def curate_focus(rows, *, now, limit=FOCUS_MAX_STORIES):
    """Build a compact, time-bounded editorial triage queue from ranked leads.

    The primary queue permits publisher-dated RSS only. Date-only regulations,
    GDELT index observations and issuer announcements go to distinct review
    lanes, never masquerading as source-verified news.
    """
    if not isinstance(now, datetime) or now.utcoffset() is None:
        raise ValueError("Focus cutoff requires a timezone-aware datetime")
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 0:
        raise ValueError("Focus story limit must be a nonnegative integer")
    now = now.astimezone(timezone.utc)
    primary, unverified, issuers, date_only = [], [], [], []
    rejected = Counter()
    for row in rows:
        if not isinstance(row, dict):
            rejected["invalid_record"] += 1
            continue
        cat, url = row.get("category"), row.get("url")
        if cat not in BEATS or not isinstance(url, str) or not url.startswith(("https://", "http://")):
            rejected["invalid_category_or_url"] += 1
            continue
        # The original publisher/index time cannot prove EnergyBrew knew a
        # lead before the editorial cutoff. Do not leak post-cutoff arrivals
        # into historical research snapshots when first-local-observation is
        # available (legacy unknown observations remain explicit unknowns).
        first_local = _as_utc(row.get("first_collector_observed_utc"))
        if first_local is not None and first_local > now:
            rejected["first_local_observation_after_cutoff"] += 1
            continue
        detail = _priority(row, now)
        if detail is None:
            rejected["missing_or_future_timestamp"] += 1
            continue
        priority, signals, hours = detail
        if hours > FOCUS_WINDOW_HOURS:
            rejected["older_than_focus_window"] += 1
            continue
        if priority < 45:
            rejected["below_materiality_threshold"] += 1
            continue
        flags = set(row.get("needs_editor_review") or ())
        if flags & BLOCKED_EDITORIAL_FLAGS:
            rejected["editorial_risk_flags"] += 1
            continue
        origin = row.get("origin")
        item = {"row": row, "priority": priority, "signals": signals}
        if origin == "official_rss" and row.get("publisher_time_verified") is True:
            primary.append(item)
        elif hours <= REVIEW_WINDOW_HOURS and origin == "global_discovery":
            unverified.append(item)
        elif hours <= REVIEW_WINDOW_HOURS and origin == "company_announcement":
            issuers.append(item)
        elif origin == "regulatory_notice":
            date_only.append(item)
        else:
            rejected["not_eligible_for_primary_or_review"] += 1
    sort_key = lambda item: (-item["priority"], item["row"]["observed_time_utc"], item["row"]["url"])
    primary.sort(key=sort_key)
    unverified.sort(key=sort_key)
    issuers.sort(key=sort_key)
    date_only.sort(key=sort_key)
    prioritized, primary_duplicates = _choose(
        primary, limit=limit, beat_limit=FOCUS_MAX_PER_BEAT,
        domain_limit=FOCUS_MAX_PER_DOMAIN)
    discovery_review, _ = _choose(
        unverified, limit=6, beat_limit=2, domain_limit=2)
    issuer_review, _ = _choose(
        issuers, limit=2, beat_limit=2, domain_limit=1)
    regulatory_review, _ = _choose(
        date_only, limit=3, beat_limit=2, domain_limit=2)
    counts = Counter(item["category"] for item in prioritized)
    return {
        "generated_utc": now.isoformat(),
        "status": "research_triage_only_not_fact_checked",
        "focus_window_hours": FOCUS_WINDOW_HOURS,
        "max_primary_stories": limit,
        "primary_publisher_dated": prioritized,
        "primary_count": len(prioritized),
        "primary_beats": {beat: counts[beat] for beat in BEATS},
        "primary_missing_beats": [beat for beat in BEATS if counts[beat] == 0],
        "discovery_index_only_review": discovery_review,
        "issuer_claims_review": issuer_review,
        "regulatory_date_only_review": regulatory_review,
        "potential_duplicates_collapsed_in_primary": primary_duplicates,
        "excluded_reason_counts": dict(rejected),
        "source_text_available_for_summary": False,
        "briefs_written": 0,
        "rule": "No source bodies stored. Two-sentence summaries require separately checked source evidence and editorial review; index dates and claims never confer publication approval.",
    }


def review_short_summary(summary, source_evidence, *, mode="main"):
    """Mechanical TLDR-length gate; cannot establish factual correctness.

    Caller-provided evidence must be short, lawful notes from an authorized
    review process, never publisher text persisted on a public repository.
    Every numeric claim must appear in evidence. Passing still means review.
    """
    if mode not in ("main", "quick"):
        raise ValueError("Unknown summary mode")
    if not isinstance(summary, str):
        summary = ""
    summary = " ".join(summary.split())
    evidence = [str(x).strip() for x in source_evidence
                if isinstance(x, str) and x.strip()] if isinstance(source_evidence, (list, tuple)) else []
    errors = []
    tokens = re.findall(r"\b[\w]+(?:['’-][\w]+)*\b", summary)
    low, high = (30, 65) if mode == "main" else (8, 30)
    if not low <= len(tokens) <= high:
        errors.append("summary_word_count_out_of_range")
    # U.S., U.K., E.U. etc. are abbreviations, not sentence endings.
    # Mask only initial-based abbreviations while counting sentences;
    # the saved original summary remains untouched.
    segmentation_copy = re.sub(
        r"\b(?:[A-Za-z]\.){2,}",
        lambda m: m.group().replace(".", "\u2027"),
        summary,
    )
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", segmentation_copy) if s]
    if len(sentences) != (2 if mode == "main" else 1) or not summary.endswith((".", "!", "?")):
        errors.append("summary_sentence_count_or_punctuation")
    if not evidence:
        errors.append("missing_reviewed_source_evidence")
    if any(marker in summary.lower() for marker in ("click here", "game-changer", "you won't believe")):
        errors.append("clickbait_or_promotional_copy")
    # Numeric comparison is a basic guardrail, not a semantic fact-check.
    # Require the same unit/value tokens in the evidence (e.g. 40%, $2.3b).
    amount_re = re.compile(r"(?<![\w])[$€£]?\d[\d,]*(?:\.\d+)?(?:\s*(?:%|x|billion|million|trillion|gw|mw|mtpa|bcf/d|mmcf/d|bpd))?(?![\w])", re.I)
    value_norm = lambda s: re.sub(r"\s+", "", s.lower().replace(",", ""))
    supported = {value_norm(m.group()) for text in evidence for m in amount_re.finditer(text)}
    unsupported = sorted({value_norm(m.group()) for m in amount_re.finditer(summary)} - supported)
    if unsupported:
        errors.append("numeric_claim_not_present_in_evidence")
    return {
        "status": "blocked" if errors else "mechanically_valid_still_requires_fact_review",
        "mode": mode,
        "word_count": len(tokens),
        "sentence_count": len(sentences),
        "unsupported_numeric_claims": unsupported,
        "errors": errors,
        "factual_accuracy_verified": False,
        "publication_approved": False,
    }
