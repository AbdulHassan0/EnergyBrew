# EnergyBrew news-engine release gate

**BLOCKED_NEWS_ENGINE_NOT_PROVEN** — no newsletter sent; no product-phase advancement.
UTC evidence time: 2026-12-01T04:29:16.773762+00:00

| Validation | Result | Observed |
|---|---|---|
| live ingestion | PASS | {"connected": 14, "configured": 14, "expected": 14, "age_hours": 0.15, "scan_state": "healthy"} |
| seven day operating pilot | **BLOCKED** | {"good_runs": 1, "distinct_days": 1, "before_0630_CT_days": 0} |
| sector natural gas | **BLOCKED** | {"qualified_links": 2, "distinct_editorial_outlets": 1, "status": "single_publisher_dependency"} |
| sector lng | PASS | {"qualified_links": 3, "distinct_editorial_outlets": 2, "status": "publisher_diverse_research_only"} |
| sector power and electricity | PASS | {"qualified_links": 28, "distinct_editorial_outlets": 8, "status": "publisher_diverse_research_only"} |
| sector oil and energy | PASS | {"qualified_links": 23, "distinct_editorial_outlets": 4, "status": "publisher_diverse_research_only"} |
| sector infrastructure and investment | PASS | {"qualified_links": 3, "distinct_editorial_outlets": 3, "status": "publisher_diverse_research_only"} |
| sector geopolitics | PASS | {"qualified_links": 3, "distinct_editorial_outlets": 2, "status": "publisher_diverse_research_only"} |
| coverage snapshot matches scan | PASS | {"source_scan_utc": "2026-12-01T04:20:31.776793+00:00", "coverage_utc": "2026-12-01T04:20:31.776793+00:00"} |
| independent index blindspot watch | PASS | {"sector_queries_connected": 6, "age_hours": 0.02, "index_only": true} |
| multi source research shortlist | PASS | {"selected": 13, "unique_urls": 13, "same_event_pairs": 0, "largest_domain_share": 0.385} |
| real headline regression tests | PASS | {"tests_run_and_passed_in_this_collector_job": true} |

## Current gaps
- seven_day_operating_pilot: New live source configuration has not passed a multi-day before-office-hours reliability pilot.
- sector_natural_gas: Independent direct-source coverage for this sector is unproven; index hints and agency releases do not count.

**Always require independent verification of facts, publisher rights review, editorial approval and explicit user authorization to change scope.**
Google index links cannot fill publisher-diversity requirements.
