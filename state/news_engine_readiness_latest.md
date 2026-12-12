# EnergyBrew news-engine release gate

**BLOCKED_NEWS_ENGINE_NOT_PROVEN** — no newsletter sent; no product-phase advancement.
UTC evidence time: 2026-12-12T03:15:42.195083+00:00

| Validation | Result | Observed |
|---|---|---|
| live ingestion | **BLOCKED** | {"connected": 14, "configured": 14, "expected": 14, "age_hours": 15.64, "scan_state": "healthy"} |
| seven day operating pilot | **BLOCKED** | {"good_runs": 11, "distinct_days": 7, "before_0630_CT_days": 1} |
| five day source to research handoff | **BLOCKED** | {"validated_handoffs": 0, "distinct_chicago_mornings": 0, "invalid_or_conflicting_receipts": 0} |
| sector natural gas | PASS | {"qualified_links": 2, "distinct_editorial_outlets": 2, "distinct_independent_domains": 2, "distinct_editorial_events": 2, "possible_reposts": 0, "status": "publisher_div |
| sector lng | **BLOCKED** | {"qualified_links": 4, "distinct_editorial_outlets": 1, "distinct_independent_domains": 1, "distinct_editorial_events": 3, "possible_reposts": 0, "status": "single_publis |
| sector power and electricity | PASS | {"qualified_links": 21, "distinct_editorial_outlets": 6, "distinct_independent_domains": 6, "distinct_editorial_events": 21, "possible_reposts": 0, "status": "publisher_d |
| sector oil and energy | PASS | {"qualified_links": 15, "distinct_editorial_outlets": 3, "distinct_independent_domains": 3, "distinct_editorial_events": 15, "possible_reposts": 0, "status": "publisher_d |
| sector infrastructure and investment | PASS | {"qualified_links": 2, "distinct_editorial_outlets": 2, "distinct_independent_domains": 2, "distinct_editorial_events": 2, "possible_reposts": 0, "status": "publisher_div |
| sector geopolitics | PASS | {"qualified_links": 3, "distinct_editorial_outlets": 3, "distinct_independent_domains": 3, "distinct_editorial_events": 3, "possible_reposts": 0, "status": "publisher_div |
| coverage snapshot matches scan | PASS | {"source_scan_utc": "2026-12-11T11:37:06.844140+00:00", "coverage_utc": "2026-12-11T11:37:06.844140+00:00"} |
| independent index blindspot watch | **BLOCKED** | {"sector_queries_connected": 6, "age_hours": 15.26, "index_only": true} |
| multi source research shortlist | PASS | {"selected": 13, "unique_urls": 13, "same_event_pairs": 0, "largest_domain_share": 0.385} |
| real headline regression tests | PASS | {"tests_run_and_passed_in_this_collector_job": true} |

## Current gaps
- live_ingestion: Source HTTP connectivity, parser success or freshness not proven.
- seven_day_operating_pilot: New live source configuration has not passed a multi-day before-office-hours reliability pilot.
- five_day_source_to_research_handoff: Actual matched publisher-to-research morning handoffs are not yet proven across five distinct days. A collector HTTP success alone does not count.
- sector_lng: Distinct direct newsroom sources and events are unproven; syndicated repeats and index-only leads do not count.
- independent_index_blindspot_watch: Cannot establish broad secondary energy-headline discovery beyond subscribed RSS.

**Always require independent verification of facts, publisher rights review, editorial approval and explicit user authorization to change scope.**
Google index links cannot fill publisher-diversity requirements.
