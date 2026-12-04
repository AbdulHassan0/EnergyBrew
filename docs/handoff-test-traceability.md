# Gate 6 — original 30 acceptance scenarios

Numbering supplied explicitly by the owner. Mappings identify actual test definitions (new names in the accompanying final test commit), not verified run outcomes. The owner reported 731 passes and one failure at f2da703; the last independently accessible completed CI log was 725 tests OK at 0982fc9. Corrective CI results are pending. All tests are offline, using fixtures or callbacks without actual delivery or model calls.

| ID | Original acceptance scenario | Test or workflow | Coverage |
|---|---|---|---|
| 1 | Incorrect figure → blocker | `test_reviewer.ReviewerTests.test_span_changed_figure_rejected` | Existing |
| 2 | Incorrect unit detected | `test_reviewer.ReviewerTests.test_span_changed_unit_rejected` | Existing |
| 3 | Incorrect direction detected | `test_reviewer.ReviewerTests.test_span_direction_reversal_rejected` | Existing |
| 4 | Unsupported claim rejected | `test_reviewer.ReviewerTests.test_handoff_qualitative_claim_reversal`; `test_handoff_each_sentence_and_cited_fact_only` | Existing |
| 5 | Stale source evidence detected | `test_reviewer.ReviewerTests.test_handoff_stale_and_unverified_dates` | Existing |
| 6 | Duplicate event detected | `test_reviewer.ReviewerTests.test_scope_and_duplicate`; `test_review_adapters.AllocationTests.test_same_event_without_explicit_group` | Existing |
| 7 | Cross-category scope violation | `test_reviewer.ReviewerTests.test_scope_and_duplicate` | Existing |
| 8 | Clean newsletter approves first pass | `test_gate6_acceptance.Gate6AcceptanceTests.test_clean_first_pass_no_revision` | New |
| 9 | Missing material output triggers targeted revision | `test_gate6_acceptance.Gate6AcceptanceTests.test_missing_material_targets_only_affected_sector` | New |
| 10 | Revision produces complete evidence-backed briefing | `test_review_adapters.RevisionTests.test_end_to_end_omission_repaired` | Existing |
| 11 | Editor reassembles revised edition | `test_gate6_acceptance.Gate6AcceptanceTests.test_missing_material_targets_only_affected_sector` | New; asserts actual assemble output |
| 12 | Reviewer confirms prior issues resolved | `test_review_adapters.RevisionTests.test_end_to_end_omission_repaired` | Existing |
| 13 | Reviewer detects newly introduced errors | `test_gate6_acceptance.Gate6AcceptanceTests.test_new_error_detected_after_revision` | New |
| 14 | Unresolved blocker after cap prevents send | `test_gate6_acceptance.Gate6AcceptanceTests.test_blocker_after_revision_cap_never_sends` | New |
| 15 | Unresolved majors follow configured publication policy | `test_gate6_acceptance.Gate6AcceptanceTests.test_major_decision_and_preview_publication_policy` | New; documents existing fixed major policy, not a configurable major-specific policy |
| 16 | Legitimately empty category passes without padding | `test_reviewer.ReviewerTests.test_clean_and_quiet`; `test_site_builder.SiteBuilderTests.test_scarce_sector_does_not_get_fabricated_headlines` | Existing |
| 17 | All-empty edition follows configured behavior | `test_reviewer.ReviewerTests.test_empty` | Existing |
| 18 | Fetch failure not quiet day | `test_reviewer.ReviewerTests.test_fetch_failure` | Existing |
| 19 | Material omitted data is omission | `test_reviewer.ReviewerTests.test_omission` | Existing |
| 20 | Missing summary or takeaway prevents readiness | `test_gate6_acceptance.Gate6AcceptanceTests.test_missing_brief_fields_not_ready_or_projectable` | New |
| 21 | Invalid source link prevents readiness | `test_gate6_acceptance.Gate6AcceptanceTests.test_invalid_links_not_ready_or_projectable` | New |
| 22 | Alternative source attribution preserved | `test_evidence_rights_resolver.ResolverTests.test_alternative_revision_and_credit_block` | Existing |
| 23 | Untrusted live summaries cannot bypass Reviewer | `test_gate6_handoff.Gate6HandoffTests.test_untrusted_desk_copy_ignored`; `test_site_builder.FrontendContractTests.test_editorial_typography_uses_readable_role_tokens` | Existing; contract updated |
| 24 | Website displays exactly final reviewed selection | `test_gate6_handoff.Gate6HandoffTests.test_exact_final_selection_and_copy`; `site-preview.yml rendered six-category stories step` | Offline projection strengthened; live browser still unverified |
| 25 | Preview and dry-run never send | `test_gate6_acceptance.Gate6AcceptanceTests.test_preview_and_dry_run_never_deliver` | New |
| 26 | Existing functionality remains intact | `test_site_builder.FrontendContractTests.test_news_reader_has_keyboard_navigation_and_working_refinements`; `entire offline discovery suite` | Regression suite pending; not an all-function proof |
| 27 | Desktop and mobile rendering pass | `site-preview.yml Capture actual desktop and mobile EnergyBrew rendering` | NEEDS BROWSER RUN; workflow exists but latest rendering not verified |
| 28 | Print output compact and correctly formatted | `test_site_builder.FrontendContractTests.test_reader_restores_compact_cards_and_print` | NEEDS BROWSER RUN; CSS contract only |
| 29 | Independent revisions execute concurrently | `test_review_adapters.RevisionTests.test_concurrent_independent_categories_and_no_unrelated_fetch` | Existing |
| 30 | Private evidence and credentials never enter public artifacts | `test_gate6_handoff.Gate6HandoffTests.test_public_projection_excludes_private_data`; `test_live_evidence_preview.LivePreviewTests.test_fixture_coverage_artifact_excludes_private_evidence_and_delivery`; `test_workflow_has_only_manual_trigger_and_status_artifact` | Existing; credential sentinel test added below |

### Remaining acceptance gaps

- 15: `review_pipeline.decision` permits nonempty editions with unresolved majors absent blockers; empty editions use `ALL_EMPTY_BEHAVIOR`. The public projection blocks non-omission majors, and human approval remains mandatory for delivery. There is **no separate configurable major-issue policy**; a requirement for such a setting remains NOT COVERED. No publication-policy change authorized here.
- 24: offline exact projection is not deployed DOM proof; the live browser check must pass, including source URLs.
- 26: full regression success must be established from a completed suite.
- 27–28: actual browser visual/print acceptance is pending.
- 30: additionally `test_gate6_acceptance.Gate6AcceptanceTests.test_public_projection_rejects_credential_sentinels` verifies rejection of credential-shaped copy and links. The status artifact only contains aggregate data.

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
