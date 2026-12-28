# EnergyBrew news-engine release gate

**BLOCKED_NEWS_ENGINE_NOT_PROVEN** — no newsletter sent; no product-phase advancement.
UTC evidence time: 2026-12-28T13:24:09.688505+00:00

| Validation | Result | Observed |
|---|---|---|
| live ingestion | PASS | {"connected": 14, "configured": 14, "expected": 14, "age_hours": 0.04, "scan_state": "healthy"} |
| seven day operating pilot | PASS | {"good_runs": 20, "distinct_days": 8, "before_0630_CT_days": 5} |
| five day source to research handoff | **BLOCKED** | {"validated_handoffs": 0, "distinct_chicago_mornings": 0, "invalid_or_conflicting_receipts": 0} |
| sector natural gas | **BLOCKED** | {"qualified_links": 1, "distinct_editorial_outlets": 1, "distinct_independent_domains": 1, "distinct_editorial_events": 1, "possible_reposts": 0, "status": "single_publis |
| sector lng | PASS | {"qualified_links": 3, "distinct_editorial_outlets": 2, "distinct_independent_domains": 2, "distinct_editorial_events": 2, "possible_reposts": 0, "status": "publisher_div |
| sector power and electricity | PASS | {"qualified_links": 6, "distinct_editorial_outlets": 2, "distinct_independent_domains": 2, "distinct_editorial_events": 6, "possible_reposts": 0, "status": "publisher_div |
| sector oil and energy | PASS | {"qualified_links": 7, "distinct_editorial_outlets": 2, "distinct_independent_domains": 2, "distinct_editorial_events": 6, "possible_reposts": 0, "status": "publisher_div |
| sector infrastructure and investment | PASS | {"qualified_links": 2, "distinct_editorial_outlets": 2, "distinct_independent_domains": 2, "distinct_editorial_events": 2, "possible_reposts": 0, "status": "publisher_div |
| sector geopolitics | **BLOCKED** | {"qualified_links": 1, "distinct_editorial_outlets": 1, "distinct_independent_domains": 1, "distinct_editorial_events": 1, "possible_reposts": 0, "status": "single_publis |
| coverage snapshot matches scan | PASS | {"source_scan_utc": "2026-12-28T13:21:58.963023+00:00", "coverage_utc": "2026-12-28T13:21:58.963023+00:00"} |
| independent index blindspot watch | PASS | {"sector_queries_connected": 6, "age_hours": 10.61, "index_only": true} |
| multi source research shortlist | PASS | {"selected": 10, "unique_urls": 10, "same_event_pairs": 0, "largest_domain_share": 0.3} |
| real headline regression tests | PASS | {"tests_run_and_passed_in_this_collector_job": true} |

## Current gaps
- five_day_source_to_research_handoff: Actual matched publisher-to-research morning handoffs are not yet proven across five distinct days. A collector HTTP success alone does not count.
- sector_natural_gas: Distinct direct newsroom sources and events are unproven; syndicated repeats and index-only leads do not count.
- sector_geopolitics: Distinct direct newsroom sources and events are unproven; syndicated repeats and index-only leads do not count.

**Always require independent verification of facts, publisher rights review, editorial approval and explicit user authorization to change scope.**
Google index links cannot fill publisher-diversity requirements.
