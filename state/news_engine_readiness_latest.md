# EnergyBrew news-engine release gate

**BLOCKED_NEWS_ENGINE_NOT_PROVEN** — no newsletter sent; no product-phase advancement.
UTC evidence time: 2026-12-17T02:33:56.289432+00:00

| Validation | Result | Observed |
|---|---|---|
| live ingestion | PASS | {"connected": 14, "configured": 14, "expected": 14, "age_hours": 0.03, "scan_state": "healthy"} |
| seven day operating pilot | **BLOCKED** | {"good_runs": 9, "distinct_days": 6, "before_0630_CT_days": 1} |
| five day source to research handoff | **BLOCKED** | {"validated_handoffs": 0, "distinct_chicago_mornings": 0, "invalid_or_conflicting_receipts": 0} |
| sector natural gas | **BLOCKED** | {"qualified_links": 2, "distinct_editorial_outlets": 1, "distinct_independent_domains": 1, "distinct_editorial_events": 1, "possible_reposts": 0, "status": "single_publis |
| sector lng | PASS | {"qualified_links": 6, "distinct_editorial_outlets": 5, "distinct_independent_domains": 5, "distinct_editorial_events": 6, "possible_reposts": 0, "status": "publisher_div |
| sector power and electricity | PASS | {"qualified_links": 24, "distinct_editorial_outlets": 10, "distinct_independent_domains": 10, "distinct_editorial_events": 24, "possible_reposts": 0, "status": "publisher |
| sector oil and energy | PASS | {"qualified_links": 18, "distinct_editorial_outlets": 5, "distinct_independent_domains": 5, "distinct_editorial_events": 17, "possible_reposts": 0, "status": "publisher_d |
| sector infrastructure and investment | **BLOCKED** | {"qualified_links": 1, "distinct_editorial_outlets": 1, "distinct_independent_domains": 1, "distinct_editorial_events": 1, "possible_reposts": 0, "status": "single_publis |
| sector geopolitics | PASS | {"qualified_links": 3, "distinct_editorial_outlets": 3, "distinct_independent_domains": 3, "distinct_editorial_events": 3, "possible_reposts": 0, "status": "publisher_div |
| coverage snapshot matches scan | PASS | {"source_scan_utc": "2026-12-17T02:32:15.661445+00:00", "coverage_utc": "2026-12-17T02:32:15.661445+00:00"} |
| independent index blindspot watch | PASS | {"sector_queries_connected": 6, "age_hours": 3.14, "index_only": true} |
| multi source research shortlist | PASS | {"selected": 15, "unique_urls": 15, "same_event_pairs": 0, "largest_domain_share": 0.267} |
| real headline regression tests | PASS | {"tests_run_and_passed_in_this_collector_job": true} |

## Current gaps
- seven_day_operating_pilot: New live source configuration has not passed a multi-day before-office-hours reliability pilot.
- five_day_source_to_research_handoff: Actual matched publisher-to-research morning handoffs are not yet proven across five distinct days. A collector HTTP success alone does not count.
- sector_natural_gas: Distinct direct newsroom sources and events are unproven; syndicated repeats and index-only leads do not count.
- sector_infrastructure_and_investment: Distinct direct newsroom sources and events are unproven; syndicated repeats and index-only leads do not count.

**Always require independent verification of facts, publisher rights review, editorial approval and explicit user authorization to change scope.**
Google index links cannot fill publisher-diversity requirements.
