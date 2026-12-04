# Gate 7 — autonomous live evidence coverage

Evidence collection is read-only. A separate publication job may write only count-only status to gate7-status. No newsletter publication, email delivery or LLM access. The workflow explicitly blanks DRAFT_MODEL, REVIEWER_MODEL and OPENAI_API_KEY. No manual setup is required; all 16 secrets are optional.

## 1. Configure repository Actions secrets

Open Settings > Secrets and variables > Actions > New repository secret. The workflow reads up to 16 repository secrets (12 terms bundle slots plus four contact/API credentials):

| Secret | Required? | Value / missing behavior |
|---|---|---|
| EVIDENCE_TERMS_BUNDLE | Optional override; runtime capture is the default | First JSON object mapping exact registry host to a base64 snapshot or gz: followed by base64 of gzip-compressed original response bytes. Missing override uses runtime capture; invalid supplied override blocks its host. |
| EVIDENCE_TERMS_BUNDLE_2 through EVIDENCE_TERMS_BUNDLE_12 | Optional additional chunks | Same JSON format. Each host must occur in exactly one slot. |
| EVIDENCE_CONTACT_UA | Optional; required for SEC EDGAR | Declared organization/application user-agent with real monitored contact email. Missing contact yields unavailable; zero EDGAR endpoint requests. |
| GIE_API_KEY | Optional; required for GIE AGSI and ALSI | Your permitted GIE key. Missing key yields unavailable with missing_credentials and zero endpoint requests. |
| ERCOT_SUBSCRIPTION_KEY | Optional | ERCOT Data Access Portal subscription key. Both ERCOT credentials must be present. |
| ERCOT_ID_TOKEN | Optional | Valid current ERCOT portal ID token. Missing either ERCOT credential yields unavailable/missing_credentials, zero requests, and ERCOT unavailable; this does NOT fail the run. |

Do not commit these values, paste them into chat, attach them to an issue, or store them in collector-state. OFAC currently has no approved host grant and must stay unavailable until its rights are confirmed.

## 2. Automatic terms capture and optional overrides

The preview retrieves each confirmed registry grant's exact permission_reference over HTTPS, obeying robots rules and conservative delays. Redirects remain within the explicitly recognized registrable family of the permission reference; an explicitly listed authority such as archives.gov may serve federalregister.gov. No article rights are expanded by this process. A complete UTF-8 response up to 2,000,000 bytes must contain the exact registered clause, and the original-byte SHA-256 must verify. Missing, forbidden, off-domain, oversized, incomplete or clause-missing responses leave the host blocked with a bounded reason code. Pending grants remain inactive.

No owner-side action is necessary. To supply an optional lawfully captured override, consult editorial/evidence_sources.json and retain the original bytes outside the repository. Do not use screenshots, copied clauses, truncated pages or login/paywall workarounds.

Run `make_terms_bundle.py` (owner-supplied, owner-side helper; not included in this repository), then paste the contents of each `terms_bundle_N.json` into secret N via the repository's Actions secret settings:

- `terms_bundle_1.json` → `EVIDENCE_TERMS_BUNDLE`
- `terms_bundle_2.json` → `EVIDENCE_TERMS_BUNDLE_2`
- Continue the same mapping through `terms_bundle_12.json` → `EVIDENCE_TERMS_BUNDLE_12`.

Leave unused slots empty (remove stale secrets from earlier bundles). Each JSON file must fit GitHub's 48 KiB limit and contain complete host entries, not slices of a page. For each host the value is either legacy base64 of the original UTF-8 response bytes, or `gz:` followed by base64 of gzip-compressed original bytes. Each original response is limited to 2,000,000 bytes after decompression. The workflow merges all supplied slots before capture; duplicate hosts (even identical copies) or malformed JSON reject the bundle, while invalid individual snapshots, including bad gzip, oversize output or missing permission clauses, remain unavailable.

Base64 is encoding, not encryption. The importer decompresses before the existing literal-clause check and SHA-256 calculation, so the recorded hash covers the complete original response bytes, not compressed bytes. Live access verifies the private snapshot again. A hash confirms integrity, not legal permission. Never edit or truncate a page to make it fit or pass the clause check. If a complete host entry cannot fit one slot even after compression, omit it and report that transport limitation; this format does not split one host across slots. If more than 12 slots are needed, run separately documented subsets and do not sum their coverage percentages.

## 3. Trigger and status publication

The only workflow triggers are workflow_dispatch and a push on main touching ops/gate7-run-request.txt. The push must be a single-purpose request commit containing a UTC timestamp and its parent head SHA. Do not update this request file without explicit authorization. There is no schedule.

Read the count-only result at https://github.com/AbdulHassan0/EnergyBrew/blob/gate7-status/status/latest.json or download the evidence-coverage-status artifact (energybrew-status.json) from the workflow run. The result includes run_url and head_sha. The publication job builds a parentless Git tree containing exactly status/latest.json, using a fixed destination ref and a force-with-lease check. The collection job has contents: read; only the separate publication job has contents: write. Neither job writes main or collector-state. Private evidence and terms directories are deleted, and only validated count-only status reaches the publication job. A failed run may leave an older status in place: compare its head SHA and run URL with the requested run.

## 4. Interpret energybrew-status.json

| Field | Meaning |
|---|---|
| categories.<beat>.collected | Raw research desk leads, not all collected history or independent events. |
| eligible | Records surviving URL/category/title eligibility and URL/category deduplication. |
| approved_primary | Records with an unambiguous policy-eligible primary match; not proof the document was reachable. |
| facts | Records for which EvidenceFetcher returned bounded facts. Not an approved briefing. |
| omission_reasons | Count by reason: no_approved_primary_match, no_drafting_model, rights_policy_unavailable, robots_denied, no_facts, other access error, excluded_invalid_or_duplicate. |
| domains | Story-fetch attempt outcomes per confirmed grant: worked, robots_denied, access_error, no_facts. All-zero means not attempted, not failure/success. |
| terms_verified | Whether the current private hash-verified snapshot exists for each confirmed host. False prevents registered-host live evidence requests. |
| terms_capture | Per confirmed host: verified or blocked, exact reason, runtime/override source and terms request count. No page content or hashes published. |
| terms_requests | Total permission-page and robots requests, separate from endpoint and story requests. |
| run_url / head_sha | The exact workflow run and checked-out request commit. |
| unique_eligible_urls / unique_urls_with_primary / unique_primary_documents / unique_urls_with_facts | Unique URL counts; a shared primary document is counted once. Unique URLs are not necessarily distinct events. |
| approved_primary_share | Unique eligible URLs with a match divided by unique eligible URLs (null if empty). Not share of all raw leads; report both denominators if needed. |
| story_requests | Per-host HTTP request attempts during story evidence retrieval, including robots requests. |
| integrations | Separate ERCOT, GIE, EDGAR and OFAC endpoint probes; status, reason, returned rows and request count. Not story-level evidence. |
| total_requests | Story and integration request attempts, including their robots requests. Runtime permission-page requests are counted separately in terms_requests. |
| reviewer_scores / category_status / reviewer_verdict | Deterministic final no-model review. Omissions are expected; no material lead is padded. A high score on an empty edition does not prove coverage. |
| decision | The preview uses the skip policy for an empty edition; no delivery. |
| sent / draft_model_calls / reviewer_model_calls | Must be false / 0 / 0. |

Missing ERCOT keys must be reported as **ERCOT unavailable** (status unavailable, reason missing_credentials, rows 0, requests 0). The same missing-key logic applies to GIE. For SEC missing contact is missing_contact. Zero endpoint requests does not exclude public permission-page requests in the separate terms audit. A completed workflow can legitimately report zero facts; diagnose missing terms, credentials, rights, robots, ambiguity, unsupported formats or extraction errors. Never count an endpoint returning rows as a fact-backed story or an approved domain as a source actually accessed.

Do not proceed to drafting-model testing, delivery, publication or another gate using this run.
