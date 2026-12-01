# EnergyBrew — active development scope

## Binding user instruction (December 1, 2026)

The prior news-collection-only restriction is superseded by express user authorization. In addition to the previously permitted news engineering work, the approved Reviewer integration scope includes `review_pipeline.py`, `review_adapters.py`, `reviewer.py`, `morning_review.py`, `site_builder.py`, `newsletter.py`, `frontend/*`, workflows, and new modules `evidence_fetch.py` and `brief_writer.py`. Work must follow the approved gate order; no next gate may begin without the user's explicit `Approved, proceed` reply. Frontend and newsletter rendering changes are deferred until after the Gate 7 live preview run. Gate 1 also authorizes creation of `GATE_REPORT.md`; later gates authorize their specified tests and private-store configuration. Unrelated product work remains outside scope.

### Five binding prohibitions

1. No subscriber sends.
2. No enabling paid services.
3. No removing `public_collector_guard`.
4. No bypassing paywalls or source restrictions; Rigzone and Oil & Gas Journal remain blocked.
5. No storing article bodies in the public repository.

Permitted work: public-source discovery, feed/API vetting, live collection, resilient scheduling, safe state, rate-limit and error handling, ranking, classification, deduplication, source/date provenance, news relevance and accuracy, measured coverage, CI tests, false positives/negatives, telemetry, and operational reliability.

## Non-negotiable news engineering requirements

- The repository and collector-state branch are PUBLIC. State may include public headline/link metadata only. The public_collector_guard.py safety gate must pass before every state write. Never remove the guard to force a green job.
- Do not persist article bodies, long article excerpts, secrets, credentials, email addresses, subscriber information, private editorial material, or proprietary-source outputs.
- Respect publishers' terms, permitted API/RSS usage and rate limits. Rigzone and Oil & Gas Journal RSS state personal/non-commercial restrictions; do not connect them to the commercial news product without permission.
- GDELT first-indexed times are not publisher publication times; press release aggregator times are not verified publisher publication times; government date-only notices are not intraday timestamps.
- Keep agency RSS, grid-operator primary-source RSS, independent specialist RSS, unverified GDELT discovery, and issuer announcements separate in provenance and metrics.
- A 200 response is connectivity evidence, not daily news volume or coverage proof. Report missing scans, failures, upstream throttling, zero-item responses, and stale feed times faithfully.
- Avoid claiming 100% coverage or independent fact-checking. One article URL may have multiple known source observations. Different links about the same event should be grouped conservatively while keeping all original URLs for review.
- Preserve downstream compatibility and verify with offline tests and hosted GitHub Actions before claiming improvements. Do not hide failures.

## Acceptance priorities

1. Resolve observed GDELT sampling gaps and improve seven-day operating reliability measurement.
2. Grow distinct relevant news in six pilot beats: Natural Gas, LNG, Power & Electricity, Oil & Energy, Infrastructure & Investment, and Geopolitics (global developments with an explicit energy-market link), not just raw links.
3. Harden source failures, crawl freshness, API throttling and state consistency.
4. Improve precision/recall with adversarial headline tests, source diversity, and transparent rankings.
5. Keep user-visible reports honest about source limitations, date basis and rights.

This file guides future engineering and is not a promise of unrequested background work. Only the user's express approval can change the active scope or release a subsequent gate.

## Six independent sector research agents

EnergyBrew never limits an energy field to one news item. The six categories
Natural Gas, LNG, Power & Electricity, Oil & Energy, Infrastructure & Investment,
and Geopolitics each have a unique mandate, topic priorities, source preferences
and exclusions in agents/*.md. The independent sector_agents.py workers analyze
an identical immutable source snapshot, each producing a distinct output with
multiple materially different candidates plus a separate provenance-aware
review queue. The editor combines up to 18 qualifying research candidates
with up to four per sector, without forcing filler or fabricated coverage.

Six GitHub Actions matrix jobs are independent processes, but are NOT
six continuously running LLM agents. Current execution is deterministic,
metadata-only. Playbooks are ready for future model-assisted, authorized source
review and summary drafting; no model calls, article-body fetches, fact-check
claims, publishing or subscriber emails happen in these jobs.
