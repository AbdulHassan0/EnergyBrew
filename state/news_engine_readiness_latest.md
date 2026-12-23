# EnergyBrew news-engine release gate

**BLOCKED_NEWS_ENGINE_NOT_PROVEN** — no newsletter sent; no product-phase advancement.
UTC evidence time: 2026-12-23T21:57:16.366797+00:00

| Validation | Result | Observed |
|---|---|---|
| live ingestion | PASS | {"connected": 14, "configured": 14, "expected": 14, "age_hours": 0.56, "scan_state": "healthy"} |
| seven day operating pilot | **BLOCKED** | {"good_runs": 22, "distinct_days": 8, "before_0630_CT_days": 3} |
| five day source to research handoff | **BLOCKED** | {"validated_handoffs": 0, "distinct_chicago_mornings": 0, "invalid_or_conflicting_receipts": 0} |
| sector natural gas | **BLOCKED** | {"qualified_links": 0, "distinct_editorial_outlets": 0, "distinct_independent_domains": 0, "distinct_editorial_events": 0, "possible_reposts": 0, "status": "no_recent_qua |
| sector lng | PASS | {"qualified_links": 7, "distinct_editorial_outlets": 3, "distinct_independent_domains": 3, "distinct_editorial_events": 7, "possible_reposts": 0, "status": "publisher_div |
| sector power and electricity | PASS | {"qualified_links": 22, "distinct_editorial_outlets": 6, "distinct_independent_domains": 6, "distinct_editorial_events": 22, "possible_reposts": 0, "status": "publisher_d |
| sector oil and energy | PASS | {"qualified_links": 16, "distinct_editorial_outlets": 4, "distinct_independent_domains": 4, "distinct_editorial_events": 16, "possible_reposts": 0, "status": "publisher_d |
| sector infrastructure and investment | **BLOCKED** | {"qualified_links": 0, "distinct_editorial_outlets": 0, "distinct_independent_domains": 0, "distinct_editorial_events": 0, "possible_reposts": 0, "status": "no_recent_qua |
| sector geopolitics | PASS | {"qualified_links": 10, "distinct_editorial_outlets": 4, "distinct_independent_domains": 4, "distinct_editorial_events": 8, "possible_reposts": 0, "status": "publisher_di |
| coverage snapshot matches scan | PASS | {"source_scan_utc": "2026-12-23T21:23:44.531178+00:00", "coverage_utc": "2026-12-23T21:23:44.531178+00:00"} |
| independent index blindspot watch | PASS | {"sector_queries_connected": 6, "age_hours": 0.04, "index_only": true} |
| multi source research shortlist | PASS | {"selected": 16, "unique_urls": 16, "same_event_pairs": 0, "largest_domain_share": 0.312} |
| real headline regression tests | PASS | {"tests_run_and_passed_in_this_collector_job": true} |

## Current gaps
- seven_day_operating_pilot: New live source configuration has not passed a multi-day before-office-hours reliability pilot.
- five_day_source_to_research_handoff: Actual matched publisher-to-research morning handoffs are not yet proven across five distinct days. A collector HTTP success alone does not count.
- sector_natural_gas: Distinct direct newsroom sources and events are unproven; syndicated repeats and index-only leads do not count.
- sector_infrastructure_and_investment: Distinct direct newsroom sources and events are unproven; syndicated repeats and index-only leads do not count.

**Always require independent verification of facts, publisher rights review, editorial approval and explicit user authorization to change scope.**
Google index links cannot fill publisher-diversity requirements.
