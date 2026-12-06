# EnergyBrew news-engine release gate

**BLOCKED_NEWS_ENGINE_NOT_PROVEN** — no newsletter sent; no product-phase advancement.
UTC evidence time: 2026-12-06T13:42:56.043093+00:00

| Validation | Result | Observed |
|---|---|---|
| live ingestion | PASS | {"connected": 14, "configured": 14, "expected": 14, "age_hours": 0.03, "scan_state": "healthy"} |
| seven day operating pilot | **BLOCKED** | {"good_runs": 10, "distinct_days": 7, "before_0630_CT_days": 0} |
| five day source to research handoff | **BLOCKED** | {"validated_handoffs": 0, "distinct_chicago_mornings": 0, "invalid_or_conflicting_receipts": 0} |
| sector natural gas | **BLOCKED** | {"qualified_links": 0, "distinct_editorial_outlets": 0, "distinct_independent_domains": 0, "distinct_editorial_events": 0, "possible_reposts": 0, "status": "no_recent_qua |
| sector lng | **BLOCKED** | {"qualified_links": 1, "distinct_editorial_outlets": 0, "distinct_independent_domains": 0, "distinct_editorial_events": 0, "possible_reposts": 0, "status": "agency_only_n |
| sector power and electricity | **BLOCKED** | {"qualified_links": 2, "distinct_editorial_outlets": 1, "distinct_independent_domains": 1, "distinct_editorial_events": 1, "possible_reposts": 0, "status": "single_publis |
| sector oil and energy | **BLOCKED** | {"qualified_links": 1, "distinct_editorial_outlets": 0, "distinct_independent_domains": 0, "distinct_editorial_events": 0, "possible_reposts": 0, "status": "agency_only_n |
| sector infrastructure and investment | **BLOCKED** | {"qualified_links": 0, "distinct_editorial_outlets": 0, "distinct_independent_domains": 0, "distinct_editorial_events": 0, "possible_reposts": 0, "status": "no_recent_qua |
| sector geopolitics | **BLOCKED** | {"qualified_links": 0, "distinct_editorial_outlets": 0, "distinct_independent_domains": 0, "distinct_editorial_events": 0, "possible_reposts": 0, "status": "no_recent_qua |
| coverage snapshot matches scan | PASS | {"source_scan_utc": "2026-12-06T13:40:56.796268+00:00", "coverage_utc": "2026-12-06T13:40:56.796268+00:00"} |
| independent index blindspot watch | **BLOCKED** | {"sector_queries_connected": 6, "age_hours": 14.53, "index_only": true} |
| multi source research shortlist | **BLOCKED** | {"selected": 1, "unique_urls": 1, "same_event_pairs": 0, "largest_domain_share": 1.0} |
| real headline regression tests | PASS | {"tests_run_and_passed_in_this_collector_job": true} |

## Current gaps
- seven_day_operating_pilot: New live source configuration has not passed a multi-day before-office-hours reliability pilot.
- five_day_source_to_research_handoff: Actual matched publisher-to-research morning handoffs are not yet proven across five distinct days. A collector HTTP success alone does not count.
- sector_natural_gas: Distinct direct newsroom sources and events are unproven; syndicated repeats and index-only leads do not count.
- sector_lng: Distinct direct newsroom sources and events are unproven; syndicated repeats and index-only leads do not count.
- sector_power_and_electricity: Distinct direct newsroom sources and events are unproven; syndicated repeats and index-only leads do not count.
- sector_oil_and_energy: Distinct direct newsroom sources and events are unproven; syndicated repeats and index-only leads do not count.
- sector_infrastructure_and_investment: Distinct direct newsroom sources and events are unproven; syndicated repeats and index-only leads do not count.
- sector_geopolitics: Distinct direct newsroom sources and events are unproven; syndicated repeats and index-only leads do not count.
- independent_index_blindspot_watch: Cannot establish broad secondary energy-headline discovery beyond subscribed RSS.
- multi_source_research_shortlist: Unproven source provenance, duplicate event, or dominant publisher in editorial research shortlist.

**Always require independent verification of facts, publisher rights review, editorial approval and explicit user authorization to change scope.**
Google index links cannot fill publisher-diversity requirements.
