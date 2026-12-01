"""Respect publisher RSS rate limits across scans and process restarts.

Only source-level HTTP 429 creates a cooldown. These records are stored in
publisher source_health, NOT in article metadata. Skipped polls are recorded as
unknown source coverage, never successful collection.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

MAX_PAUSE = 24 * 3600
FIRST_PAUSE = 6 * 3600


def utc_time(value):
    if not isinstance(value, str) or not value:
        return None
    try:
        t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t.astimezone(timezone.utc) if t.tzinfo else None


def cooldown_until(prior, now):
    """Return an active cooldown, never impute a missing expiration time."""
    if not isinstance(prior, dict):
        return None
    until = utc_time(prior.get("rate_limit_cooldown_until_utc"))
    return until if until is not None and until > now else None


def retry_after_delay(headers, now):
    """Honor both Retry-After seconds and HTTP-date (bounded to one day)."""
    if not headers:
        return 0
    value = headers.get("Retry-After")
    if not value:
        return 0
    try:
        seconds = int(value)
    except (TypeError, ValueError, OverflowError):
        try:
            parsed = parsedate_to_datetime(value)
            seconds = int((parsed.astimezone(timezone.utc) - now).total_seconds()) \
                if parsed.tzinfo else 0
        except (TypeError, ValueError, OverflowError, IndexError):
            seconds = 0
    return max(0, min(MAX_PAUSE, seconds))


def backoff_seconds(streak, headers, now):
    retry = retry_after_delay(headers, now)
    own = min(MAX_PAUSE, FIRST_PAUSE * (2 ** min(max(1, int(streak))-1, 2)))
    return min(MAX_PAUSE, max(own, retry))


def skipped_feed_urls(sources, state_path, now):
    """Compute source exclusions BEFORE the concurrent prefetch starts.

    A delayed skip in collector.collect is insufficient: the threadpool starts
    real network requests eagerly, before the per-source loop reads health.
    """
    state_path = Path(state_path)
    if not state_path.exists():
        return set()
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError("Cannot safely inspect RSS state for upstream cooldowns") from exc
    if not isinstance(state, dict) or not isinstance(state.get("source_health", {}), dict):
        raise ValueError("Invalid RSS source-health state; no network requests launched")
    health = state.get("source_health", {})
    return {url for name, url in sources
            if cooldown_until(health.get(name), now) is not None}
