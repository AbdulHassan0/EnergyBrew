# EnergyBrew news-engine release gate

**BLOCKED_NEWS_ENGINE_NOT_PROVEN** — no newsletter sent; no product-phase advancement.
UTC evidence time: 2026-12-01T04:18:47.769249+00:00

| Validation | Result | Observed |
|---|---|---|
| live ingestion | **BLOCKED** | {"connected": 12, "configured": 12, "expected": 14, "age_hours": 0.18, "scan_state": "healthy"} |
| seven day operating pilot | **BLOCKED** | {"good_runs": 0, "distinct_days": 0, "before_0630_CT_days": 0} |
| sector natural gas | **BLOCKED** | {"qualified_links": 2, "distinct_editorial_outlets": 1, "status": "single_publisher_dependency"} |
| sector lng | **BLOCKED** | {"qualified_links": 2, "distinct_editorial_outlets": 1, "status": "single_publisher_dependency"} |
| sector power and electricity | PASS | {"qualified_links": 28, "distinct_editorial_outlets": 8, "status": "publisher_diverse_research_only"} |
| sector oil and energy | PASS | {"qualified_links": 22, "distinct_editorial_outlets": 3, "status": "publisher_diverse_research_only"} |
| sector infrastructure and investment | PASS | {"qualified_links": 3, "distinct_editorial_outlets": 3, "status": "publisher_diverse_research_only"} |
| sector geopolitics | **BLOCKED** | {"qualified_links": 2, "distinct_editorial_outlets": 1, "status": "single_publisher_dependency"} |
| coverage snapshot matches scan | PASS | {"source_scan_utc": "2026-12-01T04:08:09.889146+00:00", "coverage_utc": "2026-12-01T04:08:09.889146+00:00"} |
| independent index blindspot watch | PASS | {"sector_queries_connected": 6, "age_hours": 0.08, "index_only": true} |
| multi source research shortlist | PASS | {"selected": 12, "unique_urls": 12, "same_event_pairs": 0, "largest_domain_share": 0.417} |
| real headline regression tests | PASS | {"tests_run_and_passed_in_this_collector_job": true} |

## Current gaps
- live_ingestion: Source HTTP connectivity, parser success or freshness not proven.
- seven_day_operating_pilot: New live source configuration has not passed a multi-day before-office-hours reliability pilot.
- sector_natural_gas: Independent direct-source coverage for this sector is unproven; index hints and agency releases do not count.
- sector_lng: Independent direct-source coverage for this sector is unproven; index hints and agency releases do not count.
- sector_geopolitics: Independent direct-source coverage for this sector is unproven; index hints and agency releases do not count.

**Always require independent verification of facts, publisher rights review, editorial approval and explicit user authorization to change scope.**
Google index links cannot fill publisher-diversity requirements.
