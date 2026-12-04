# Gate 7 — owner-run live evidence coverage

This is a read-only evidence audit, not a newsletter send, a publish action, or an LLM test. Use main. Do not add model or email credentials for this run. The workflow explicitly blanks DRAFT_MODEL, REVIEWER_MODEL and OPENAI_API_KEY and enables ENERGYBREW_ALLOW_LIVE=1 only for this manual workflow.

## 1. Configure repository Actions secrets

Open Settings > Secrets and variables > Actions > New repository secret. The exact five secrets read by live-evidence-preview.yml are:

| Secret | Required? | Value / missing behavior |
|---|---|---|
| EVIDENCE_TERMS_BUNDLE | Required for actual registered-host evidence requests; optional for a status-only run | JSON object mapping exact registry host to base64 of original, lawfully captured UTF-8 permission-page response bytes. Missing/invalid snapshots disable affected hosts. |
| EVIDENCE_CONTACT_UA | Optional; required for SEC EDGAR | Declared organization/application user-agent with real monitored contact email. Missing contact yields omission; no EDGAR request. |
| GIE_API_KEY | Optional; required for GIE AGSI and ALSI | Your permitted GIE key. Missing key yields omission with missing_credentials and zero requests. |
| ERCOT_SUBSCRIPTION_KEY | Optional | ERCOT Data Access Portal subscription key. Both ERCOT credentials must be present. |
| ERCOT_ID_TOKEN | Optional | Valid current ERCOT portal ID token. Missing either ERCOT credential yields omission/missing_credentials, zero requests, and ERCOT unavailable; this does NOT fail the run. |

Do not commit these values, paste them into chat, attach them to an issue, or store them in collector-state. OFAC currently has no approved host grant and must stay unavailable until its rights are confirmed.

## 2. Prepare private terms snapshots

Consult editorial/evidence_sources.json for each exact host, permission_reference, clause, permitted paths and confirmation status. Confirm that the original permission page actually permits the intended use, and save the original UTF-8 response bytes privately outside the repository. Do not use a screenshot, copied clause alone, truncated page, made-up terms or a login/paywall workaround. A Tier B pending source remains inactive even if its page is supplied.

For a subset of confirmed hosts, place the original bytes in a private directory as HOST.html files, for example eia.gov.html. Generate the JSON locally (Python 3, replace the example directory):

```python
import base64
import json
from pathlib import Path

folder = Path.home() / "energybrew-private-terms"
bundle = {
    p.stem: base64.b64encode(p.read_bytes()).decode("ascii")
    for p in folder.glob("*.html")
}
encoded = json.dumps(bundle, separators=(",", ":"))
if not bundle or len(encoded.encode("utf-8")) > 48 * 1024:
    raise SystemExit("Empty bundle or over GitHub's 48 KiB per-secret limit; use a smaller host subset.")
(folder / "terms-bundle.json").write_text(encoded, encoding="utf-8")
```

Paste the contents of that private JSON into EVIDENCE_TERMS_BUNDLE via repository secret settings (do not print it). Base64 is encoding, not encryption. The import checks the registry's literal clause against the full decoded original bytes, records a SHA-256 digest and captures the timestamp in a private runner directory. Live access verifies the snapshot again. A hash confirms integrity, not legal permission. Do not edit the source response to make the check pass. If one full source page alone exceeds the secret limit, this transport cannot accept it; omit it and report the limitation rather than truncating. Use multiple separately documented owner runs if subsets are necessary; do not add their coverage percentages together.

## 3. Dispatch

1. Open https://github.com/AbdulHassan0/EnergyBrew/actions/workflows/live-evidence-preview.yml
2. Select Run workflow > main > Run workflow.
3. When completed, download the evidence-coverage-status artifact from the run page. It contains only energybrew-status.json. Send that JSON (and the run URL / head SHA) for the Gate 7 assessment. Do not send any secret values, raw terms pages, private evidence, or drafts.

The job reads public collector-state desk_latest.json, articles.json and official_event_articles.json. It does not write repository state, call any delivery function, or expose private evidence. It deletes its private review and terms directories at the end. An absent optional credential or an unavailable endpoint is a measured coverage gap, not by itself a failed workflow.

## 4. Interpret energybrew-status.json

| Field | Meaning |
|---|---|
| categories.<beat>.collected | Raw research desk leads, not all collected history or independent events. |
| eligible | Records surviving URL/category/title eligibility and URL/category deduplication. |
| approved_primary | Records with an unambiguous policy-eligible primary match; not proof the document was reachable. |
| facts | Records for which EvidenceFetcher returned bounded facts. Not an approved briefing. |
| omission_reasons | Count by reason: no_approved_primary_match, no_drafting_model, rights_policy_unavailable, robots_denied, no_facts, other access error, excluded_invalid_or_duplicate. |
| domains | Story-fetch attempt outcomes per confirmed grant: worked, robots_denied, access_error, no_facts. All-zero means not attempted, not failure/success. |
| terms_verified | Whether the private hash-verified snapshot exists for each confirmed host. False prevents registered-host live requests. |
| unique_eligible_urls / unique_urls_with_primary / unique_primary_documents / unique_urls_with_facts | Unique URL counts; a shared primary document is counted once. Unique URLs are not necessarily distinct events. |
| approved_primary_share | Unique eligible URLs with a match divided by unique eligible URLs (null if empty). Not share of all raw leads; report both denominators if needed. |
| story_requests | Per-host HTTP request attempts during story evidence retrieval, including robots requests. |
| integrations | Separate ERCOT, GIE, EDGAR and OFAC endpoint probes; status, reason, returned rows and request count. Not story-level evidence. |
| total_requests | All counted HTTP request attempts, including probes and robots requests. |
| reviewer_scores / category_status / reviewer_verdict | Deterministic final no-model review. Omissions are expected; no material lead is padded. A high score on an empty edition does not prove coverage. |
| decision | The preview uses the skip policy for an empty edition; no delivery. |
| sent / draft_model_calls / reviewer_model_calls | Must be false / 0 / 0. |

Missing ERCOT keys must be reported as **ERCOT unavailable** (status omission, reason missing_credentials, rows 0, requests 0). The same missing-key logic applies to GIE. For SEC missing contact is missing_contact. A completed workflow can legitimately report zero facts; diagnose missing terms, credentials, rights, robots, ambiguity, unsupported formats or extraction errors. Never count an endpoint returning rows as a fact-backed story or an approved domain as a source actually accessed.

Do not proceed to drafting-model testing, delivery, publication or another gate using this run.
