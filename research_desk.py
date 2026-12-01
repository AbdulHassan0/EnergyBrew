"""Consolidate EnergyBrew's independent research lanes into one auditable desk.

The desk ranks links for an editor. It NEVER promotes discovery timestamps or
company-release feed timestamps to verified publisher publication dates.
No article body scraping, newsletter approval, distribution, or automated fact-checking.
"""
from __future__ import annotations

import argparse
import json
import re
import unicodedata
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from collector import clean_url
from editorial import evaluate, non_article_reason
from event_dedup import attach_related, same_event
from news_quality import curate_focus
from market_intelligence import headline_intelligence
from source_catalog import REFERENCE_SOURCES, PARKED_SOURCES

LIMIT_PER_DOMAIN = 4
TOP_PER_CATEGORY = 8
MAX_COMPANY_RELEASES = 2
# Not newsletter leads, even in a research preview. Keep metadata in a
# separate explicitly labeled review/watch lane instead of padding the feed.
HELD_FROM_MAIN_STORYLIST = frozenset({
    "reference_source_no_daily_news",
    "scheduled_statistical_product_notification_not_news",
    "promotional_or_generic_marketing",
    "low_commercial_impact",
    "translation_and_source_review",
    "speculative_geopolitical_headline",
    "energy_market_exposure_inferred",
})
ORIGIN_RANK_BOOST = {"official_rss": 75, "regulatory_notice": 40,
                     "global_discovery": 12, "company_announcement": 0}
CATEGORY_ORDER = ("Natural Gas", "LNG", "Power & Electricity",
                  "Oil & Energy", "Infrastructure & Investment", "Geopolitics")
ORIGIN_PRIORITY = {"official_rss": 4, "regulatory_notice": 3,
                   "company_announcement": 2, "global_discovery": 1}

def as_time(value):
    if not isinstance(value, str):
        return None
    try:
        obj = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return obj.astimezone(timezone.utc) if obj.tzinfo else None

def load(path, key):
    if not path or not Path(path).exists():
        return []
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        records = data.get(key, []) if isinstance(data, dict) else data
        return records if isinstance(records, list) else []
    except (OSError, ValueError) as exc:
        raise ValueError(f"Unreadable research state is not a clean empty feed: {path}") from exc

def is_english_script(title):
    letters=[c for c in (title or "") if c.isalpha()]
    return bool(letters) and sum("LATIN" in unicodedata.name(c,"") for c in letters)/len(letters)>=.9

def likely_non_english_latin_title(title):
    """Flag for translation review, never infer exact source language.

    Latin script is shared by English, Polish, Spanish and other languages.
    This conservative heuristic avoids treating a couple of words such as
    LNG or USA as proof an entire headline is English.
    """
    words = re.findall(r"[a-zà-ÿąćęłńóśźż]+", (title or "").lower())
    if len(words) < 5:
        return False
    non_ascii_letters = sum(c.isalpha() and not c.isascii() for c in title)
    if non_ascii_letters >= 2:
        return True
    spanish_connectors = {"en","tras","los","las","del","una","para",
                          "con","que","por","al","un","se","de","es"}
    return sum(w in spanish_connectors for w in words) >= 3 and (
        sum(w in spanish_connectors for w in words) / len(words) >= .2
    )


def marketing_signal(title):
    s = (title or "").lower()
    if any(x in s for x in (
        "seo services", "search engine optimization", "ai search visibility",
        "marketing agency", "social media marketing", "press release distribution",
        "launches new website", "sector analysis examining",
    )):
        return True
    return bool(re.search(
        r"\b(?:to showcase|will showcase|showcasing)\b.{0,85}"
        r"\b(?:at|during)\b.{0,35}\b(?:forum|forums|conference|expo|summit)\b",
        s,
    ))

def low_market_impact_signal(title):
    s = (title or "").lower()
    return any(re.search(pat, s) for pat in (
        r"students?.*(?:conserve|learn|saving).*(?:electricity|energy)",
        r"(?:school|students?).*(?:energy|electricity) awareness",
        r"how to save (?:electricity|energy) at home",
        r"energy-saving tips",
        r"^(?:rupee|indian rupee|currenc(?:y|ies)).*(?:crude|oil|brent)",
        r"^(?:stocks?|shares?|equities).*(?:rall(?:y|ies)|drop|fall|gain).*(?:crude|oil)",
        r"\bmessage boards?\b",
        # A routine roadside incident near an LNG facility is not evidence
        # of a terminal outage, supply disruption, or market-moving safety event.
        # Do not suppress actual explosions, fires, spills, outages, or shutdowns.
        r"\b(?:person|pedestrian|driver|motorist)\b.{0,85}\b(?:hit by (?:a )?vehicle|vehicle crash|car accident)\b",
        r"\brare second chance to get in\b",
        r"\b(?:best|top) (?:energy|oil|gas) stocks? to buy\b",
        # Brokerage tips and commodity chart recaps are not physical news.
        r"\b(?:buy|sell|hold)\b.{0,100}\b(?:stocks?|shares?)\b",
        r"\b(?:stocks?|shares?)\b.{0,100}\b(?:buy|sell|hold|analyst rating)\b",
        r"\b(?:analisi tecnica|technical analysis|chart analysis)\b.{0,100}\b(?:oil|crude|brent|wti|gas|lng)\b",
    ))

from sector_taxonomy import secondary_themes


def coverage_themes(title, primary):
    return secondary_themes(title, primary)


def entry(record, kind, now):
    if not isinstance(record, dict):
        return None
    title = " ".join(str(record.get("title") or "").split())[:300]
    url = clean_url(str(record.get("url") or ""))
    if not title or not url or non_article_reason(title, url):
        return None
    if kind == "official_rss":
        if record.get("published_precision", "timestamp") != "timestamp":
            return None
        stamp = as_time(record.get("published_utc"))
        is_specialist = record.get("source_class") == "specialist_publisher"
        time_basis = ("specialist_publisher_rss_timestamp" if is_specialist
                      else "system_operator_rss_timestamp" if record.get("source_class") == "system_operator_primary"
                      else "publisher_feed_publication_time")
        date_verification = "publisher_rss_timestamp"
        has_publisher_date = True
    elif kind == "regulatory_notice":
        if record.get("published_precision") != "day":
            return None
        stamp = as_time(record.get("published_utc"))
        time_basis = "official_publication_date_only"
        date_verification = "date_only"
        has_publisher_date = False
    elif kind == "company_announcement":
        stamp = as_time(record.get("feed_published_utc"))
        time_basis = "third_party_release_feed_date_unverified"
        date_verification = "feed_only"
        has_publisher_date = False
    else:
        is_google = record.get("discovery_provider") == "Google News RSS Search"
        stamp = as_time(
            record.get("google_news_feed_utc") if is_google else
            record.get("gdelt_first_seen_utc")
        )
        providers = record.get("discovery_providers") or []
        time_basis = ("google_news_search_feed_time_not_original_publication"
                      if is_google else
                      "gdelt_gal_rss_provider_time_unverified"
                      if record.get("discovery_provider")=="GDELT GAL RSS" or "GDELT GAL RSS" in providers
                      else "discovery_index_first_seen_only")
        date_verification = "not_verified"
        has_publisher_date = False
    # Normal research keeps post-cutoff arrivals so downstream monitoring can
    # explicitly audit what arrived late. The saved-state retrospective rebuild
    # applies a stricter exclusion before calling this function.
    first_seen = as_time(record.get("first_collector_observed_utc")
                         or record.get("first_collected_utc"))
    if stamp is None or stamp > now + timedelta(hours=1) or stamp < now - timedelta(days=7):
        return None
    quality = evaluate(title, record.get("summary_excerpt", "") if kind == "official_rss" else "",
                       source=record.get("source","") if kind == "official_rss" else "")
    if quality["relevance_score"] < 22:
        return None
    flagged = []
    if kind != "regulatory_notice" and (
            record.get("source_role") == "reference_only_not_daily"
            or record.get("source") in dict(REFERENCE_SOURCES)
            or record.get("source") in PARKED_SOURCES):
        flagged.append("reference_source_no_daily_news")
    # Genuine Federal Register date-only actions can be material, but they
    # remain clearly DATE-ONLY research and never become timestamped journalism.
    # Materiality is evaluated by the normal legal/market relevance rules.
    if record.get("source") == "EIA What's New" or record.get("source_role") == "official_data_product_notification":
        # Public EIA statistical-product alerts are useful research inputs,
        # but routine release titles are NOT new market developments.
        flagged.append("scheduled_statistical_product_notification_not_news")
    if marketing_signal(title):
        flagged.append("promotional_or_generic_marketing")
    if low_market_impact_signal(title):
        flagged.append("low_commercial_impact")
    if not is_english_script(title) or likely_non_english_latin_title(title):
        flagged.append("translation_and_source_review")
    if quality["category"] == "Geopolitics":
        if any(s.startswith("energy_market_exposure:inferred_") for s in quality["evidence"]):
            flagged.append("energy_market_exposure_inferred")
        if title.endswith("?") or re.search(r"\b(?:looming|speculates|might|may|could)\b", title, re.I):
            flagged.append("speculative_geopolitical_headline")
    # Index first-seen cannot stand in for original publication freshness.
    recent = stamp >= now - timedelta(hours=24)
    source = (record.get("source") if kind in ("official_rss", "regulatory_notice")
              else record.get("provider") or record.get("discovery_provider") or "Research provider")
    from urllib.parse import urlsplit
    domain = urlsplit(url).hostname or ""
    local_first_observed=first_seen
    return {
        "title": title, "url": url, "domain": domain.lower(),
        "first_collector_observed_utc": (
            local_first_observed.isoformat() if local_first_observed else None),
        "local_collection_time_known": local_first_observed is not None,
        "source": str(source), "source_class": record.get("source_class") or "unclassified",
        "aggregator_publisher_hint_unverified": (
            record.get("publisher_hint") if record.get("discovery_provider")=="Google News RSS Search"
            else None),
        "source_role": (
            "official_data_product_notification"
            if "scheduled_statistical_product_notification_not_news" in flagged
            else record.get("source_role") or "publisher_or_research_news_link"
        ),
        "category": quality["category"],
        "coverage_themes": coverage_themes(title, quality["category"]),
        "relevance_score": quality["relevance_score"],
        "relevance_evidence": quality["evidence"],
        "market_intelligence": headline_intelligence(title, quality["category"]),
        "origin": kind, "time_basis": time_basis,
        "observed_time_utc": stamp.isoformat(),
        "publisher_time_verified": has_publisher_date,
        "date_confidence": date_verification,
        "within_24h_on_own_time_basis": recent,
        "needs_editor_review": flagged,
        "editorial_status": "research_only_not_approved",
        "other_origins": [],
        "independent_corroboration_verified": False,
    }

def assemble(rss, discovered, releases, now=None, max_stories=32, strict_cutoff=False):
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("now must have timezone")
    rows = []
    # Historical rebuilds never back-date a source seen after the cutoff.
    # Ordinary live research retains those records for the audit trail instead
    # of silently erasing evidence of a late collector arrival.
    def within_cutoff(record, kind):
        if not strict_cutoff:
            return True
        if not isinstance(record,dict):
            return False
        first=as_time(record.get("first_collector_observed_utc")
                      or record.get("first_collected_utc"))
        if first is not None and first>now:
            return False
        if kind=="rss":
            publication=as_time(record.get("published_utc"))
        elif kind=="discovery":
            publication=as_time(record.get("google_news_feed_utc")
                                if record.get("discovery_provider")=="Google News RSS Search"
                                else record.get("gdelt_first_seen_utc"))
        else:
            publication=as_time(record.get("feed_published_utc"))
        return publication is not None and publication<=now
    rss = rss or []
    for a in rss:
        if not isinstance(a, dict):
            continue
        if not within_cutoff(a,"rss"):
            continue
        kind = "regulatory_notice" if a.get("published_precision") == "day" else "official_rss"
        x = entry(a, kind, now)
        if x:
            rows.append(x)
    for a in discovered or []:
        if not within_cutoff(a,"discovery"):
            continue
        x = entry(a, "global_discovery", now)
        if x:
            rows.append(x)
    for a in releases or []:
        if not within_cutoff(a,"release"):
            continue
        x = entry(a, "company_announcement", now)
        if x:
            rows.append(x)
    # One URL = one editorial research item even when multiple data paths see it.
    index = {}
    for x in rows:
        old = index.get(x["url"])
        if old is None:
            index[x["url"]] = x
        elif ORIGIN_PRIORITY[x["origin"]] > ORIGIN_PRIORITY[old["origin"]]:
            x["other_origins"] = sorted(set(old["other_origins"] + [old["origin"]]))
            index[x["url"]] = x
        elif x["origin"] != old["origin"]:
            old["other_origins"] = sorted(set(old["other_origins"] + [x["origin"]]))
    all_rows = list(index.values())
    for x in all_rows:
        x["queue"] = (
            "official_data_product_notification" if x.get("source_role") == "official_data_product_notification"
            else "system_operator_primary_24h" if x["origin"] == "official_rss" and x.get("source_class") == "system_operator_primary" and x["within_24h_on_own_time_basis"]
            else "specialist_publisher_24h" if x["origin"] == "official_rss" and x.get("source_class") == "specialist_publisher" and x["within_24h_on_own_time_basis"]
            else "timestamped_official" if x["origin"] == "official_rss" and x["within_24h_on_own_time_basis"]
            else "regulatory_date_only" if x["origin"] == "regulatory_notice"
            else "company_release_unverified" if x["origin"] == "company_announcement"
            else "discovery_unverified" if x["origin"] == "global_discovery"
            else "older_official_context"
        )
        x["rank"] = x["relevance_score"] + ORIGIN_RANK_BOOST[x["origin"]]
        if x.get("source_class") == "specialist_publisher":
            x["rank"] -= 20  # distinguish publisher journalism from agency primary-source records
        if x["queue"] == "older_official_context":
            x["rank"] -= 25
        if "translation_and_source_review" in x["needs_editor_review"]:
            x["rank"] -= 25
        if "promotional_or_generic_marketing" in x["needs_editor_review"]:
            x["rank"] -= 45
        if "low_commercial_impact" in x["needs_editor_review"]:
            x["rank"] -= 40
        if "scheduled_statistical_product_notification_not_news" in x["needs_editor_review"]:
            x["rank"] -= 65
        if "energy_market_exposure_inferred" in x["needs_editor_review"]:
            x["rank"] -= 18
        if "speculative_geopolitical_headline" in x["needs_editor_review"]:
            x["rank"] -= 15
    all_rows.sort(key=lambda x: (x["rank"], x["observed_time_utc"]), reverse=True)
    # Give each observed beat one opportunity before rank-filling the desk:
    # high-volume LNG/power/geopolitics cannot eliminate all oil/infra coverage.
    # This is editorial research diversity, NOT guaranteed event completeness.
    counts = Counter()
    domains = Counter()
    selected = []
    processed_urls = set()
    release_selected = 0
    duplicate_links_suppressed = 0
    held_from_main = Counter()

    def consider(x):
        nonlocal release_selected, duplicate_links_suppressed
        if x["url"] in processed_urls:
            return False
        # This is intentionally before any selection or domain cap. A
        # reference/data-product notification does not become a news article
        # just because it ranks highly or a sector has thin coverage.
        if set(x.get("needs_editor_review") or ()) & HELD_FROM_MAIN_STORYLIST:
            return False
        existing = next((story for story in selected if same_event(story, x)), None)
        if existing is not None:
            attach_related(existing, x)
            duplicate_links_suppressed += 1
            processed_urls.add(x["url"])
            return False
        if counts[x["category"]] >= TOP_PER_CATEGORY or domains[x["domain"]] >= LIMIT_PER_DOMAIN:
            return False
        if x["origin"] == "company_announcement" and release_selected >= MAX_COMPANY_RELEASES:
            return False
        if "promotional_or_generic_marketing" in x["needs_editor_review"]:
            return False
        if "scheduled_statistical_product_notification_not_news" in x["needs_editor_review"]:
            return False
        selected.append(x)
        processed_urls.add(x["url"])
        if x["origin"] == "company_announcement":
            release_selected += 1
        counts[x["category"]] += 1
        domains[x["domain"]] += 1
        return True

    if max_stories > 0:
        for category in CATEGORY_ORDER:
            if len(selected) >= max_stories:
                break
            for row in all_rows:
                if row["category"] == category and consider(row):
                    break
        for row in all_rows:
            if len(selected) >= max_stories:
                break
            consider(row)
    selected.sort(key=lambda x: (x["rank"], x["observed_time_utc"]), reverse=True)
    # Audit all hidden research metadata, not repeated selection attempts.
    held_rows = [x for x in all_rows if set(x.get("needs_editor_review") or ())
                 & HELD_FROM_MAIN_STORYLIST]
    for row in held_rows:
        held_from_main.update(set(row.get("needs_editor_review") or ())
                              & HELD_FROM_MAIN_STORYLIST)
    held_review_links = [
        {
            "title": row["title"], "url": row["url"],
            "source": row["source"], "category": row["category"],
            "origin": row["origin"], "observed_time_utc": row["observed_time_utc"],
            "hold_reasons": sorted(set(row.get("needs_editor_review") or ())
                                   & HELD_FROM_MAIN_STORYLIST),
            "editorial_status": "held_out_of_main_research_shortlist",
        }
        for row in held_rows[:24]
    ]
    focus = curate_focus(all_rows, now=now)
    statistical_notifications = [
        x for x in all_rows
        if x.get("source_role") == "official_data_product_notification"
    ]
    statistical_notifications.sort(key=lambda x: x["observed_time_utc"], reverse=True)
    queue_count = Counter(x["queue"] for x in all_rows)
    beats = Counter(x["category"] for x in selected)
    themes = Counter(t for x in selected for t in x["coverage_themes"])
    return {
        "generated_utc": now.isoformat(),
        "status": "research_only_not_approved",
        "unique_relevant_urls_7d": len(all_rows),
        "selected_research_links": len(selected),
        "unique_domains_in_selection": len({x["domain"] for x in selected}),
        "queue_counts": dict(queue_count),
        "selected_category_counts": {name: beats[name] for name in CATEGORY_ORDER},
        "selected_topic_coverage_counts": {name: themes[name] for name in CATEGORY_ORDER},
        "missing_categories": [name for name in CATEGORY_ORDER if not themes[name]],
        "intelligence_review_queue": [
            {
                "title": x["title"], "url": x["url"],
                "category": x["category"],
                "source_time_basis": x["time_basis"],
                "market_intelligence": x["market_intelligence"],
            }
            for x in sorted(selected, key=lambda row: (
                row["market_intelligence"]["editorial_triage"] ==
                    "priority_source_verification",
                row["rank"]), reverse=True)[:18]
            if x["market_intelligence"]["event_stage"] != "not_classified"
        ],
        "publisher_timestamped_official_24h": queue_count["timestamped_official"],
        "publisher_timestamped_specialist_24h": queue_count["specialist_publisher_24h"],
        "system_operator_primary_24h": queue_count["system_operator_primary_24h"],
        "likely_same_event_links_suppressed":duplicate_links_suppressed,
        "discovery_publisher_dates_verified": 0,
        "promotional_or_language_review_count": sum(bool(x["needs_editor_review"]) for x in selected),
        "held_from_main_storylist_count": len(held_rows),
        "held_from_main_reason_counts": dict(held_from_main),
        "held_research_review_links": held_review_links,
        "editorial_focus": focus,
        "data_product_watch": [
            {"title": x["title"], "url": x["url"],
             "source": x["source"], "published_utc": x["observed_time_utc"],
             "editorial_status": "official_data_product_not_a_news_headline"}
            for x in statistical_notifications[:12]
        ],
        "stories": selected,
        "definitions": {
            "timestamped_official": "Publisher-supplied publication datetime on original feeds (official agencies and specialist publishers); content not independently fact-checked",
            "specialist_publisher_24h": "Specialist publisher RSS timestamp, NOT official government news or independently verified content",
            "system_operator_primary_24h": "Original electric-grid system operator RSS timestamp, not a government agency or independent editorial fact check",
            "regulatory_date_only": "Government record with publication DATE, no reliable intraday release timestamp",
            "discovery_unverified": "GDELT index observed a linked article; neither publisher publication date nor facts verified",
            "company_release_unverified": "Third-party press-release aggregator feed date and issuer claims, not independent reporting",
        },
        "disclaimer": "This is a research desk, not a publishable newsletter. Source permissions and facts require editorial review."
    }

def generate(rss_file, discovered_file, release_file, output_dir, now=None, strict_cutoff=False):
    result = assemble(load(rss_file, "articles"), load(discovered_file, "leads"),
                      load(release_file, "leads"), now=now, strict_cutoff=strict_cutoff)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "desk.json").write_text(json.dumps(result, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    rows = ["# EnergyBrew — private research desk", "",
            "**Research links only. Not fact-checked, approved, or ready for publication.**", "",
            f"Generated (UTC): {result['generated_utc']}",
            f"Distinct relevant URLs in retained data: **{result['unique_relevant_urls_7d']}**",
            f"Selected diverse research leads: **{result['selected_research_links']}**",
            f"Publisher-timestamped official leads within 24h: **{result['publisher_timestamped_official_24h']}**",
            f"Specialist-publisher timestamped links within 24h: **{result['publisher_timestamped_specialist_24h']}**",
            f"Grid-operator original timestamped links within 24h: **{result['system_operator_primary_24h']}**",
            f"Likely duplicate links suppressed in the selection: **{result['likely_same_event_links_suppressed']}**",
            f"Discovery publisher dates verified: **0**", "",
            "## Compact editorial focus (source triage only)", "",
            "Publisher-dated priority leads: **" + str(result["editorial_focus"]["primary_count"]) + "** / " + str(result["editorial_focus"]["max_primary_stories"]) + " maximum.",
            "Discovery-only links needing original publisher checks: **" + str(len(result["editorial_focus"]["discovery_index_only_review"])) + "**.",
            "Company-claim leads kept separate: **" + str(len(result["editorial_focus"]["issuer_claims_review"])) + "**.",
            "No source text is available here to write evidence-backed summaries; none is auto-generated.",
            "",
            "## Publisher-dated priority leads", ""]
    focus = result["editorial_focus"]
    if not focus["primary_publisher_dated"]:
        rows.append("No primary publisher-dated focus leads qualified; do not fill with stale or unverified headlines.")
    for i, item in enumerate(focus["primary_publisher_dated"], 1):
        title = item["title"].replace("[", "\\[").replace("]", "\\]").replace("|", "/")
        url = item["url"].replace(")", "%29")
        rows.append(
            f"{i}. **[{title}]({url})** — {item['category']} | "
            f"{item['source']} | {item['timestamp_basis']}"
        )
        rows.append("   - Research lead only; original facts and two-sentence summary still require review.")
        if item["headline_needs_condensing"]:
            rows.append("   - Original headline needs concision editing; no rewritten facts invented.")
    rows.extend(["", "## Market-intelligence screening (headline-only)", "",
                 "Heuristic labels and literal title figures are NOT verified events, market outcomes or publishable summaries.",
                 "The research questions identify facts to check in the original source.", ""])
    for item in result["intelligence_review_queue"][:12]:
        intel = item["market_intelligence"]
        title = item["title"].replace("[", "\\[").replace("]", "\\]").replace("|", "/")
        url = item["url"].replace(")", "%29")
        quantities = ", ".join(intel["quantities_quoted_from_headline"]) or "none"
        rows.append(f"- [{title}]({url}) — {intel['event_stage']} | "
                    f"headline figures: {quantities} | {item['source_time_basis']}")
        rows.append(f"  - Verify: {intel['research_question']}")
    if not result["intelligence_review_queue"]:
        rows.append("No classified leads in the selected research shortlist.")
    rows.extend(["", "## Discovery-only leads requiring verification", ""])
    if not focus["discovery_index_only_review"]:
        rows.append("None qualified in the latest sampled index; not proof that no news occurred.")
    for i, item in enumerate(focus["discovery_index_only_review"], 1):
        title = item["title"].replace("[", "\\[").replace("]", "\\]").replace("|", "/")
        url = item["url"].replace(")", "%29")
        rows.append(f"{i}. [{title}]({url}) — {item['category']} | INDEX TIME ONLY")
    rows.extend([
        "",
        f"Issuer announcements held for separate review: **{len(focus['issuer_claims_review'])}**.",
        f"Date-only regulatory leads held for separate review: **{len(focus['regulatory_date_only_review'])}**.",
        "",
        "## Official statistical product updates (NOT market news)", "",
    ])
    for product in result["data_product_watch"]:
        title = product["title"].replace("[", "\\[").replace("]", "\\]")
        rows.append(f"- [{title}]({product['url'].replace(')', '%29')}) — data release notice only; not a news event")
    if not result["data_product_watch"]:
        rows.append("No recent official data product notifications observed.")
    rows.extend(["", "## Held from the main shortlist (review watch only)", "",
                 f"**{result['held_from_main_storylist_count']}** source-linked leads withheld from the public research shortlist.",
                 "These metadata links remain available for analysts; none is automatically discarded from the upstream collector.",
                 "Hold reasons: " + ", ".join(f"{reason}={count}" for reason,count in
                     sorted(result["held_from_main_reason_counts"].items())) if
                     result["held_from_main_reason_counts"] else "Hold reasons: none",
                 ""])
    for row in result["held_research_review_links"]:
        label = row["title"].replace("[", "\\[").replace("]", "\\]").replace("|", "/")
        uri = row["url"].replace(")", "%29")
        rows.append(f"- [{label}]({uri}) — {row['category']} | {', '.join(row['hold_reasons'])}")
    if not result["held_research_review_links"]:
        rows.append("No sources held for review in this scan.")
    rows.extend(["", "## Extended research backlog (unapproved)", ""])
    if not result["stories"]:
        rows += ["No qualifying news leads observed. Check upstream collection reports."]
    for i, x in enumerate(result["stories"], 1):
        title = x["title"].replace("[", "\\[").replace("]", "\\]").replace("|","/")
        url = x["url"].replace(")", "%29")
        rows.append(f"{i}. **[{title}]({url})** — {x['category']} | {x['origin']} | score {x['relevance_score']}")
        rows.append(f"   - Timestamp basis: {x['time_basis']} ({x['observed_time_utc']}). Editorial status: **unapproved**.")
        if x["needs_editor_review"]:
            rows.append("   - Review flags: " + ", ".join(x["needs_editor_review"]))
        if x["other_origins"]:
            rows.append("   - Also discovered by: " + ", ".join(x["other_origins"]))
        if x.get("related_reports"):
            rows.append(f"   - {len(x['related_reports'])} likely same-event publisher links preserved for review (not independent corroboration).")
    rows += ["", "## Coverage gaps", ""]
    rows += ["- "+cat for cat in result["missing_categories"]] or ["- No missing category observed in the selected set (not proof of complete coverage)."]
    rows += ["", "## Source-date rules", "",
             "- Official publisher feed timestamp: source-supplied, **not independent fact verification**.",
             "- Government regulatory record: publication date only.",
             "- GDELT: first-seen/index timestamp only; cannot establish article publication time.",
             "- Press releases: feed date and company claims, not independent journalism.",
             "- No source material is automatically published or distributed."]
    (output_dir / "desk.md").write_text("\n".join(rows)+"\n", encoding="utf-8")
    return result

def main(argv=None):
    p=argparse.ArgumentParser()
    p.add_argument("--rss-state", default="state/articles.json")
    p.add_argument("--discovery-state", default="state/discovery.json")
    p.add_argument("--releases-state", default="state/press_releases.json")
    p.add_argument("--output", default="output/desk")
    p.add_argument("--as-of-utc", default=None,
                   help="Rebuild from a persisted publisher scan cutoff; never pretend a metadata-only refresh collected new articles")
    args=p.parse_args(argv)
    as_of = as_time(args.as_of_utc) if args.as_of_utc else None
    if args.as_of_utc and as_of is None:
        p.error("--as-of-utc requires an offset-aware ISO 8601 timestamp")
    r=generate(args.rss_state,args.discovery_state,args.releases_state,
               args.output,now=as_of,strict_cutoff=as_of is not None)
    print(json.dumps({k:r[k] for k in ("unique_relevant_urls_7d","selected_research_links","queue_counts","missing_categories")},indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
