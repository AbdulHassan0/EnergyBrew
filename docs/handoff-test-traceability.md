# Handoff traceability

The original 30 numbered acceptance scenarios are not present in the supplied handoff or repository documentation. The gate ranges come from owner messages; candidate mappings below are not a certification of the original numbering. Unmapped means not verified, not necessarily absent.

| ID | Known scope | Actual test name (candidate) | Status |
|---|---|---|---|
| 1 | Gate 3: grounding (exact numbered scenario unavailable) | Not mapped to a specific test | Numbered scenario not supplied; coverage unconfirmed |
| 2 | Gate 3: grounding | Not mapped to a specific test | Numbered scenario not supplied; coverage unconfirmed |
| 3 | Gate 3: grounding | Not mapped to a specific test | Numbered scenario not supplied; coverage unconfirmed |
| 4 | Gate 3: grounding | Not mapped to a specific test | Numbered scenario not supplied; coverage unconfirmed |
| 5 | Gate 3: grounding | Not mapped to a specific test | Numbered scenario not supplied; coverage unconfirmed |
| 6 | Gate 3: grounding | Not mapped to a specific test | Numbered scenario not supplied; coverage unconfirmed |
| 7 | Gate 3: grounding | Not mapped to a specific test | Numbered scenario not supplied; coverage unconfirmed |
| 8 | Unknown | Not mapped to a specific test | Numbered scenario not supplied; coverage unconfirmed |
| 9 | Gate 5: revision/allocation | Not mapped to a specific test | Numbered scenario not supplied; coverage unconfirmed |
| 10 | Gate 5: revision/allocation | Not mapped to a specific test | Numbered scenario not supplied; coverage unconfirmed |
| 11 | Gate 5: revision/allocation | Not mapped to a specific test | Numbered scenario not supplied; coverage unconfirmed |
| 12 | Gate 5: revision/allocation | Not mapped to a specific test | Numbered scenario not supplied; coverage unconfirmed |
| 13 | Gate 5: revision/allocation | Not mapped to a specific test | Numbered scenario not supplied; coverage unconfirmed |
| 14 | Unknown | Not mapped to a specific test | Numbered scenario not supplied; coverage unconfirmed |
| 15 | Unknown | Not mapped to a specific test | Numbered scenario not supplied; coverage unconfirmed |
| 16 | Unknown | Not mapped to a specific test | Numbered scenario not supplied; coverage unconfirmed |
| 17 | Unknown | Not mapped to a specific test | Numbered scenario not supplied; coverage unconfirmed |
| 18 | Unknown | Not mapped to a specific test | Numbered scenario not supplied; coverage unconfirmed |
| 19 | Unknown | Not mapped to a specific test | Numbered scenario not supplied; coverage unconfirmed |
| 20 | Unknown | Not mapped to a specific test | Numbered scenario not supplied; coverage unconfirmed |
| 21 | Unknown | Not mapped to a specific test | Numbered scenario not supplied; coverage unconfirmed |
| 22 | Unknown | Not mapped to a specific test | Numbered scenario not supplied; coverage unconfirmed |
| 23 | Gate 6: exact reviewed projection | test_exact_final_selection_and_copy | Candidate mapping; CI pending |
| 24 | Gate 6: live-copy isolation | test_untrusted_desk_copy_ignored | Candidate mapping; CI pending |
| 25 | Gate 6: fail closed | test_mismatched_receipt_and_blocker | Candidate mapping; CI pending |
| 26 | Gate 6: preview only | test_delivery_workflows_require_owner_authorization | Candidate mapping; CI pending |
| 27 | Unknown | Not mapped to a specific test | Numbered scenario not supplied; coverage unconfirmed |
| 28 | Unknown | Not mapped to a specific test | Numbered scenario not supplied; coverage unconfirmed |
| 29 | Gate 5: integration | Not mapped to a specific test | Numbered scenario not supplied; coverage unconfirmed |
| 30 | Gate 6: private data exclusion | test_public_projection_excludes_private_data | Candidate mapping; CI pending |

## Verified test definitions by scope (not original scenario numbering)

| Scope | Existing test definitions |
|---|---|
| Grounding | `test_reviewer.py`: `test_wrong_number_and_unit`, `test_scope_and_duplicate`, `test_handoff_independent_facts_not_reviewed_copy`, `test_handoff_date_and_publisher_mismatch`, `test_handoff_stale_and_unverified_dates`, `test_handoff_qualitative_claim_reversal`, `test_handoff_missing_fact_ids`, `test_handoff_each_sentence_and_cited_fact_only`, `test_handoff_headline_only_cannot_ground_numbers`, `test_handoff_model_cannot_clear_blockers_or_coverage` |
| Revision and allocation | `test_review_adapters.py`: `test_end_to_end_omission_repaired`, `test_end_to_end_unavailable_preserves_issue`, `test_normal_run_model_attempts_zero`, `test_concurrent_independent_categories_and_no_unrelated_fetch`, `test_no_model_output_omits`, `test_opec_distinct_backfill`, `test_opec_without_backfill_honest_omission`, `test_same_event_without_explicit_group`, `test_cap_scarce_and_material_first`, `test_approval_reset_and_provenance` |

Source inspection confirms these definitions exist, not that every numbered requirement matches. The completed baseline CI passed 725 tests; new commits require a separate completed CI log. Live acceptance remains blocked until deployed rendered content is compared with the reviewed final edition.

## Allocation rules

| Rule in assemble and its helpers | Generalizable? |
|---|---|
| Positive integer cap, default 8 | Configurable editorial policy |
| Replace revised category pool; ignore editor as category | Yes |
| Only configured beats | Yes within six-beat product |
| Cluster same URL, same reviewed URL, event group or same_event; transitive merges | Heuristic; shared primary conservative, not independent corroboration |
| Explicit numeric category_fit first, shared sector taxonomy fallback | Generalizable interface; taxonomy still heuristic |
| OPEC-only keyword override removed | Yes, replaced by shared taxonomy |
| Material boolean, then finite numeric priority (missing zero) | Yes, dependent on upstream calibration |
| Aware observed time, missing/invalid zero | Yes, observed time is not publication date |
| Lexicographic URL tiebreak | Deterministic only |
| Beat order tiebreak | Product policy |
| Scarce categories first and round robin | Editorial breadth policy |
| Prefer least-used publisher after priority and before freshness | Diversity heuristic, not independent-source verification |
| Record dropped cluster members and empty-category gaps | Yes |
| Reset approval on content/metadata change | Yes |
