"""EnergyBrew: standalone, source-aware RSS collection pilot.
Python standard library only; never publishes or emails. All observations remain research leads.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET
from collections import Counter
from editorial import evaluate, normalized_event_title, non_article_reason
from rss_cooldown import cooldown_until, backoff_seconds, skipped_feed_urls

SOURCES = [
    ("EIA Today in Energy", "https://www.eia.gov/rss/todayinenergy.xml"),
    # Publisher-advertised EIA product notifications: 5 fresh links / 24h
    # on an actual hosted probe, 2026-12-01. Verify market relevance per item.
    ("EIA What's New", "https://www.eia.gov/about/new/WNtest3.php"),
    ("EIA Press Releases", "https://www.eia.gov/rss/press_rss.xml"),
    ("EIA Congressional Testimony", "https://www.eia.gov/rss/testimony.xml"),
    ("EIA Presentations", "https://www.eia.gov/rss/presentations.xml"),
    ("DOE Energy News", "https://www.energy.gov/rss/energygov/2193718"),
    ("DOE Grid Deployment", "https://www.energy.gov/rss/oe/4819948"),
    ("US NRC Nuclear News", "https://www.nrc.gov/public-involve/rss?feed=news"),
    ("DOE Hydrocarbons Releases", "https://www.energy.gov/rss/hgeo/2282977"),
    ("DOE Hydrocarbons Blog", "https://www.energy.gov/rss/hgeo/2283029"),
    ("European Commission DG Energy", "https://energy.ec.europa.eu/node/2/rss_en"),
    ("Federal Register notices", "https://www.federalregister.gov/api/v1/documents.rss?conditions%5Bagencies%5D%5B%5D=federal-energy-regulatory-commission"),
    # Validated on an internet-connected GitHub Actions runner 2026-11-18.
    # Independent publisher RSS metadata only; no article bodies or reprint permission.
    ("Offshore Energy News", "https://www.offshore-energy.biz/feed"),
    ("OilPrice.com News", "https://oilprice.com/rss.xml"),
    ("Utility Dive News", "https://www.utilitydive.com/feeds/news/"),
    ("PJM Inside Lines", "https://insidelines.pjm.com/feed/"),
    # Original independent system operator. RSS explicitly advertised at
    # iso-ne.com; hosted probe parsed 10 items on 2026-12-01.
    ("ISO New England Newswire", "https://isonewswire.com/feed/"),
]
USER_AGENT = "EnergyBrewResearchCollector/1.0 (+https://github.com/AbdulHassan0/EnergyBrew)"
DROP_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term", "fbclid", "gclid", "access_token", "apikey", "api_key", "auth", "sessionid", "password", "token"}
MAX_BYTES = 2_000_000
MIN_HEALTHY_FEED_RATIO = 0.8
MAX_TRANSIENT_RETRIES = 1
FRAGILE_SOURCE_EXTRA_RETRIES = frozenset({"PJM Inside Lines"})
# Same official PJM publisher, independently validated as parsable Atom RSS
# from an internet-connected GitHub Actions runner on 2026-11-19.
# This is strictly an on-demand last-resort alternate after transient primary
# failures, not a repair of malformed XML and not an additional news publisher.
SOURCE_FALLBACKS = {
    "PJM Inside Lines": "https://insidelines.pjm.com/feed/atom/",
}
# Federal Register is an official daily publication: the date is meaningful,
# but its feed clock is NOT evidence of an intraday publication timestamp.
DAY_PRECISION_SOURCES = {"Federal Register notices"}
DATA_PRODUCT_SOURCES = {"EIA What's New"}
SPECIALIST_NEWS_SOURCES = {"Offshore Energy News", "OilPrice.com News", "Utility Dive News"}
SYSTEM_OPERATOR_SOURCES = {"PJM Inside Lines", "ISO New England Newswire"}
FORMER_FEDERAL_REGISTER_LABELS = {"Federal Register FERC notices", "Federal Register DOE notices"}

def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()

def child_text(node, names: tuple[str, ...]) -> str:
    for ch in node:
        if local(ch.tag) in names:
            val = "".join(ch.itertext()).strip()
            if val:
                return re.sub(r"\s+", " ", val)
    return ""

def article_link(node):
    for ch in node:
        if local(ch.tag) == "link":
            candidate = ch.attrib.get("href") or (ch.text or "").strip()
            if (not ch.attrib.get("rel") or ch.attrib.get("rel") == "alternate") and candidate.startswith(("http://", "https://")):
                return candidate
    return ""

def published_date(node):
    # Do not treat 'updated', crawl time, or index time as publication time.
    for ch in node:
        if local(ch.tag) not in ("pubdate", "published", "issued", "date"):
            continue
        raw = (ch.text or "").strip()
        if not raw or re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
            continue
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            try:
                dt = parsedate_to_datetime(raw)
            except (ValueError, TypeError, IndexError):
                continue
        if dt.tzinfo is None or dt.utcoffset() is None:
            continue
        return dt.astimezone(timezone.utc)
    return None

def publication_day_only(node):
    """Official day-only record: preserve the date WITHOUT inventing a release clock."""
    for ch in node:
        if local(ch.tag) in ("pubdate", "published", "issued", "date"):
            raw=(ch.text or "").strip()
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
                try:
                    return datetime.fromisoformat(raw).replace(tzinfo=timezone.utc)
                except ValueError:
                    return None
    return None


def feed_newest_published(xml_bytes):
    """Read the publisher-provided newest date independent of a 48-hour selection."""
    root=ET.fromstring(xml_bytes)
    stamps=[]
    for node in root.iter():
        if local(node.tag) not in ("item","entry"):
            continue
        dt=published_date(node) or publication_day_only(node)
        if dt:
            stamps.append(dt)
    return max(stamps).isoformat() if stamps else None


def clean_url(url):
    """Canonicalize article links; never retain credentials or token-like query values."""
    if not isinstance(url, str) or len(url) > 4096 or any(ch in url for ch in "\r\n\x00"):
        return ""
    try:
        p = urlsplit(url.strip())
        if p.scheme.lower() not in ("http", "https") or not p.hostname or p.username or p.password:
            return ""
        qs = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
              if k.lower() not in DROP_PARAMS]
        return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path.rstrip("/") or "/", urlencode(qs), ""))
    except ValueError:
        return ""

def is_article_url(url):
    """Do not mistake a publisher home page for an individual article/filing link."""
    if not url:
        return False
    p = urlsplit(url)
    stem=p.path.strip("/").lower()
    return bool(p.query or stem not in ("", "index.html", "index.php", "home"))


def classify(title, summary):
    """Use the exact same six-beat scoring rules as all other collection lanes."""
    result = evaluate(title, summary)
    return result["category"], result["relevance_score"]

def parse_feed(xml_bytes, source_name, now, hours, date_precision="timestamp"):
    root = ET.fromstring(xml_bytes)
    nodes = [n for n in root.iter() if local(n.tag) in ("item", "entry")]
    if local(root.tag) not in ("rss", "rdf", "feed"):
        raise ValueError("Not a recognizable RSS/Atom feed")
    if local(root.tag) == "rss" and not any(local(ch.tag) == "channel" for ch in root):
        raise ValueError("RSS response missing its required channel element")
    accepted, rejected = [], {"undated": 0, "old": 0, "future": 0, "invalid_link": 0, "homepage_link": 0, "non_article": 0}
    for node in nodes:
        title = child_text(node, ("title",))
        link = clean_url(article_link(node))
        dt = published_date(node)
        if dt is None and date_precision == "day":
            dt = publication_day_only(node)
        if not title or not link:
            rejected["invalid_link"] += 1
            continue
        if not is_article_url(link):
            rejected["homepage_link"] += 1
            continue
        if dt is None:
            rejected["undated"] += 1
            continue
        if dt > now + timedelta(minutes=10):
            rejected["future"] += 1
            continue
        if date_precision == "day":
            # A regulatory publication date is never an intraday timestamp,
            # even when the upstream RSS puts an arbitrary clock on it.
            dt = datetime.combine(dt.date(), datetime.min.time(), tzinfo=timezone.utc)
        if dt < now - timedelta(hours=hours):
            rejected["old"] += 1
            continue
        if non_article_reason(title, link):
            rejected["non_article"] += 1
            continue
        quality = evaluate(title)  # stable title-only scoring: no transient excerpt dependence
        is_precise = date_precision == "timestamp"
        data_product = source_name in DATA_PRODUCT_SOURCES
        category, score = quality["category"], quality["relevance_score"]
        identity = link.encode("utf-8")  # URL is stable even when publisher GUID or feed changes
        accepted.append({
            "id": hashlib.sha256(identity).hexdigest()[:24],
            "title": title[:300], "url": link, "source": source_name,
            "source_class": ("specialist_publisher" if source_name in SPECIALIST_NEWS_SOURCES
                             else "system_operator_primary" if source_name in SYSTEM_OPERATOR_SOURCES
                             else "official_agency"),
            "published_utc": dt.isoformat(), "category": category,
            "source_role": ("official_data_product_notification" if data_product
                            else "publisher_news_or_official_notice"),
            "published_precision": date_precision,
            "relevance_score": score, "keyword_matches": len(quality["evidence"]),
            "editorial_candidate": bool(quality["editorial_candidate"] and is_precise
                                        and not data_product),
            "relevance_evidence": quality["evidence"],
            "status": "research_only_unverified" if is_precise else "research_date_only",
        })
    return accepted, rejected, len(nodes)

class FeedHTTPStatusError(ValueError):
    """A non-2xx status returned by an injected or real feed transport."""
    def __init__(self, status):
        self.status = status
        super().__init__(f"Source returned HTTP {status} rather than a successful feed response")


def retryable_feed_error(exc):
    """Retry only transient failures. Respect explicit 429/rate-limit responses."""
    if isinstance(exc, FeedHTTPStatusError):
        return 500 <= exc.status <= 599
    if isinstance(exc, HTTPError):
        return 500 <= exc.code <= 599
    if isinstance(exc, ET.ParseError):
        return True  # transient malformed upstream XML, never silently repaired
    return isinstance(exc, (URLError, TimeoutError, ConnectionError, OSError))


def max_feed_attempts(name):
    return 1 + MAX_TRANSIENT_RETRIES + int(name in FRAGILE_SOURCE_EXTRA_RETRIES)


def fetch_feed(url):
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/atom+xml, text/xml, application/xml"})
    with urlopen(request, timeout=20) as response:
        payload = response.read(MAX_BYTES + 1)
        if len(payload) > MAX_BYTES:
            raise ValueError("Feed exceeded 2 MB safety limit")
        return payload, response.status

def collect(state_path, outdir, hours=48, now=None, fetcher=None, completion_clock=None):
    injected_clock = now is not None
    now = now or datetime.now(timezone.utc)
    fetcher = fetcher or fetch_feed
    if state_path.exists():
        try:
            previous = json.loads(state_path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            raise ValueError("Existing state unreadable; refusing to erase its history")
    else:
        previous = {"articles": [], "runs": [], "source_health": {}}
    if not isinstance(previous, dict) or not isinstance(previous.get("articles"), list) or not isinstance(previous.get("runs"), list):
        raise ValueError("Invalid publisher state schema; refusing to overwrite history")
    articles = {}
    seen_urls = {}
    # Fold past repeated publisher URLs before calculating counts.
    # The earlier two Federal Register queries returned the same documents.
    for old in previous.get("articles", []):
        item = dict(old)
        if item.get("source") in FORMER_FEDERAL_REGISTER_LABELS:
            item["source"] = "Federal Register notices"
            item["published_precision"] = "day"
            item["editorial_candidate"] = False
            item["status"] = "research_date_only"
        url = clean_url(item.get("url", ""))
        if not url:
            continue
        if url in seen_urls:
            first = articles[seen_urls[url]]
            first.setdefault("also_seen_in", [])
            if item["source"] != first["source"] and item["source"] not in first["also_seen_in"]:
                first["also_seen_in"].append(item["source"])
            continue
        item["url"] = url
        item.pop("summary_excerpt", None)  # legacy state migration: no publisher excerpt in public history
        item["id"] = hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]
        articles[item["id"]] = item
        seen_urls[url] = item["id"]
    # Re-evaluate all research records: an upgraded sector model can recover
    # previously missed pipeline notices without altering publication approval.
    for existing in articles.values():
        quality = evaluate(existing.get("title",""))  # never persist publisher excerpts
        if existing.get("source") in DATA_PRODUCT_SOURCES:
            # Clear earlier erroneously promoted recurring EIA data product releases.
            existing["source_role"] = "official_data_product_notification"
        existing.update(category=quality["category"], relevance_score=quality["relevance_score"],
            editorial_candidate=bool(quality["editorial_candidate"]
                                     and not non_article_reason(existing.get("title",""), existing.get("url",""))
                                     and existing.get("published_precision","timestamp") == "timestamp"
                                     and existing.get("source") not in DATA_PRODUCT_SOURCES),
            relevance_evidence=quality["evidence"],
            published_precision=existing.get("published_precision","timestamp"))
    old_source_health = previous.get("source_health", {})
    if not isinstance(old_source_health, dict):
        raise ValueError("Existing source health malformed; refusing overwrite")
    results, new_count = [], 0
    publisher_timestamp_conflicts = 0
    new_article_ids = set()  # never invent first-seen times for legacy state
    observed_article_ids = set()  # only URLs reobserved in a parsed feed
    for name, url in SOURCES:
        row = {"source": name, "url": url, "connected": False, "items_seen": 0,
               "fresh": 0, "new": 0, "request_attempts": 0,
               "transient_retry_count": 0, "recovered_after_retry": False}
        previous_health = old_source_health.get(name, {})
        active_cooldown = cooldown_until(previous_health, now)
        if active_cooldown is not None:
            row.update(skipped_upstream_rate_limit=True,
                       rate_limit_cooldown_until_utc=active_cooldown.isoformat(),
                       error="Publisher HTTP 429 cooldown; no request attempted")
            results.append(row)
            continue
        # Keep every ordinary retry on the configured primary; only the final
        # attempt for a persistently transient failure may request the validated
        # alternate from that SAME official publisher. Never evade a 429.
        attempt_urls = [url] * max_feed_attempts(name)
        if name in SOURCE_FALLBACKS:
            attempt_urls.append(SOURCE_FALLBACKS[name])
        for attempt, attempt_url in enumerate(attempt_urls, start=1):
            row["request_attempts"] = attempt
            try:
                raw, status = fetcher(attempt_url)
                if not isinstance(status, int) or not 200 <= status < 300:
                    raise FeedHTTPStatusError(status)
                date_precision = "day" if name in DAY_PRECISION_SOURCES else "timestamp"
                items, rejected, seen = parse_feed(raw, name, now, hours, date_precision=date_precision)
                newest_stamp = feed_newest_published(raw)
                # Only record a connected source after the entire response is
                # parsed. Previous articles remain intact across retry attempts.
                row.update({
                    "connected": True,
                    "http_status": status,
                    "actual_feed_url": attempt_url,
                    "fallback_used": attempt_url != url,
                    "primary_error_before_fallback": (row.get("error") if attempt_url != url else None),
                    "items_seen": seen,
                    "fresh": sum(x["published_precision"] == "timestamp" for x in items),
                    "date_only": sum(x["published_precision"] == "day" for x in items),
                    "relevant": sum(x["editorial_candidate"] for x in items),
                    "official_data_product_notifications": sum(
                        x.get("source_role") == "official_data_product_notification"
                        for x in items),
                    "rejected": rejected,
                    "newest_feed_published_utc": newest_stamp,
                    "recovered_after_retry": attempt > 1,
                })
                for item in items:
                    prior_id = seen_urls.get(item["url"])
                    if prior_id is not None:
                        observed_article_ids.add(prior_id)
                        prior = articles[prior_id]
                        if name != prior.get("source"):
                            prior.setdefault("also_seen_in", [])
                            if name not in prior["also_seen_in"]:
                                prior["also_seen_in"].append(name)
                        # RSS pubDate is sometimes changed on edits. Re-observing
                        # the same URL MUST NOT promote an old article as new.
                        # Keep the earliest publisher-supplied date known and
                        # explicitly flag later timestamp revisions for review.
                        try:
                            prior_date = datetime.fromisoformat(
                                str(prior["published_utc"]).replace("Z", "+00:00"))
                            new_date = datetime.fromisoformat(item["published_utc"])
                            if prior_date.tzinfo is None:
                                raise ValueError("Earlier publisher timestamp lacks timezone")
                            # Do not compare a government date-only
                            # filing against a timestamped publisher report.
                            # Midnight is only a date placeholder, never
                            # evidence that an intraday story is older.
                            if (prior.get("published_precision", "timestamp")
                                    == item["published_precision"]):
                                if new_date != prior_date:
                                    publisher_timestamp_conflicts += 1
                                    prior["publisher_timestamp_revision_observed"] = True
                                if new_date < prior_date:
                                    prior["published_utc"] = new_date.isoformat()
                            else:
                                prior["publisher_date_precision_conflict"] = True
                        except (KeyError, TypeError, ValueError):
                            # Malformed legacy records must not become fresh
                            # simply because a feed re-published the same URL.
                            prior["publisher_timestamp_revision_observed"] = True
                        if item["title"] != prior.get("title"):
                            prior["publisher_title_revision_observed"] = True
                        continue
                    if item["id"] not in articles:
                        new_count += 1
                        row["new"] += 1
                        new_article_ids.add(item["id"])
                    articles[item["id"]] = item
                    observed_article_ids.add(item["id"])
                    seen_urls[item["url"]] = item["id"]
                break
            except Exception as exc:
                row["error"] = f"{type(exc).__name__}: {str(exc)[:220]}"
                if isinstance(exc, (FeedHTTPStatusError, HTTPError)):
                    row["last_http_status"] = (exc.status if isinstance(
                        exc, FeedHTTPStatusError) else exc.code)
                    if row["last_http_status"] == 429:
                        row["retry_after_seconds"] = (
                            backoff_seconds(
                                max(0, int(old_source_health.get(name, {}).get(
                                    "rate_limit_streak", 0))) + 1,
                                getattr(exc, "headers", None), now)
                        )
                if attempt == len(attempt_urls) or not retryable_feed_error(exc):
                    break
                row["transient_retry_count"] += 1
                # Don't delay deterministic offline tests with an injected fetcher.
                if fetcher is fetch_feed:
                    time.sleep(min(2 ** (attempt - 1), 3))
        if row["connected"]:
            row.pop("error", None)  # a recovered transient error is NOT an outage
        results.append(row)
    source_health = {}
    for row in results:
        name = row["source"]
        prior = old_source_health.get(name, {})
        prior = prior if isinstance(prior, dict) else {}
        success = bool(row["connected"])
        skipped = bool(row.get("skipped_upstream_rate_limit"))
        hit_limit = row.get("last_http_status") == 429
        streak = (int(prior.get("rate_limit_streak", 0)) if skipped else
                  max(0, int(prior.get("rate_limit_streak", 0))) + 1
                  if hit_limit else 0)
        pause_until = (prior.get("rate_limit_cooldown_until_utc") if skipped
                       else (now + timedelta(seconds=row["retry_after_seconds"])).isoformat()
                       if hit_limit else None)
        source_health[name] = {
            "last_attempt_utc": prior.get("last_attempt_utc") if skipped else now.isoformat(),
            "rate_limit_streak": streak,
            "rate_limit_cooldown_until_utc": pause_until,
            "last_http_status": prior.get("last_http_status") if skipped else row.get("last_http_status", 200 if success else None),
            "skipped_upstream_rate_limit": skipped,
            "last_success_utc": now.isoformat() if success else prior.get("last_success_utc"),
            "last_failure_utc": prior.get("last_failure_utc") if success or skipped else now.isoformat(),
            "consecutive_failures": 0 if success else max(0, int(prior.get("consecutive_failures", 0))) + (0 if skipped else 1),
            "consecutive_successes": max(0, int(prior.get("consecutive_successes", 0))) + 1 if success else int(prior.get("consecutive_successes", 0)) if skipped else 0,
            "last_items_seen": row.get("items_seen") if success else prior.get("last_items_seen"),
            "newest_feed_published_utc": row.get("newest_feed_published_utc") if success else prior.get("newest_feed_published_utc"),
            "last_error_type": None if success else prior.get("last_error_type") if skipped else row.get("error", "").split(":", 1)[0][:80],
            "last_request_attempts": row["request_attempts"],
            "last_fallback_used": bool(row.get("fallback_used")),
            "last_actual_feed_url": row.get("actual_feed_url", url) if success else None,
            "total_fallback_recoveries": int(prior.get("total_fallback_recoveries",0)) + int(bool(row.get("fallback_used"))),
            "last_transient_retry_count": row["transient_retry_count"],
            "last_recovered_after_retry": bool(row["recovered_after_retry"]),
            "total_recoveries": int(prior.get("total_recoveries", 0)) + int(row["recovered_after_retry"]),
        }
    cutoff = now - timedelta(days=7)
    retained = []
    for v in articles.values():
        try:
            dt = datetime.fromisoformat(v["published_utc"].replace("Z", "+00:00"))
            if dt.tzinfo and cutoff <= dt.astimezone(timezone.utc) <= now + timedelta(minutes=10):
                retained.append(v)
        except (KeyError, ValueError, TypeError):
            continue
    retained.sort(key=lambda x: x["published_utc"], reverse=True)
    unique_titles = {normalized_event_title(x["title"]) for x in retained}
    connected_count = sum(bool(x["connected"]) for x in results)
    connection_ratio = connected_count / len(results) if results else 0
    scan_state = ("healthy" if results and connected_count == len(results)
                  else "degraded" if connected_count and connection_ratio >= MIN_HEALTHY_FEED_RATIO
                  else "critical")
    # Polling starts before the HTTP requests. Only the completed timestamp
    # proves the whole RSS snapshot existed by the editorial cutoff.
    completed_utc = (completion_clock() if completion_clock else
                     now if injected_clock else datetime.now(timezone.utc))
    if completed_utc.tzinfo is None or completed_utc.utcoffset() is None:
        raise ValueError("Publisher collection completion clock must have timezone")
    completed_utc = completed_utc.astimezone(timezone.utc)
    run = {"run_utc": now.isoformat(), "completed_utc": completed_utc.isoformat(),
           "publisher_timestamp_conflicts": publisher_timestamp_conflicts,
           "feeds_network_attempted": sum(x["request_attempts"] > 0 for x in results),
           "feeds_skipped_upstream_rate_limit": sum(bool(x.get("skipped_upstream_rate_limit")) for x in results),
           "scan_state": scan_state,
           "connection_ratio": round(connection_ratio, 3),
           "feeds_failed": len(results) - connected_count,
           "feeds_recovered_after_retry": sum(x["recovered_after_retry"] for x in results),
           "transient_retries": sum(x["transient_retry_count"] for x in results),
           "feeds_connected": connected_count,
           "feeds_checked": len(results), "fresh_entries": sum(x["fresh"] for x in results),
           "new_article_links": new_count,
           "official_data_product_notifications": sum(
               x.get("official_data_product_notifications", 0) for x in results),
           "relevant_fresh_entries": sum(x.get("relevant", 0) for x in results),
           "distinct_article_links_7d": len(retained),
           "approx_distinct_titles_7d": len(unique_titles),
           "date_only_entries": sum(x.get("date_only",0) for x in results),
           "editorial_candidate_links_7d": sum(x.get("editorial_candidate",False) for x in retained),
           "editorial_candidates_24h": sum(x.get("editorial_candidate",False) and datetime.fromisoformat(x["published_utc"]) >= now - timedelta(hours=24) for x in retained),
           "regulatory_watch_links_7d": sum(x.get("published_precision")=="day" and x.get("relevance_score",0)>=22 for x in retained),
           "sources": results, "source_health": source_health}
    # Only truly new links receive a first-collected time; the full scan had
    # to finish before its records became available for morning review.
    # retained contains the same record dictionaries as articles.
    for article_id in new_article_ids:
        if article_id in articles:
            articles[article_id]["first_collected_utc"] = completed_utc.isoformat()
    # Do not pretend all previously saved links were observed in this scan:
    # only URLs actually parsed today gain the local availability timestamp.
    for article_id in observed_article_ids:
        if article_id in articles:
            articles[article_id].setdefault("first_collector_observed_utc",
                                            completed_utc.isoformat())
    run_retention_cutoff = now - timedelta(days=8)  # retain audit window boundary
    runs = []
    for x in previous["runs"]:
        if not isinstance(x, dict):
            continue
        try:
            stamp = datetime.fromisoformat(str(x["run_utc"]).replace("Z", "+00:00"))
            if stamp.tzinfo and run_retention_cutoff <= stamp.astimezone(timezone.utc) <= now + timedelta(minutes=10):
                runs.append(x)
        except (KeyError, ValueError, TypeError):
            continue
    runs.append({k: run[k] for k in ("run_utc", "completed_utc", "feeds_connected", "feeds_checked", "feeds_failed", "scan_state", "fresh_entries", "new_article_links", "transient_retries", "feeds_recovered_after_retry")})
    outdir.mkdir(parents=True, exist_ok=True)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    temp = state_path.with_suffix(".tmp")
    temp.write_text(json.dumps({"articles": retained, "runs": runs, "source_health": source_health}, indent=2) + "\n", encoding="utf-8")
    temp.replace(state_path)
    (outdir / "latest.json").write_text(json.dumps(run, indent=2) + "\n", encoding="utf-8")
    (outdir / "articles.json").write_text(json.dumps(retained, indent=2) + "\n", encoding="utf-8")
    candidates = sorted((x for x in retained if x.get("editorial_candidate")), key=lambda x:(x.get("relevance_score",0), x["published_utc"]), reverse=True)
    # Per-publication-date volumes are independent of collection-date activity.
    by_day = Counter(x["published_utc"][:10] for x in retained if x.get("published_precision", "timestamp") == "timestamp")
    candidates_by_day = Counter(x["published_utc"][:10] for x in candidates)
    date_only_by_day = Counter(x["published_utc"][:10] for x in retained if x.get("published_precision") == "day")
    days = sorted(set(by_day) | set(candidates_by_day) | set(date_only_by_day))
    volumes = [{"publication_date_utc":d,"source_links":by_day[d],"editorial_candidates":candidates_by_day[d],"regulatory_date_only_leads":date_only_by_day[d]} for d in days]
    (outdir / "volume_7d.json").write_text(json.dumps({"run_utc":now.isoformat(), "days":volumes, "definitions":"Publisher-date link counts, not unique independently verified events or collection-day counts."},indent=2) + "\n", encoding="utf-8")
    (outdir / "editorial_candidates.json").write_text(json.dumps(candidates, indent=2) + "\n", encoding="utf-8")
    candidates24 = [x for x in candidates if datetime.fromisoformat(x["published_utc"]) >= now - timedelta(hours=24)]
    (outdir / "editorial_candidates_24h.json").write_text(json.dumps(candidates24,indent=2) + "\n",encoding="utf-8")
    regulatory_watch = sorted((x for x in retained
        if x.get("published_precision") == "day" and x.get("relevance_score",0) >= 22),
        key=lambda x:(x.get("relevance_score",0),x["published_utc"]),reverse=True)
    (outdir / "regulatory_watch.json").write_text(json.dumps(regulatory_watch,indent=2) + "\n",encoding="utf-8")
    lines = ["# EnergyBrew — live RSS collection", "",
             f"Run: {run['run_utc']}", f"Successfully parsed feeds: **{run['feeds_connected']}/{run['feeds_checked']}**",
             f"Source connectivity: **{run['scan_state']}** ({run['feeds_failed']} feeds unavailable)",
             f"Upstream rate-limit cooldowns: **{run['feeds_skipped_upstream_rate_limit']}** skipped without network requests.",
             f"Observed publisher timestamp revisions for existing URLs: **{run['publisher_timestamp_conflicts']}** (earliest known publication time preserved).",
             f"Transient retry attempts: **{run['transient_retries']}**; sources recovered: **{run['feeds_recovered_after_retry']}**",
             f"Fresh timestamped entries: **{run['fresh_entries']}**", f"Official statistical-product alerts (not market-news headlines): **{run['official_data_product_notifications']}**", f"Editorial candidates (in collection window): **{run['relevant_fresh_entries']}**", f"Editorial candidates (last 24h): **{run['editorial_candidates_24h']}**", f"Regulatory date-only feed entries: **{run['date_only_entries']}**", f"Regulatory watchlist links (7 days): **{run['regulatory_watch_links_7d']}**", f"New unique links (all precision levels): **{new_count}**",
             f"Distinct article links in 7-day state: **{len(retained)}**", "",
             "| Source | Connected | Timestamped | Date-only | Candidates | New | Error |", "|---|---|---:|---:|---:|---:|---|"]
    for r in results:
        err = r.get("error", "").replace("|", "/")
        lines.append(f"| {r['source']} | {r['connected']} | {r['fresh']} | {r.get('date_only',0)} | {r.get('relevant', 0)} | {r['new']} | {err} |")
    lines += ["", "Source-linked metadata only (no publisher article text). Dates come from publishers' publication fields, not HTTP crawl times.", "No newsletter publication or subscriber email occurs."]
    (outdir / "latest.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return run

def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", default="state/articles.json")
    parser.add_argument("--output", default="output/collector")
    parser.add_argument("--hours", type=int, default=48)
    args = parser.parse_args(argv)
    if not 1 <= args.hours <= 168:
        parser.error("--hours must be 1..168")
    # All public publisher requests begin in bounded parallel batches,
    # rather than serially waiting on each slow or failing source.
    from rss_fetch_pool import concurrent_first_fetches
    scan_time = datetime.now(timezone.utc)
    pool, fetcher = concurrent_first_fetches(
        sources=SOURCES, fetcher=fetch_feed,
        on_demand_urls=tuple(SOURCE_FALLBACKS.values()),
        skip_urls=skipped_feed_urls(SOURCES, Path(args.state), scan_time))
    try:
        result = collect(Path(args.state), Path(args.output),
                         hours=args.hours, now=scan_time, fetcher=fetcher)
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    print(json.dumps({k: v for k, v in result.items() if k != "sources"}, indent=2))
    return 2 if result["scan_state"] == "critical" else 0

if __name__ == "__main__":
    sys.exit(main())
