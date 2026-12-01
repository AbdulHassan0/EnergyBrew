"""Six independently runnable EnergyBrew sector-research agents.

No LLM keys or API calls, article-body copying, publishing or email delivery.
One read-only news snapshot drives six separate processes with distinct
source preferences, editorial prompts and topic-specific scoring.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from event_dedup import same_event
from news_quality import _priority, BLOCKED_EDITORIAL_FLAGS, BEATS
from public_collector_guard import ensure_sources_public, validate_records
from research_desk import entry, load, ORIGIN_PRIORITY
from source_catalog import DAILY_SOURCES, REFERENCE_SOURCES, SOURCE_CANDIDATES

PROFILE_DATA = [
  {
    "slug": "natural_gas",
    "beat": "Natural Gas",
    "preferred_sources": [
      "OilPrice.com News",
      "EIA Today in Energy",
      "Offshore Technology",
      "Oil & Gas 360",
      "Energy Connects"
    ],
    "discovery_topics": [
      "us_natural_gas",
      "gas_pipelines",
      "energy_policy"
    ],
    "signals": [
      "\\bhenry hub\\b",
      "\\bnatural gas (?:storage|production|supply|demand|prices?)\\b",
      "\\b(?:haynesville|permian|ttf|gas basis|gas pipeline)\\b"
    ],
    "exclude": [
      "\\b(?:gasoline|pump prices?|gas station|retail gasoline)\\b"
    ],
    "mission": "Natural-gas fundamentals, storage, regional production, basis, pipeline balances and physical supply-demand.",
    "source_policy": "daily_publisher_metadata_only_reference_feeds_not_promoted"
  },
  {
    "slug": "lng",
    "beat": "LNG",
    "preferred_sources": [
      "OilPrice.com News",
      "Offshore Technology",
      "Oil & Gas 360",
      "Energy Connects",
      "gCaptain Maritime",
      "Baird Maritime"
    ],
    "discovery_topics": [
      "lng_exports",
      "lng_global",
      "energy_policy"
    ],
    "signals": [
      "\\b(?:lng|liquefied natural gas)\\b.{0,70}\\b(?:export|import|supply|cargo|terminal|contract|market)\\b",
      "\\b(?:mtpa|liquefaction|regasification|feedgas)\\b",
      "\\b(?:final investment decision|takes fid|reaches fid)\\b"
    ],
    "exclude": [
      "\\b(?:lng stock|shares? of lng)\\b"
    ],
    "mission": "Global LNG cargoes, export/import capacity, liquefaction FIDs, offtake, commissioning and feedgas.",
    "source_policy": "daily_publisher_metadata_only_reference_feeds_not_promoted"
  },
  {
    "slug": "power",
    "beat": "Power & Electricity",
    "preferred_sources": [
      "Utility Dive News",
      "Renewable Energy World",
      "Power Technology",
      "pv magazine Global",
      "World Nuclear News",
      "CleanTechnica",
      "Carbon Brief",
      "OilPrice.com News",
      "Energy Connects"
    ],
    "discovery_topics": [
      "power_markets",
      "data_centers",
      "renewables_nuclear"
    ],
    "signals": [
      "\\b(?:ercot|pjm|miso|spp|caiso|nyiso)\\b",
      "\\b(?:grid|electricity|power)\\b.{0,50}\\b(?:demand|reliability|capacity|outage|generation)\\b",
      "\\b(?:data centers?|large load|interconnection|transmission|nuclear)\\b"
    ],
    "exclude": [
      "\\b(?:personal power|political power|car battery tips)\\b"
    ],
    "mission": "Electricity markets, grid reliability, generation, transmission, large loads and data-center demand.",
    "source_policy": "daily_publisher_metadata_only_reference_feeds_not_promoted"
  },
  {
    "slug": "oil",
    "beat": "Oil & Energy",
    "preferred_sources": [
      "OilPrice.com News",
      "EIA Today in Energy",
      "Offshore Technology",
      "Oil & Gas 360",
      "Energy Connects",
      "gCaptain Maritime",
      "Baird Maritime"
    ],
    "discovery_topics": [
      "oil_prices_supply",
      "us_upstream",
      "oil_refining"
    ],
    "signals": [
      "\\b(?:wti|brent|opec|opec\\+)\\b",
      "\\b(?:crude oil|oil production|oil inventories|refinery|diesel)\\b",
      "\\b(?:mbpd|bpd|barrels? per day|oil tanker)\\b"
    ],
    "exclude": [
      "\\b(?:oil painting|cooking oil|motor oil tips|energy stocks? to buy)\\b"
    ],
    "mission": "Crude fundamentals, WTI/Brent, refinery flows, upstream supply, inventory and OPEC decisions.",
    "source_policy": "daily_publisher_metadata_only_reference_feeds_not_promoted"
  },
  {
    "slug": "infrastructure",
    "beat": "Infrastructure & Investment",
    "preferred_sources": [
      "Utility Dive News",
      "Renewable Energy World",
      "Offshore Technology",
      "Power Technology",
      "pv magazine Global",
      "World Nuclear News",
      "Oil & Gas 360",
      "Energy Connects",
      "gCaptain Maritime",
      "Baird Maritime"
    ],
    "discovery_topics": [
      "gas_pipelines",
      "energy_investment",
      "energy_policy"
    ],
    "signals": [
      "\\b(?:pipeline|midstream|transmission line|substation|interconnection)\\b",
      "\\b(?:capacity expansion|final investment decision|project financing|capital spending)\\b",
      "\\b(?:ferc|certificate|permit|construction)\\b"
    ],
    "exclude": [
      "\\b(?:investment tips|portfolio picks|crypto investment)\\b"
    ],
    "mission": "Energy pipelines, grid buildout, permits, investment commitments, capacity and in-service milestones.",
    "source_policy": "daily_publisher_metadata_only_reference_feeds_not_promoted"
  },
  {
    "slug": "geopolitics",
    "beat": "Geopolitics",
    "preferred_sources": [
      "OilPrice.com News",
      "Offshore Technology",
      "Oil & Gas 360",
      "Carbon Brief",
      "Energy Connects",
      "gCaptain Maritime",
      "Baird Maritime"
    ],
    "discovery_topics": [
      "geo_energy_shipping",
      "geo_energy_sanctions",
      "geo_energy_conflict"
    ],
    "signals": [
      "\\b(?:strait of hormuz|red sea|suez|black sea)\\b",
      "\\b(?:sanctions?|tariffs?|embargo|export ban)\\b.{0,60}\\b(?:oil|energy|gas|lng|crude)\\b",
      "\\b(?:oil|gas|lng|energy)\\b.{0,60}\\b(?:strike|attack|war|blockade|disruption)\\b"
    ],
    "exclude": [
      "\\b(?:election polls?|political party gossip|campaign speech)\\b"
    ],
    "mission": "Global conflict, sanctions, transport chokepoints and geopolitics with an explicit energy-market impact.",
    "source_policy": "daily_publisher_metadata_only_reference_feeds_not_promoted"
  }
]
PROFILES = {x["slug"]: x for x in PROFILE_DATA}
assert len(PROFILES) == len(BEATS) == 6
assert {x["beat"] for x in PROFILE_DATA} == set(BEATS)
assert all(set(x["preferred_sources"]) <= set(dict(DAILY_SOURCES)) for x in PROFILE_DATA)
MAX_PRIMARY = 7
MAX_REVIEW = 5
MAX_PER_DOMAIN = 2
MAX_EDITION = 18
MAX_EDITION_PER_BEAT = 4
MAX_EDITION_PER_DOMAIN = 5  # Do not turn source scarcity into a one-story field cap
# Hints from a search aggregator are unverified editorial leads, NOT an
# attestation of the named publisher's independent reporting or reuse rights.
ORIGINAL_REPORTING_RESEARCH_HINTS = frozenset({
    "natural gas intelligence", "hart energy", "rbn energy",
    "gcaptain", "baird maritime", "reuters", "associated press", "ap news",
    "financial times", "bloomberg", "energy intelligence",
})
SECONDARY_MARKET_COMMENTARY_HINTS = frozenset({
    "tradingview", "tradingnews", "fxempire", "robinhood",
    "investing.com", "marketwatch", "marketscreener", "seeking alpha",
})



def utc(value):
    if not isinstance(value, str):
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return stamp.astimezone(timezone.utc) if stamp.tzinfo else None
    except ValueError:
        return None


def prompt_fingerprint(profile, base=None):
    base = Path(base) if base is not None else Path(__file__).resolve().parent
    text = (base / "agents" / (profile["slug"] + ".md")).read_text(encoding="utf-8")
    for heading in ("## Sources", "## Priorities", "## Exclusions", "## Output contract"):
        if heading not in text:
            raise ValueError("Incomplete independent sector prompt: " + profile["slug"])
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def input_rows(rss, discovery, releases, now):
    rows = []
    for article in rss:
        if isinstance(article, dict):
            origin = "regulatory_notice" if article.get("published_precision") == "day" else "official_rss"
            row = entry(article, origin, now)
            if row:
                rows.append(row)
    for kind, records in (("global_discovery", discovery),
                          ("company_announcement", releases)):
        for item in records:
            row = entry(item, kind, now)
            if row:
                rows.append(row)
    unique = {}
    for row in rows:
        earlier = unique.get(row["url"])
        if earlier is None or ORIGIN_PRIORITY[row["origin"]] > ORIGIN_PRIORITY[earlier["origin"]]:
            unique[row["url"]] = row
    return list(unique.values())


def compact(row, score, signals, slug):
    return {
        "title": row["title"], "url": row["url"], "category": row["category"],
        "original_primary_sector": row.get("original_primary_sector", row["category"]),
        "source": row["source"], "source_class": row.get("source_class"),
        "aggregator_publisher_hint_unverified": row.get("aggregator_publisher_hint_unverified"),
        "origin": row["origin"], "domain": row["domain"],
        "observed_time_utc": row["observed_time_utc"],
        "first_collector_observed_utc": row.get("first_collector_observed_utc"),
        "time_basis": row["time_basis"],
        "publisher_time_verified": row["publisher_time_verified"],
        "priority_score": score, "sector_signals": signals, "agent": slug,
        "source_facts_verified": False,
        "editorial_status": "unapproved_research_lead",
    }


def choose(rows, limit, slug, *, index_research=False):
    chosen, domains, counted, duplicates = [], Counter(), set(), 0
    for score, row, signals in sorted(rows, key=lambda x: (-x[0], x[1]["url"])):
        if row["url"] in counted:
            continue
        overlap = next((old for old in chosen if same_event(old, row)), None)
        if overlap is not None:
            overlap.setdefault("potential_same_event_links", []).append({
                "title": row["title"], "url": row["url"],
                "note": "Possible same event; NOT independent corroboration"})
            counted.add(row["url"])
            duplicates += 1
            continue
        # Google wraps *all* sources in news.google.com links. A domain cap of
        # two would suppress diverse real source leads in our research queue.
        # The publisher label is useful ONLY for allocating review slots; it
        # is not evidence that Google indexed the canonical publisher article.
        is_google_index = (
            index_research and row.get("origin")=="global_discovery"
            and row.get("source")=="Google News RSS Search")
        label=str(row.get("aggregator_publisher_hint_unverified") or "").casefold().strip()
        group=("google_index_hint:"+label if is_google_index and label
               else "google_index_unknown:"+row["url"] if is_google_index
               else row["domain"])
        cap=1 if is_google_index and label else MAX_PER_DOMAIN
        if len(chosen) >= limit or domains[group] >= cap:
            continue
        chosen.append(compact(row, score, signals, slug))
        counted.add(row["url"])
        domains[group] += 1
    return chosen, duplicates


def run_agent(slug, rss, discovery, releases, *, now, source_health=None,
              discovery_topic_health=None, discovery_provider_cooldown=None,
              snapshot_sha=None, prompt_root=None):
    if slug not in PROFILES:
        raise ValueError("Unknown sector research agent: " + str(slug))
    if not isinstance(now, datetime) or now.utcoffset() is None:
        raise ValueError("Sector research cutoff must have a timezone")
    now = now.astimezone(timezone.utc)
    profile = PROFILES[slug]
    prompt_hash = prompt_fingerprint(profile, prompt_root)
    matched, excluded = 0, Counter()
    buckets = {"publisher": [], "index": [], "issuer": [], "regulatory": [],
               "data_product": []}
    positive = [re.compile(p, re.I) for p in profile["signals"]]
    negative = [re.compile(p, re.I) for p in profile["exclude"]]
    for row in input_rows(rss or [], discovery or [], releases or [], now):
        if row["category"] != profile["beat"]:
            # Cross-sector events belong to independent specialist research
            # queues when their *title* explicitly signals another commodity
            # or asset. Final editor de-duplicates same URL/event across beats.
            if profile["beat"] not in row.get("coverage_themes", []):
                continue
            row = dict(row, original_primary_sector=row["category"],
                       category=profile["beat"])
        matched += 1
        first = utc(row.get("first_collector_observed_utc"))
        if first is not None and first > now:
            excluded["observed_after_cutoff"] += 1
            continue
        when = utc(row["observed_time_utc"])
        age_hours = (now - when).total_seconds()/3600 if when else 999999
        if age_hours < 0 or age_hours > 30:
            excluded["outside_research_window"] += 1
            continue
        if any(regex.search(row["title"]) for regex in negative):
            excluded["sector_specific_false_positive"] += 1
            continue
        flags = set(row.get("needs_editor_review") or [])
        if "scheduled_statistical_product_notification_not_news" in flags:
            # Data products may be useful to a specialist analyst, but a
            # routine statistical release must not pad the newsletter.
            measured = _priority(row, now)
            if measured is not None:
                data_score, data_signals, _ = measured
                buckets["data_product"].append(
                    (data_score, row, list(data_signals)))
            continue
        if flags & BLOCKED_EDITORIAL_FLAGS:
            excluded["editorial_review_required"] += 1
            continue
        # Archived reference feeds may remain in publisher state for seven
        # days, but cannot be promoted to today's daily publisher headlines.
        # Routine statistical-product alerts are separated earlier above.
        if (row["origin"] == "official_rss" and
                row.get("source") not in dict(DAILY_SOURCES)):
            excluded["non_daily_publisher_source"] += 1
            continue
        priority = _priority(row, now)
        if priority is None:
            excluded["no_priority_basis"] += 1
            continue
        base_score, signals, unused_age = priority
        matched_signals = [str(i+1) for i, pattern in enumerate(positive)
                           if pattern.search(row["title"])]
        bonus = min(18, len(matched_signals)*7)
        if row.get("source") in profile["preferred_sources"]:
            bonus += 8
        score = base_score + bonus
        if row.get("origin")=="global_discovery" and row.get("source")=="Google News RSS Search":
            label=str(row.get("aggregator_publisher_hint_unverified") or "").casefold().strip()
            if label in SECONDARY_MARKET_COMMENTARY_HINTS:
                # This is a daily energy-news briefing, not a collection of
                # futures trading forecasts and brokerage recommendations.
                score-=32
            elif label in ORIGINAL_REPORTING_RESEARCH_HINTS:
                # A sector-specialist *hint* helps discover original reports;
                # it does NOT grant publication or verification privileges.
                score+=14
        if score < 45:
            excluded["below_materiality_threshold"] += 1
            continue
        kind = row["origin"]
        bucket = ("publisher" if kind == "official_rss" and row["publisher_time_verified"]
                  else "index" if kind == "global_discovery" and age_hours <= 24
                  else "issuer" if kind == "company_announcement" and age_hours <= 24
                  else "regulatory" if kind == "regulatory_notice" else None)
        if bucket is None:
            excluded["insufficient_origin_evidence"] += 1
            continue
        buckets[bucket].append((score, row, signals +
                                 ["sector_priority_"+i for i in matched_signals]))
    primary, duplicates = choose(buckets["publisher"], MAX_PRIMARY, slug)
    # If a source was already recovered directly via its publisher's RSS,
    # don't waste scarce Google/GDELT research slots on the same development.
    # Index dates remain non-publisher dates even when a match is found.
    unverified_without_direct=[]
    duplicates_already_publisher_dated=0
    for source_row in buckets["index"]:
        if any(same_event(source_row[1],direct) for direct in primary):
            duplicates_already_publisher_dated+=1
        else:
            unverified_without_direct.append(source_row)
    index, _ = choose(unverified_without_direct, MAX_REVIEW, slug, index_research=True)
    issuer, _ = choose(buckets["issuer"], 2, slug)
    regulatory, _ = choose(buckets["regulatory"], 3, slug)
    data_updates, _ = choose(buckets["data_product"], 4, slug)
    for row in data_updates:
        row["editorial_status"] = "official_data_product_notification_not_news"
    health = source_health if isinstance(source_health, dict) else {}
    sources = {}
    for source in profile["preferred_sources"]:
        info = health.get(source) or {}
        until = utc(info.get("rate_limit_cooldown_until_utc"))
        last_success = utc(info.get("last_success_utc"))
        newest = utc(info.get("newest_feed_published_utc"))
        age_hours = ((now-last_success).total_seconds()/3600
                     if last_success and last_success <= now else None)
        publication_age_hours = ((now-newest).total_seconds()/3600
                                 if newest and newest <= now else None)
        sources[source] = {
            "state": ("not_observed" if not info else
                      "rate_limited" if until and until > now else
                      "last_scan_failed" if info.get("consecutive_failures",0)>0 else
                      "stale_poll_history" if age_hours is None or age_hours > 8 else
                      "connected_but_no_recent_publications" if (
                          publication_age_hours is None or publication_age_hours > 48
                      ) else "recent_publisher_activity"),
            "last_success_age_hours": round(age_hours,1) if age_hours is not None else None,
            "newest_feed_published_utc": info.get("newest_feed_published_utc"),
            "publication_age_hours": (
                round(publication_age_hours,1) if publication_age_hours is not None
                else None
            ),
            "last_success_utc": info.get("last_success_utc"),
            "rate_limit_cooldown_until_utc": info.get("rate_limit_cooldown_until_utc"),
        }
    topic_health = discovery_topic_health if isinstance(
        discovery_topic_health, dict) else {}
    topic_sources = {}
    for topic in profile["discovery_topics"]:
        state = topic_health.get(topic) or {}
        success = utc(state.get("last_success_utc"))
        last_attempt = utc(state.get("last_attempt_utc"))
        topic_sources[topic] = {
            "last_attempt_utc": state.get("last_attempt_utc"),
            "last_success_utc": state.get("last_success_utc"),
            "hours_since_success": (
                round((now-success).total_seconds()/3600,1)
                if success and success <= now else None
            ),
            "state": (
                "not_attempted" if not last_attempt else
                "recent_query_success" if success and success <= now and
                    (now-success) <= timedelta(hours=24) else
                "old_query_success" if success else "attempted_no_success"
            ),
        }
    return {
        "agent": slug, "beat": profile["beat"], "mission": profile["mission"],
        "prompt_path": "agents/" + slug + ".md", "prompt_sha256_prefix": prompt_hash,
        "preferred_sources": profile["preferred_sources"],
        "discovery_topic_research_plan": profile["discovery_topics"],
        "snapshot_sha": snapshot_sha, "generated_utc": now.isoformat(),
        "status": "independent_metadata_research_only_unapproved",
        "publisher_dated_candidates": primary, "publisher_dated_count": len(primary),
        "index_only_review": index,
        "discovery_duplicates_already_in_direct_rss_suppressed": duplicates_already_publisher_dated,
        "issuer_claims_review": issuer,
        "regulatory_date_only_review": regulatory,
        "official_data_product_updates": data_updates,
        "source_health": sources,
        "reference_context_feeds_not_daily": [
            name for name,_ in REFERENCE_SOURCES
            if name in ("EIA What's New","Federal Register notices",
                        "European Commission DG Energy","PJM Inside Lines",
                        "ISO New England Newswire")
        ],
        "staged_sources_pending_reliability_or_rights": {
            name: {"beats": meta["beats"], "status":meta["reason"]}
            for name,meta in SOURCE_CANDIDATES.items()
            if profile["beat"] in meta["beats"]
        },
        "discovery_topic_health": topic_sources,
        "global_discovery_cooldown_until_utc": discovery_provider_cooldown,
        "sector_leads_examined": matched,
        "excluded_reason_counts": dict(excluded),
        "potential_same_event_duplicates": duplicates,
        "gaps": (["no_qualifying_publisher_dated_story"] if not primary else []) +
                (["direct_source_coverage_incomplete"] if not any(
                    x["source"] in profile["preferred_sources"] for x in primary) else []),
        "model_used": False, "summaries_written": 0,
        "source_text_available": False, "publication_approved": False,
    }


def combine_agents(results, *, limit=MAX_EDITION):
    """Independent editor combines several qualified developments per field."""
    if type(limit) is not int or limit < 0:
        raise ValueError("Invalid edition cap")
    found = {}
    for result in results:
        slug = result.get("agent")
        if slug not in PROFILES or slug in found or result.get("beat") != PROFILES[slug]["beat"]:
            raise ValueError("Six unique correctly named sector agent results required")
        if result.get("status") != "independent_metadata_research_only_unapproved":
            raise ValueError("Unsafe or incomplete sector agent status")
        found[slug] = result
    if set(found) != set(PROFILES):
        raise ValueError("Missing one or more sector research agents")
    for slug,result in found.items():
        for row in result.get("publisher_dated_candidates", []):
            if (not isinstance(row,dict) or row.get("agent") != slug or
                    row.get("category") != PROFILES[slug]["beat"] or
                    row.get("origin") != "official_rss" or
                    row.get("publisher_time_verified") is not True or
                    not isinstance(row.get("url"),str) or
                    not isinstance(row.get("title"),str)):
                raise ValueError("Sector candidate violates provenance or category ownership")
    snapshots = {v.get("snapshot_sha") for v in found.values()}
    generated = {v.get("generated_utc") for v in found.values()}
    if len(snapshots) != 1 or None in snapshots or len(generated) != 1:
        raise ValueError("Sector agents must share one immutable snapshot and cutoff")
    per_beat, per_domain, selected = Counter(), Counter(), []
    def add(row):
        if len(selected) >= limit:
            return False
        cat, url, domain = row["category"], row["url"], row["domain"]
        if (per_beat[cat] >= MAX_EDITION_PER_BEAT or
                per_domain[domain] >= MAX_EDITION_PER_DOMAIN or
                any(same_event(row,old) for old in selected)):
            return False
        selected.append(row)
        per_beat[cat] += 1
        per_domain[domain] += 1
        return True
    # Up to TWO actual developments per field first, then fill by significance.
    # Missing fields never receive filler. No rigid single-story cap.
    for slot in (1,2):
        for slug in PROFILES:
            rows = sorted(found[slug]["publisher_dated_candidates"],
                          key=lambda x: (-x["priority_score"], x["url"]))
            for row in rows:
                if per_beat[row["category"]] < slot and add(row):
                    break
    remaining = sorted((r for v in found.values()
                        for r in v["publisher_dated_candidates"]),
                       key=lambda x: (-x["priority_score"], x["url"]))
    for row in remaining:
        add(row)
    concentration = Counter(row["domain"] for row in selected)
    concentration_warning = (
        len(selected) >= 3 and bool(concentration) and
        max(concentration.values()) / len(selected) >= .75
    )
    grouped = {p["beat"]: [r for r in selected if r["category"] == p["beat"]]
               for p in PROFILE_DATA}
    return {
        "generated_utc": next(iter(generated)), "snapshot_sha": next(iter(snapshots)),
        "status": "six_field_research_not_publishable",
        "target_read_minutes": 5, "editorial_word_budget_max": 650,
        "edition_candidate_cap": limit, "edition_research_candidates": selected,
        "category_updates": grouped,
        "per_category_counts": {k: len(v) for k,v in grouped.items()},
        "agent_activity": {p["beat"]: {
            "publisher_dated": found[p["slug"]]["publisher_dated_count"],
            "discovery_review": len(found[p["slug"]]["index_only_review"]),
            "issuer_claims_review": len(found[p["slug"]]["issuer_claims_review"]),
            "regulatory_review": len(found[p["slug"]]["regulatory_date_only_review"]),
            "official_data_product_updates": len(
                found[p["slug"]].get("official_data_product_updates", [])),
            "gaps": found[p["slug"]]["gaps"],
        } for p in PROFILE_DATA},
        "summary_count": 0, "fact_checked": False,
        "publication_approved": False, "no_single_story_category_cap": True,
        "publisher_domain_concentration": dict(concentration),
        "publisher_concentration_warning": (
            "A single publisher supplies at least 75% of selected stories; "
            "source diversity and corroboration require editorial review"
            if concentration_warning else None
        ),
        "missing_primary_beats": [beat for beat,rows in grouped.items() if not rows],
    }


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False)+"\n",encoding="utf-8")
    tmp.replace(path)


def main(argv=None):
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action",required=True)
    run = sub.add_parser("run")
    run.add_argument("--beat",choices=list(PROFILES),required=True)
    run.add_argument("--rss",type=Path,default=Path("state/articles.json"))
    run.add_argument("--discovery",type=Path,default=Path("state/discovery.json"))
    run.add_argument("--google-news",type=Path,default=Path("state/google_news.json"))
    run.add_argument("--releases",type=Path,default=Path("state/press_releases.json"))
    run.add_argument("--snapshot",type=Path,default=Path("state/snapshot_meta.json"))
    run.add_argument("--output",type=Path,default=Path("output/sector_agents"))
    merge = sub.add_parser("combine")
    merge.add_argument("--input",type=Path,default=Path("output/sector_agents"))
    merge.add_argument("--output",type=Path,default=Path("output/sector_digest"))
    args = parser.parse_args(argv)
    ensure_sources_public()
    if args.action == "run":
        for path,key in ((args.rss,"articles"),(args.discovery,"leads"),
                         (args.releases,"leads"),(args.google_news,"leads")):
            validate_records(path,key)
        metadata=json.loads(args.snapshot.read_text(encoding="utf-8"))
        sha=metadata.get("state_sha")
        if not isinstance(sha,str) or not re.fullmatch(r"[a-f0-9]{40}",sha):
            raise ValueError("Missing immutable snapshot commit identifier")
        source=json.loads(args.rss.read_text(encoding="utf-8"))
        discovered_state=json.loads(args.discovery.read_text(encoding="utf-8")) if args.discovery.exists() else {}
        # Google RSS results are research-only search-index links, with an
        # unverified aggregator feed clock: cannot become publisher candidates.
        google_research=load(args.google_news,"leads")
        output=run_agent(args.beat,load(args.rss,"articles"),
                         load(args.discovery,"leads")+google_research,
                         load(args.releases,"leads"),
                         now=utc(metadata.get("snapshot_as_of_utc")) or datetime.now(timezone.utc),
                         source_health=source.get("source_health"),
                         discovery_topic_health=discovered_state.get("topics"),
                         discovery_provider_cooldown=discovered_state.get(
                             "provider_cooldown_until_utc"),
                         snapshot_sha=sha)
        write_json(args.output / (args.beat+".json"),output)
        print(json.dumps({"agent":args.beat,"primary":output["publisher_dated_count"],
                          "review_index":len(output["index_only_review"]),
                          "google_index_research_supplied":len(google_research),
                          "all_google_leads_unverified":True}))
        return 0
    results=[json.loads((args.input/(slug+".json")).read_text(encoding="utf-8"))
             for slug in PROFILES]
    digest=combine_agents(results)
    write_json(args.output/"field_updates.json",digest)
    lines=["# EnergyBrew: six independent energy-sector research updates","",
           "Research only; nothing has been fact-checked, approved or sent.",
           "News snapshot: "+digest["snapshot_sha"],""]
    for category,rows in digest["category_updates"].items():
        lines+=["## "+category,""]
        if not rows:
            lines.append("No qualifying publisher-dated leads in observed data. This is not proof of no sector news.")
        for row in rows:
            lines.append("- ["+row["title"].replace("[","\\[").replace("]","\\]")+
                         "]("+row["url"].replace(")","%29")+") — "+
                         str(row["source"])+"; "+row["time_basis"])
        lines.append("")
    lines.append("GDELT index-only, issuer claims and date-only regulatory actions remain in separate agent review queues.")
    (args.output/"field_updates.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(json.dumps({"status":digest["status"],"counts":digest["per_category_counts"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
