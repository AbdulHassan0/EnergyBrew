# EnergyBrew — Five-minute morning energy newsletter (research preview)

**News-collection status (December 1, 2026): 14 DAILY RSS SOURCES LIVE; NEWS ENGINE STILL BLOCKED ON QUALITY EVIDENCE.** The hosted 14-publisher production refresh [46575013102](https://github.com/AbdulHassan0/EnergyBrew/actions/runs/46575013102) connected **14/14** direct publisher RSS feeds, parsed **93 fresh entries** and identified **52 relevant headline research leads** within its collection window. The sixth field Geopolitics and LNG now have separate direct journalism source links from gCaptain, while Natural Gas still has only OilPrice.com in its qualified 24-hour newsroom count. Six-sector Google News RSS research also connected 6/6 topics and indexed 277 additional potential leads, explicitly unverified. A strict [technical readiness gate](https://github.com/AbdulHassan0/EnergyBrew/blob/collector-state/state/news_engine_readiness_latest.md) holds the project at **BLOCKED** until multi-day morning reliability and Natural Gas publisher diversity are demonstrated. No newsletter sent, fact-checking certified, source content licensed, or phase progression authorized.

This repository contains both **energy news collection infrastructure** and the [EnergyBrew website preview](https://abdulhassan0.github.io/EnergyBrew/). The web experience is built around **five minutes of energy news with your morning coffee**. It does not yet send subscriber emails or publish independently fact-checked, editorially approved summaries.

## Open EnergyBrew and its live source research

- **[Open EnergyBrew — five-minute morning preview](https://abdulhassan0.github.io/EnergyBrew/)** — responsive edition and searchable research desk with real, unapproved source leads
- **[Unified ranked EnergyBrew Research Desk](https://github.com/AbdulHassan0/EnergyBrew/blob/collector-state/state/desk_latest.md)** — prioritized energy stories with direct publisher links, source provenance and timestamp caveats
- [Daily collection reliability, article volume and scan gaps](https://github.com/AbdulHassan0/EnergyBrew/blob/collector-state/state/metrics_latest.md)
- [Collection health, live-source status and coverage gaps](https://github.com/AbdulHassan0/EnergyBrew/blob/collector-state/state/health_latest.md)
- [Timestamped official stories — last 24 hours](https://github.com/AbdulHassan0/EnergyBrew/blob/collector-state/state/editorial_candidates_24h.json)
- [Government pipeline and regulatory watchlist](https://github.com/AbdulHassan0/EnergyBrew/blob/collector-state/state/regulatory_watch.json)
- [Global news discovery (publisher dates unverified)](https://github.com/AbdulHassan0/EnergyBrew/blob/collector-state/state/research_leads_24h.json)
- [Company/newswire release leads (not independently verified)](https://github.com/AbdulHassan0/EnergyBrew/blob/collector-state/state/releases_leads_24h.json)

## Publisher source tiers (December 1, 2026)

A feed returning HTTP 200 is not necessarily suitable for a five-minute
**daily** morning energy briefing. The exact source registry and six-beat
mapping live in [source_catalog.py](source_catalog.py).

| Lane | Count | What it does |
|---|---:|---|
| **Daily active publisher RSS** | **14** | EIA Today in Energy; OilPrice; Utility Dive; Renewable Energy World; **Offshore Technology, Power Technology, pv magazine, Carbon Brief, CleanTechnica, Oil & Gas 360, World Nuclear News, Energy Connects, gCaptain and Baird Maritime** |
| **Official/reference context** | **13** | EIA, DOE, NRC, EU Energy, FERC Federal Register, PJM and ISO New England; low-volume or date-only; reviewed in an isolated **weekly** pipeline, not treated as daily journalism |
| **Parked after upstream rate limiting** | **1** | Offshore Energy News (repeated 429). Do not change hosts or bypass publisher limits |
| **Staged specialist candidates** | **7+** | LNG, gas, power, shipping, infrastructure sources pending activity and rights review; no automatic publishing |

### New original-authority critical-event watch

An agency/grid operator may publish *one major decision* even when its feed is
too infrequent to support the ordinary daily newsletter. To avoid missing it,
EnergyBrew runs an **independent 6-source early-morning authority watch** over
NRC, DOE Energy News, European Commission Energy, Federal Register/FERC notices,
PJM and ISO New England. It preserves original publication time **or date-only
precision**, first-local-collection evidence, separate primary-source status,
and an explicit human-review queue. **No official item counts as a second
independent journalist or is automatically approved.**

- [First successful internet-connected official-event scan](https://github.com/AbdulHassan0/EnergyBrew/actions/runs/46570986864): **6/6** source feeds connected; one material primary-source announcement, an NRC commercial uranium enrichment plant license, retained for Power & Electricity review. One scan does NOT establish schedule reliability.
- [Live original-authority review](https://github.com/AbdulHassan0/EnergyBrew/blob/collector-state/state/official_events_latest.md), separate from weekly references and daily publisher news.
- [06:30 Central cutoff handoff](official_event_handoff.py) is included as `OFFICIAL_AUTHORITY_REVIEW.json` in both morning research and unapproved editorial artifacts. Unknown, stale and post-cutoff observations are labeled and cannot silently enter that morning's publisher editorial queue.

The [shared multi-beat title taxonomy](sector_taxonomy.py) now recovers
**SPP transmission investment, NRC uranium enrichment, oil-field decisions,
LNG/gas pipelines and cross-commodity geopolitical actions** for multiple
specialist agents. One source URL is still a **single news event**, and final
research selection deduplicates it.

**[Daily six-category source diversity gate](https://github.com/AbdulHassan0/EnergyBrew/actions/workflows/daily-source-smoke.yml)**
executes a real read-only hosted feed test on relevant code changes. The
[latest report after the next regular full scan](https://github.com/AbdulHassan0/EnergyBrew/blob/collector-state/state/sector_source_coverage_latest.md)
measures *actual publisher-dated, locally observed* leads per category;
it cannot count stale references or unverified GDELT discovery as daily news.
The [weekly official-context workflow](https://github.com/AbdulHassan0/EnergyBrew/actions/workflows/reference-sources.yml)
writes separate `state/reference_articles.json` and `reference_latest.md`;
its **first hosted run passed** ([live reference workflow run](https://github.com/AbdulHassan0/EnergyBrew/actions/runs/46569476130)): 13/13 feeds connected and 26 archived reference URLs stored, all ineligible for daily newsletter news. GitHub cron is still best-effort; one working run does not prove future schedule reliability.

**Live source baseline (14-feed bootstrap):** 14/14 connected, 93
fresh entries and 52 title-filtered energy leads. Five of six categories
showed at least two direct editorial RSS outlets in this scan:
**Natural Gas is still a single-publisher dependency.** The six-sector
Google News RSS index is for finding missing publishers and stories, not
for pretending additional direct sources are verified. Source rights,
syndication origin, individual story fact checking and multi-day
pre-7 AM delivery reliability remain unresolved.

The research pipeline is **locked** to news sourcing and processing;
the [strict readiness scorecard](https://github.com/AbdulHassan0/EnergyBrew/blob/collector-state/state/news_engine_readiness_latest.md)
will not greenlight later stages when any operational, editorial or
commercial-use condition is missing. New [Google sector source discovery](google_news_discovery.py)
maintains six independent research queues and 429/403 cooldown.

## Six independent sector research agents

The field-specific research engine now uses **six independent GitHub Actions
jobs**: Natural Gas, LNG, Power & Electricity, Oil & Energy, Infrastructure &
Investment, and Geopolitics. Each has its own public-sources preference list,
topic-specific relevance signals, exclusions, and original editorial playbook
in [agents/](agents/). These processes research source-linked metadata from
one immutable source snapshot, not each other's results.

**More than one story per category is supported.** A sector agent can retain
up to seven materially distinct direct publisher-dated leads; a separate
research editor chooses up to four per field for a concise 18-story maximum
shortlist and separately reports gaps, index-only discoveries, company claims
and date-only regulation. These are caps, never quotas or a reason to pad.

- [Independent six-sector GitHub Actions workflow](https://github.com/AbdulHassan0/EnergyBrew/actions/workflows/sector-agents.yml)
- [Latest six-field source-linked research report](https://github.com/AbdulHassan0/EnergyBrew/blob/collector-state/state/field_updates_latest.md) (appears only after first successful run)
- [Six individual sector research output files](https://github.com/AbdulHassan0/EnergyBrew/tree/collector-state/state/agents) (appears after first successful run)

The six jobs execute independently on free GitHub-hosted runners, but are
**deterministic research workers, not six active AI inference services**.
Prompts are ready for a future source-authorized LLM review step. No
article bodies are scraped, no summaries are invented, no newsletter is
approved or sent, and GitHub cron remains best-effort.

## Five-minute newsletter workflow (new)

- **[Approved edition archive](https://abdulhassan0.github.io/EnergyBrew/editions/)** — real approved issues only; empty until the first one passes human editorial verification
- [Morning editorial research queue workflow](https://github.com/AbdulHassan0/EnergyBrew/actions/workflows/morning-editorial.yml) — prepares source-linked, unapproved review draft and email layout; public-repo artifacts are not confidential
- [Human editorial checklist](newsletter/EDITORIAL.md) — original source/date/fact/rights review, summaries, and why-it-matters explanations
- [Newsletter renderer and publisher](newsletter.py) — fails closed for unapproved editions, generates responsive email HTML/plain text and an issue archive
- [Manual one-mailbox email test](https://github.com/AbdulHassan0/EnergyBrew/actions/workflows/newsletter-test-send.yml) — requires an approved issue, configured SMTP secrets, and explicit test-send permission; **no subscriber mailing is enabled**

**Hosting boundary:** GitHub and the collector-state branch are PUBLIC. The running collector stores public-source links/headlines only, with a metadata guard before persistence. Restricted feeds, credentials, confidential editorial material and subscriber data require a separate private workspace and appropriate rights.

## Live services

| Workflow | Function | Scheduled frequency |
|---|---|---|
| [Daily publisher RSS + research pipeline](https://github.com/AbdulHassan0/EnergyBrew/actions/workflows/live-collector.yml) | 14 validated active publisher RSS sources; GDELT DOC/GAL, issuer leads; merged research desk and six-category coverage gaps; does **not** poll the 13 weekly reference feeds | Four times daily |
| [Frequent global discovery](https://github.com/AbdulHassan0/EnergyBrew/actions/workflows/frequent-gal.yml) | GDELT rolling Global Article List; preserve discoveries; refresh ranked research desk and reliability scorecard | Best-effort periodic, subject to GitHub delays |
| [Google six-sector source-discovery](https://github.com/AbdulHassan0/EnergyBrew/actions/workflows/google-news-sector-discovery.yml) | Six energy-sector indexed publisher-link searches; 429 throttling and unverified timestamps held apart from direct reporting | Four opportunities/day |
| [Strict news-engine readiness gate](https://github.com/AbdulHassan0/EnergyBrew/actions/workflows/news-engine-readiness-gate.yml) | Five-day morning evidence, all-six-beat publisher diversity, no duplicate news, quality-test pass, no phase unlock | After each research refresh |
| [Critical 6-source authority event watch](https://github.com/AbdulHassan0/EnergyBrew/actions/workflows/official-event-watch.yml) | Pre-7 AM CT original-regulator/grid/agency material decisions; separate source status and 06:30 cutoff review artifact, never auto-approved as journalism | Early morning, best-effort |
| [Weekly slow-source reference watcher](https://github.com/AbdulHassan0/EnergyBrew/actions/workflows/reference-sources.yml) | Non-daily regulatory, agency, statistical, operator feed updates; separate state and no editorial promotion | Weekly |
| [Read-only daily-feed smoke](https://github.com/AbdulHassan0/EnergyBrew/actions/workflows/daily-source-smoke.yml) | Test real feed connectivity and six-category publisher diversity without changing production state | On source-code updates / manual |

Collector jobs share one GitHub Actions state-writer concurrency group. Writes require a successful metadata safety gate. Staggered schedules help avoid collisions but cannot guarantee complete GDELT rolling-sample coverage.

**Provenance rules:** Original official publisher RSS timestamps, Federal Register publication dates, GDELT index-first-seen timestamps, and press-release feed dates are labeled **differently**. None guarantees truth or publication rights.

The source ranking is intentionally conservative: original official headlines rank above corporate promotional releases. The desk limits company releases and repeated links from one domain, flags low-commercial-value stories, and exposes category gaps. These are editorial research *candidates*, never fact-checked newsletter copy.

## Initial observations, not a reliability guarantee

The earlier November 18, 2026 hosted pilot observed **11 accessible official feeds**, alongside global discovery, press-release feeds, and a working shared state store. A private research desk run identified **55 relevant URL records in retained history**, selected 24 diverse research links across 21 domains, and kept their source classifications separate. Many of those links were **not** independently date-verified; only one high-signal official link was inside the observed 24-hour window.

The **seven-day operational pilot is incomplete**. GitHub Actions schedules may be late or missed, especially for a rolling 15-minute feed. [The reliability scorecard](https://github.com/AbdulHassan0/EnergyBrew/blob/collector-state/state/metrics_latest.md) is the source of truth rather than these dated figures.

## Developer commands (Python 3.12; no npm)

```bash
python -m unittest discover -s tests -v
python collector.py --state state/articles.json --output output/collector --hours 48
python reference_collector.py --state state/reference_articles.json --output output/reference
python official_event_watch.py --state state/official_event_articles.json --output output/official_events
python official_event_handoff.py --events state/official_events_latest.json --output output/morning/OFFICIAL_AUTHORITY_REVIEW.json --zone America/Chicago
python sector_source_coverage.py --rss state/articles.json --scan output/collector/latest.json --output output/sector_coverage
python discovery.py --state state/discovery.json --output output/discovery --max-queries 4
python gal.py --state state/discovery.json --output output/gal
python press_releases.py --state state/press_releases.json --output output/releases
python research_desk.py --rss-state state/articles.json --discovery-state state/discovery.json --releases-state state/press_releases.json --output output/desk
python ops_metrics.py --rss state/articles.json --discovery state/discovery.json --releases state/press_releases.json --output output/operations
```

**Before collecting third-party sources commercially:** confirm permitted automated access, retention, and downstream display rights. Publicly reachable RSS feeds are not automatically licensed for commercial use. Company announcements are issuer claims, and GDELT discovery links require source-date and factual checks.

See [OPERATIONS.md](OPERATIONS.md) for incident response, sampling-gap diagnostics, acceptance criteria, GitHub Actions billing considerations, and remaining production work.

## Still to ship

- Complete an uninterrupted seven-day internet-connected measurement pilot.
- Obtain authorized, active specialist news feeds/APIs for Natural Gas, LNG, Infrastructure and Geopolitics as well as broader Oil/Power publisher diversity.
- Validate original publisher dates for discovery leads and preserve editorial sign-off.
- Move high-volume state from Git commits to a durable database before scale.
- Build editorially verified five-minute summaries, approved newsletter editions, archives, subscriber signup and email delivery. The website *preview* has already been deployed.

**Current state: public-source RSS and discovery collection is working again, with conservative event deduplication and separate source provenance. Seven-day reliability and publication-grade coverage are not yet established. The owner has authorized gated evidence, Reviewer and preview integration through Gate 6. Gate 7 live validation remains locked; no subscriber sends, paid-service activation, guard removal, access bypass or public article-body storage.**
