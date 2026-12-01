# EnergyBrew — binding gate report standards

Effective December 1, 2026. Gate 0 was approved with amendments. Execute gates in strict order; stop after each report. Do not start the next gate until the user replies exactly `Approved, proceed`. A failed or blocked gate must be reported honestly, not silently advanced.

## Standing requirements

- Report only actual executed test counts (passed, failed, skipped), with exact commands and exit results. Distinguish tests not run from zero failures. User-reported baseline: 647 passing tests before work; this is not a newly executed or independently verified result.
- Deployment verification is `N/A, code-only` for Gates 1–5. Gates 6–7 require fetching the actual live URL and reporting observed behavior; a commit, build or workflow alone is not deployment verification.
- Flag every double-count: duplicate stories, events, sources, and inflated metrics. Never duplicate an event to fill a category.
- Verify quantities, units, conversions, timeframes and capacity definitions against evidence; use MMcf/d or Bcf/d for gas and flag every unit or capacity assumption.
- Disclose every assumption and decision made without explicit user guidance.
- Deliver complete integrated working code, not snippets or placeholders.
- State exact technical blockers and their impact. Never claim completion that was not verified.
- Prefer tables over prose; no preamble.
- Preserve all five prohibitions in AGENTS.md.

## Mandatory report after each gate

| Report item | Required evidence |
|---|---|
| Files changed | Exact paths and scope of changes |
| Commit SHA + GitHub link | Actual commit identifiers and links; identify all gate commits |
| Tests executed (command + result) | Exact commands, exit results and actual passed, failed, skipped counts, when available |
| Integration verification | What was actually exercised and observed |
| Deployment verification | N/A, code-only for Gates 1–5; live URL fetch and observed behavior for Gates 6–7 |
| Double-counting | Identified duplicates or inflated metrics; distinguish not assessed from none found |
| Assumptions | All unstated assumptions and decisions, including capacity and unit assumptions |
| Blockers | Exact technical cause and impact, or none if established |
| Not verified | All untested or unconfirmed aspects |
| Gate decision | pass / fail / blocked, with a basis |

Stop after the report and wait for explicit approval. Never interpret a status question or general instruction as approval to release another gate.
