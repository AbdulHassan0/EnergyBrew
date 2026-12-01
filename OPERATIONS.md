# EnergyBrew — News Collection Operations

This is an operating pilot for public-source news metadata collection, **not** a licensed news redistribution service or independently verified publisher. The repository and collector-state branch are PUBLIC, so article bodies, snippets, credentials and confidential information must never be retained.

## Current hosted workflow

- **Daily publisher RSS collector:** [Actions](https://github.com/AbdulHassan0/EnergyBrew/actions/workflows/live-collector.yml), scheduled at 04:17 / 10:17 / 16:17 / 22:17 UTC. **14 active direct RSS feeds**; verified hosted [run 46575013102](https://github.com/AbdulHassan0/EnergyBrew/actions/runs/46575013102) connected 14/14, parsed 93 fresh articles and identified 52 relevant research links. Added original maritime industry RSS from gCaptain and Baird; they improved LNG and geopolitics direct-source diversity. Natural Gas remains dominated by OilPrice; 10 fresh NGI links were observed but NGI rights do not permit blindly integrating their commercial content. This is only metadata research, not commercial publication clearance.
- **Weekly official reference collector:** [Actions](https://github.com/AbdulHassan0/EnergyBrew/actions/workflows/reference-sources.yml) polls 13 low-frequency agency, FERC, EU, PJM and ISO-NE RSS endpoints once weekly into isolated `state/reference_articles.json` with all editorial flags disabled. **First hosted validation completed successfully** in [run 46569476130](https://github.com/AbdulHassan0/EnergyBrew/actions/runs/46569476130): 13/13 connected, 26 historical reference URLs retained, zero newsletter-eligible references, isolated `collector-state/state/reference_articles.json` persistence confirmed. This proves one successful hosted run, not ongoing schedule guarantees.
- **Parked feed:** Offshore Energy RSS returned repeated HTTP 429; removed from recurring publisher requests and routine probes. No bypass or alternate-host polling.
- **Primary rolling GDELT sampler:** [Actions](https://github.com/AbdulHassan0/EnergyBrew/actions/workflows/frequent-gal.yml), scheduled at minute 6, 16, 26, 36, 46 and 56 (UTC) every hour.
- **Staggered backup sampler:** [Actions](https://github.com/AbdulHassan0/EnergyBrew/actions/workflows/hourly-discovery.yml), scheduled at minute 1, 11, 21, 31, 41 and 51 (UTC). Both use the same state-write lock. The nominal five-minute combined sampling cadence is **not guaranteed**: GitHub Actions cron may delay or skip runs. No historical articles are inferred from missed snapshots.
- **Fast-sampler architecture (November 20 update):** Both rolling GAL workflows use an independent `sample` job to perform the network request and store an immutable GitHub Actions artifact (source headlines, links, provider index metadata and actual completion time). The separate `persist` job alone holds the shared `energybrew-live-collector` writer lock. It fetches the **latest** `collector-state`, merges independently captured samples by URL and recorded run time, retains the earliest known local first-observation timestamp, runs the public-metadata guard, and commits without clobbering newly written RSS or DOC state. A delayed earlier sample cannot overwrite `gal_latest` with older evidence; repeated snapshots do not inflate sampled-window continuity. Fast jobs do **not** rebuild the research desk, reliability scorecard or source-gap analysis; the full collector continues to own those reports. Read metrics' own timestamps before interpreting recent changes.
- **Live network smoke evidence (November 20):** The internet-connected workflow `gal-pipeline-smoke.yml` successfully fetched one GAL response (3,954 raw entries, 24 high-signal leads) and ran the merge + metadata safety policy without touching shared collector state. Run `44829607585`; status at `source-evidence:state/gal_pipeline_latest.json`. **This is a single successful fetch+merge test, not evidence of reliable five-minute or 24-hour coverage.** Full end-to-end scheduled writer performance and the seven-day pilot still require live observation.
- Source-level transient RSS errors use bounded retries (one extra attempt generally; two extra for PJM). HTTP 429 is never automatically retried, and permanently invalid feeds stay marked failed. Per-source recovery and outage diagnostics are recorded in collector state.
- **GDELT DOC throttle circuit:** if DOC returns HTTP 429/503, it stops that run's remaining DOC queries and remembers an escalating cooldown: 90 minutes, 3 hours, 6 hours, then 12 hours for successive throttle episodes. A longer valid `Retry-After` header takes precedence (bounded at 24 hours). One successful DOC response clears the throttle streak. **The independent GAL rolling feed is never held in the DOC cooldown.**
- **Retry reporting:** the RSS health report distinguishes source connectivity from temporary retry attempts and successful recoveries. The retained scan history records per-run recovery events; existing historical runs without those fields remain valid, with counts assumed zero for reporting only.
- **Writer queue, November 19 fix:** The four `collector-state` writing paths (the two GAL **persist jobs**, the full live collector workflow, and the pre-cutoff RSS workflow) share a GitHub Actions concurrency group using `queue: max` and `cancel-in-progress: false`. GitHub's default concurrency would replace older pending jobs, silently discarding some polls when jobs overlap; the queue now retains up to 100 waiting runs and serializes branch writes. The read-only morning readiness workflow no longer consumes that shared lock. **This still does not guarantee punctual cron dispatch, sample coverage, or absence of backlog.** A deep queue may yield polls too late for a 15-minute rolling feed or the 06:30 cutoff. Do not count late polls as recovered earlier windows.
- **Queue telemetry:** The daily `scheduler-audit.yml` report now includes cancelled runs, queued/in-progress runs, elapsed time between GitHub workflow creation and runner start, and oldest pending age when observable. It measures dispatch-to-start waiting, not original scheduled-cron lateness. The audit uses workflow *creation* (with updated-time fallback) to avoid resetting the 24-hour baseline after normal code edits. A cron-expression change can still make historic nominal slot estimates inaccurate. If the queue approaches 100, reduce job duration/overlapping schedules or move reliable sampling to an appropriate always-on runtime rather than claiming the queue repaired lost news.
- All writes use the PUBLIC collector-state branch and pass the strict `public_collector_guard.py` metadata-only gate (including a legacy snippet migration). This is **pilot-scale state storage**, not a private or licensed feed warehouse.
- The full publishing website, automated email sender, and subscriber analytics are **not** deployed with these workflows. Nothing is auto-approved or emailed.

## Source suitability decision and rights boundaries (December 1, 2026)

The six-sector machine-readable source registry lives in
[source_catalog.py](source_catalog.py). Its daily versus weekly tiers
are not interchangeable. The read-only
[daily-source-smoke.yml](https://github.com/AbdulHassan0/EnergyBrew/actions/workflows/daily-source-smoke.yml)
is source evidence, **not a production scan**. Hosted validation
run 46569042183 measured 4/4 RSS connections and eight headline
metadata candidates. Only Power & Electricity had more than one
independent relevant publisher. The remaining five beats were reported
as gaps. The next scheduled production full RSS collection will
publish `state/sector_source_coverage_latest.json` and `.md`.

Rejected/deferred specialist candidates (not silently polled):
- World Oil's main/Haynesville/LNG RSS: parsable but zero fresh URLs
  in the hosted 24-hour source probe.
- Canary Media: two fresh RSS URLs but publisher automated syndication
  conditions require rights review before a commercial newsletter.
- BSEE legacy offshore feed: failed DNS resolution on hosted probe.
- LNG Prime, NGI, Rigzone, OGJ and other specialist reporting: must
  establish permission and useful daily volume before recurring collection.
- Offshore Energy: 429; do not repeatedly probe, work around controls,
  or count its older cached links as current.

Do not conflate a directly linked third-party story with an independent
fact check or grant of commercial reuse rights.

## Live reports

1. [Research Desk — ranked, clearly unapproved leads](https://github.com/AbdulHassan0/EnergyBrew/blob/collector-state/state/desk_latest.md)
2. [Reliability scorecard — daily volume and missing scans](https://github.com/AbdulHassan0/EnergyBrew/blob/collector-state/state/metrics_latest.md)
3. [Newsroom health — official RSS vs GDELT DOC vs GAL](https://github.com/AbdulHassan0/EnergyBrew/blob/collector-state/state/health_latest.md)
4. [Official publisher timestamped 24-hour leads](https://github.com/AbdulHassan0/EnergyBrew/blob/collector-state/state/editorial_candidates_24h.json)
5. [Regulatory notices — publication DATE only](https://github.com/AbdulHassan0/EnergyBrew/blob/collector-state/state/regulatory_watch.json)
6. [Raw global discovery research links](https://github.com/AbdulHassan0/EnergyBrew/blob/collector-state/state/research_leads_24h.json)
7. [Company/newswire claims — unverified](https://github.com/AbdulHassan0/EnergyBrew/blob/collector-state/state/releases_leads_24h.json)

## Interpreting the dashboard accurately

| Lane | What its timestamps prove | What they do NOT prove |
|---|---|---|
| Government agency RSS | Original agency-feed publication timestamp | Independent fact verification or commercial redistribution permission |
| Grid operator primary RSS (PJM) | PJM's own source-feed timestamp | Government agency status or independent journalistic reporting |
| Specialist publisher RSS | Publisher-provided RSS publication timestamp | Independently verified facts, original article rights, or commercial reuse permission |
| Federal Register | Publication calendar DATE | Intraday breaking-news time |
| GDELT DOC / GAL | Time GDELT first indexed the URL | Original publisher article publication time, truth, or a license |
| Company press release aggregator | Third-party feed's recorded time | Independent editorial reporting, named issuer, or original publisher time |

**Do not add GDELT links or press release claims directly to a sent newsletter.** Editors must check the actual linked source, date, business impact, facts and usage rights.

## Morning editorial cutoff handoff (06:30 Central)

The 06:45 editorial preparation now calls `cutoff_desk.py` against the latest saved `articles.json`, `discovery.json`, and `press_releases.json` source history. This avoids trusting a ranked desk regenerated hours earlier. Only records with a **known local first-collection timestamp at or before 06:30 Central** can enter this morning queue. Records first collected later and legacy records without a local observation clock are excluded and counted; original publisher/source timestamps must also qualify within the morning's allowable date window. GDELT index timestamps remain unverified publisher dates. This is source-evidence filtering, not editorial fact checking.

The generated `MORNING_CUTOFF_DESK.json` includes readiness blockers, source-category exclusions, and a research-only status. The older periodically generated desk remains available for broader ongoing research, but is no longer the source for compiling an edition's morning pilot. The 06:45 job may generate review material even when strict overnight availability checks block `ready_for_editor_review`; this never overrides approval and email-send controls.

## FERC source coverage gap and proven alternative — November 19, 2026

**Blocked direct page:** The FERC official newsroom at
`https://www.ferc.gov/news-events/news/news-releases-headlines` returned
**HTTP 403** when requested from an internet-connected GitHub Actions runner
on November 19 (run 44663876873). The optional parser lives in
`ferc_news.py`, but direct scheduled FERC polling has been **disabled** in
`live-collector.yml` and `precutoff-rss.yml`. The independent source probe
is now manual-only. Do not evade FERC's site access controls, mislabel the
experimental parser as connected, or claim that this important coverage gap
has been closed. Official FERC releases, including major gas infrastructure
announcements, are currently not guaranteed to be captured.

**Existing working route:** The configured Federal Register notices RSS is
an official, dated source covering many pipeline filings and regulatory
actions. Substantive notices with known local pre-cutoff collection evidence
can now enter the next morning **research** queue; form renewals and routine
paperwork are held out. Its date-only record is never converted to a
verified publisher release hour. This is a partial regulatory-coverage
improvement, **not a replacement for the blocked FERC newsroom**. Acquire
permission or an officially supported feed/API before re-enabling FERC.

**CI evidence:** The `news-logic-ci.yml` workflow now persists its own
machine-readable compile, Python test, and source-policy outcomes at
`ci-evidence:state/news_logic_latest.json` (a branch separate from both
application code and collected public news). A passing code suite does not
prove scheduled polling, source access, a seven-day pilot, or newsletter
readiness. Inspect the commit SHA and report timestamp before claiming
verification.

## Reliability thresholds and incident response

- If the primary collector's last successful scan is more than 12 hours old, open its Actions history. Inspect failing source rows and retry only after identifying the reason.
- If the latest successful GAL sample is older than **25 minutes**, or any successful-sample interval exceeds **15 minutes**, inspect the actual Actions timestamps and source run. Missed index snapshots cannot be recovered from the current rolling feed.
- Review `gal_sampled_window_24h` and `gal_sampled_window_7d` in [reliability metrics](https://github.com/AbdulHassan0/EnergyBrew/blob/collector-state/state/metrics_latest.json). These are **upper bounds** on observable time using an assumed 15-minute rolling window per successful sample, not proof of full news coverage. `unobserved_minutes_at_least` measures at least how much time the collector could not have sampled. A seven-hour gap must not be portrayed as a minor single incident.
- If GDELT DOC returns 429, honor its persistent cooldown; the independent GAL path should continue. **Do not** accelerate retries.
- If a feed says HTTP 200 but has 0 current articles, count connectivity as successful and current coverage as 0. Do not manufacture stories or change publication dates.
- If source permissions are not sufficiently clear for commercial automated polling, leave the feed off until permission is obtained. Specifically, Rigzone and Oil & Gas Journal RSS prohibit commercial use without separate rights; do not integrate them on the basis of public accessibility.
- If GitHub Actions or state persistence fails, preserve existing state, keep the run failure visible, and do not claim a healthy scan.

## Acceptance criteria for a seven-day live pilot

- Seven consecutive days of hosted observations; the report must explicitly say `seven_day_pilot_complete = true`.
- Review actual missed scheduled polls, measured GAL gaps, longest uncovered span, and 24h/seven-day potential coverage upper bounds. Apply explicit acceptance thresholds rather than claiming complete capture: any unobserved period remains disclosed, even if the pilot qualifies on a predefined coverage target.
- Record source connectivity separately from fresh relevant publisher-timestamped articles; distinguish agency, grid-operator primary, specialist-publisher, GDELT-first-seen, and press-release claims.
- Report all six separate beats: Natural Gas, LNG, Power & Electricity, Oil & Energy, Infrastructure & Investment, and Geopolitics. Keep a missing beat visibly missing rather than inventing coverage.
- Calculate URL duplicates separately from possible repeated reporting of the same real event.
- Examine false positives (school energy tips, promotional releases, tag pages, unrelated keyword collisions), false negatives and multilingual headline needs.
- Target **15–25 distinct, useful daily editorial research stories**, but **never label GDELT index-first-seen links as original publisher-timestamped stories**.
- No publication or email without manual editorial approval and licensing review.

## Sustainable hosting note

Scheduled GitHub Actions use plan-dependent private-repository minutes and artifacts quotas. A 15-minute rolling sampler may consume meaningful included runner minutes. Monitor [GitHub Actions usage and billing](https://github.com/settings/billing). If it becomes expensive or is chronically delayed, move the collector to a continuously running service and proper database; do not silently slow polling and misrepresent coverage.

State branch commits on every scan are a convenient pilot method, **not appropriate indefinitely** for high-volume research. A durable production database with backups, retained ingestion logs, access controls, and job-level alerts is the next hosting milestone.

## Next commercial news-source expansion

Specialist energy publishers (S&P Global Energy, NGI, RBN, Argus, Reuters, etc.) offer far better headline coverage than official newsrooms. However, being able to view or subscribe to an RSS feed is not a commercial right to poll or republish it. Obtain a feed/news/API license where required. Prefer metadata/original links, original summaries based on facts, and a record of usage rights and allowed retention.

**Rights-gated November 19 candidates (NOT active feeds):** S&P Global Energy publicly lists RSS subscriptions for Natural Gas, LNG, and Electric Power, but its [website terms](https://www.spglobal.com/energy/en/overview/website-app-terms-of-use) describe personal, non-commercial use. Interfax Energy's [RSS page](https://interfaxenergy.com/rss-feeds) explicitly limits the free service to individual, non-commercial use. Neither is cleared for automated commercial EnergyBrew ingestion; do not silently add the endpoints to `collector.SOURCES`. A link or working XML response is not a commercial integration license. This research did not run an internet-connected feed availability or daily-volume test.

## Workflow notifications and failure triage — November 19, 2026

**Background:** GitHub sent repeated "EnergyBrew live RSS collection: All jobs
have failed" emails during rapid development. Investigation of specific
November 19 runs (including 44532719422 and 44534002288) found failures in
new morning regression test fixtures, NOT proof that all RSS feeds were down.
The prior workflow also continued its "always" public-metadata guard despite
never restoring state, creating a misleading second SafetyError.

**Permanent separation:**

- \`news-logic-ci.yml\` runs all Python tests on collection-code/test changes,
  without hitting external news feeds, publishing metadata or claiming a live
  run. **Code test failures report under "news logic CI" only.**
- \`live-collector.yml\` runs on its four daily scheduled slots or deliberate
  manual dispatch, not each push. The live run still performs its critical RSS
  and public-source safety tests. The safety gate and state push run only
  after the earlier required steps succeed.
- \`frequent-gal.yml\`, \`hourly-discovery.yml\` and
  \`morning-news-readiness.yml\` are time- or manually triggered only, rather
  than also firing on development pushes.
- \`scheduler-audit.yml\` audits scheduling once daily rather than hourly.
  A genuine sustained missed-schedule incident may still produce a **real
  failure notification**. This is deliberate; don't suppress genuine outages.
- A failing source scan, failed public-metadata guard, or failed morning
  readiness is actionable and should remain visible in Actions.

**Proof:** First separate CI run
\`https://github.com/AbdulHassan0/EnergyBrew/actions/runs/44536947333\`
passed 211 tests. No live RSS collector was triggered by that commit.

**Still unproven:** the next scheduled RSS run must succeed on the new
configuration, and persistent hosting is not deployed. GitHub schedules
remain best effort. This workflow change cannot stop notification emails
for *historically* failed runs or control the GitHub notification preference
on the user's account.


### Source expansion verified on hosted probe — December 1, 2026

The internet-connected [RSS source-probe workflow](https://github.com/AbdulHassan0/EnergyBrew/actions/workflows/source-probe.yml)
verified **EIA What's New** (five distinct links dated within 24 hours)
and a parsable **ISO New England Newswire** RSS (ten entries, zero from
the last 24 hours). Both publishers advertise these feed endpoints.
These two feeds are now included in the news collection configuration;
ISO New England is attributed to its **grid operator**, not to an
independent journalist or government agency. USGS National News Releases
also parsed, but had no fresh links and remains a research-only candidate.

"Connected" and "publisher posted a recent article" are different metrics.
The six specialist agent outputs expose both last HTTP connection and
last publication time. This prevents a stale government feed's 200 OK
from masquerading as evidence of daily story coverage.

GDELT DOC queries now rotate **fairly between Natural Gas, LNG, Power,
Oil, Infrastructure and Geopolitics** under the existing query budget and
429 cooldown. The engine records attempts and successes per sector.
Specialists retain distinct preferred source lists and an independent
source/topic coverage status. The Infrastructure agent reviews real
pipeline, transmission and terminal-project developments even when
the general classifier chose LNG, Natural Gas or Power as the primary
sector; the editor deduplicates shared URLs before display.

**Still unresolved:** Offshore Energy News upstream HTTP 429,
intermittent PJM malformed XML, frequent inactivity of several
government sources, delayed GitHub Actions GAL sampling and lack of
authorized high-volume independent sector reporting. The changes
improve input diversity and observability; they do not establish
full 24-hour or production-level source coverage.


### Data-product quality gate (December 1, 2026)

The first real EIA What's New scan returned **5 recent links**, but
the three initially marked "relevant" were statistical publication
notifications: *Natural Gas Monthly*, *Natural Gas Annual*, and
*Petroleum Supply Monthly*. These are **not three new independent
reporting stories**. The collector now explicitly marks that source
as \`official_data_product_notification\`, excludes those records
from editorial candidate counts, and preserves them in a separate
official data-release watch for the Natural Gas/Oil specialists.
A legacy-state migration prevents those alerts from remaining
incorrectly promoted on subsequent scans. Actual supply disruptions,
regulatory actions and market news from other feeds remain eligible.

The accurate interpretation is **new direct-source activity**,
not proof of three more newsworthy editorial events. Even after adding
working feed connectivity, OilPrice still dominates independently
reported qualifying daily headlines. Further authorized specialist
news sourcing is a critical product requirement.


## December 1, 2026 — specialist source + critical-event enhancements

The hosted source-candidate probe independently measured **Data Center Dynamics
20 fresh RSS URLs in 24h** (strong potential power/data-center feed), but its
published Terms & Conditions prohibit commercial copying/distribution and
databases derived from downloaded content without prior written permission.
It stays **blocked** from commercial recurring collection. Maritime Executive's
candidate RSS parsed, but had **0 new links within the 24-hour probe window**;
it also stays research-only pending relevant volume and rights review.
**Neither publisher was added to the production daily feed pool.**

The six-agent title taxonomy is shared by the source audit and research desk.
It restores high-confidence second-sector visibility for actual physical
infrastructure and energy-market events while de-duplicating each URL/event
in the final editorial shortlist. Tests include the previously missed SPP
$22.8B transmission-plan headline, the NRC uranium enrichment decision,
Niger oil fields and UK National Grid investment. One multi-beat story does
not create two independent sources or two news events.

The daily six-category scorecard now distinguishes **independent editorial
reporting** (OilPrice, Utility Dive, Renewable Energy World) from original
**official agency statistics** (EIA) and separately measures journalistic
publisher diversity. EIA + OilPrice is one editorial publisher, not two.

### Critical original-authority watch

Because a rare NRC/FERC/grid-operator decision can still be material to the
morning issue, [official-event-watch.yml](.github/workflows/official-event-watch.yml)
now polls six high-impact original-source RSS feeds during the early Chicago
precutoff window. It does NOT run the broader weekly archive scan, does NOT
satisfy the independent newsroom coverage gate, and does NOT send email.
Its own original-source metadata and report are written to
\`state/official_event_articles.json\` and
\`state/official_events_latest.json\` in the public collector-state branch.

**Live validation:** [run 46570986864](https://github.com/AbdulHassan0/EnergyBrew/actions/runs/46570986864)
connected **6/6** original-authority feeds and retained one NRC
commercial-laser uranium enrichment plant licensing announcement for
Power & Electricity research, with date precision and agency origin.
A single successful run does not establish reliable automatic overnight
coverage.

Both morning research and unapproved editorial workflows now emit
\`OFFICIAL_AUTHORITY_REVIEW.json\` using
[official_event_handoff.py](official_event_handoff.py): the 06:30
America/Chicago cutoff is enforced on original-authority scan time,
original publication date/time and first local observation time. Records
first seen after cutoff, unknown-clock records, stale source reports and
post-cutoff scans never become hidden "on time" evidence. This review
packet is **not** added to the independent publisher story queue or
a sent newsletter. CI and one post-cutoff editorial research build passed.

**Still open:** Add more rights-cleared, genuinely high-volume independent
natural gas, LNG, infrastructure and international energy publishers.
The source gaps remain even with independent authority surveillance.

## December 1 — real headlines and 12-source collection expansion

The original four daily feeds proved too narrow. Nine potential trade feeds were
tested on a hosted runner: **seven** had current, parsable RSS (Offshore Technology,
Power Technology, pv magazine, CleanTechnica, Carbon Brief, Oil & Gas 360,
World Nuclear News); Energy Voice returned 403 and Energy Capital & Power did not
have recent links. Another five gas/LNG/pipeline endpoints were tested: only
Energy Connects had current usable daily RSS; Gas Processing & LNG and LNG Global
were malformed, Pipeline Journal was stale and Hellenic Shipping LNG returned
zero items.

After the expanded source pool went live, the first 12-feed hosted collection
found **75 fresh entries within 48h** and 57 newly stored links. The first
classification audit still missed material stories in existing RSS titles,
including Permian midstream M&A, international oil investment, solar generation,
nuclear-fuel updates and renewable investment. `tests/test_real_rss_corpus.py`
now guards recovered source-aware cases and negatives against false positives.

All direct publisher RSS inputs are research metadata; their inclusion is not
commercial syndication approval. Energy Connects syndicated links are not
counted as separate original editorial publishers without verification.
Official government/reference lanes remain isolated from newsroom diversity.

## December 1 — rigorous six-category source coverage checks

The six-section Google News RSS discovery pipeline passed its first internet-connected run: **6/6 index searches, 277 unique unverified news pointers**, all stored separately at `state/google_news.json`. Its index dates are not original publisher publication dates, and Google `publisher_hint` is not independently authenticated. Each source-specialist worker receives a *research-only* Google queue. The first LNG rerun identified direct gCaptain Cheniere RSS overlap and multiple approximate same-transaction Argentina LNG FID links; research now suppresses duplicate direct/index stories and narrowly treats rounded $50.75bn/$51bn FID as the same research event, not independent corroboration. Opposite decisions, different years/amounts and different phases remain distinct.

The strict source proof-of-readiness gate is at `news_engine_readiness.py` and its latest saved status is in `state/news_engine_readiness_latest.md` on collector-state. **10/12 technical checks passed** after the 14-feed refresh; the remaining technical blockers were 5-day morning reliability observations and independent Natural Gas newsroom diversity. No numerical headline volume can waive them. The scope stays locked to collection/processing until the user explicitly authorizes expansion; source rights, fact checking and editorial approval also remain separate gates.
