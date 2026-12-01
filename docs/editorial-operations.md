# EnergyBrew editorial operating guide

The RSS/collector engine identifies energy news URLs and records timestamps. It does NOT retrieve or license publisher article bodies, write factual market analysis, or approve publication.

## Source review workflow

1. Open GitHub Actions > **EnergyBrew frontend preview** > most recent successful run.
2. Read the source-review priorities in the run Summary, or download the **energybrew-editorial-review-queue** artifact (queue.md and queue.json).
3. Start with sectors that have zero fresh source-read briefings. Prioritize real publisher RSS dates ahead of discovery/index-only timestamps.
4. Read the original publisher URL. Confirm the reporter/publisher, the underlying event, and exactly what each number measures. When claims are disputed or market-moving, check independent primary sources.
5. Separate forecast, proposal, request, financing, final investment decision, regulatory approval, construction, operation, physical flow, or actual demand.
6. Write an original summary (maximum 40 words / 240 characters) and a separate market takeaway (maximum 30 words / 190 characters). Use the original article for facts, attribution and figures. Identify a specific market pathway and distinguish observation from conditional analysis. The legacy watch field is retained internally, not displayed.
7. Add the draft to editorial/briefs.json with exact original URL, headline, publisher/source timestamp, market exposure, time horizon and a shared event group for overlapping reports.
8. Run the offline tests. The next website build will attach ONLY exact-matching source-reviewed drafts.

## Freshness and honesty

- The **morning edition** uses source-reviewed briefings up to 48 hours old, checked against both the source snapshot and the reader's current time. There are up to three distinct market events per sector.
- The **full research desk** retains other source links, including older or unreviewed leads.
- A provider-indexing time is not a verified publisher publication time.
- A missing sector is a real coverage gap. Never fill it with unrelated, old, or synthetic news.
- The queue reports source candidates and which markets lack recent finished analysis; it generates NO article summaries or source requests.
- Editorial source review is NOT independent fact-checking, rights clearance, permission to email, or newsletter approval.

## Editorial checklist

- [ ] Original publisher identified and full story read with appropriate access/rights
- [ ] Event date, announced quantity and status checked, with correct units
- [ ] Actual flows/consumption distinguished from future proposed capacity
- [ ] Relevant supply, demand, basis, power or freight transmission channel explicit
- [ ] Quantities and price conclusions supported; speculative impacts conditional
- [ ] Conflicting evidence and key uncertainty considered
- [ ] Independent coverage not confused with syndication of one report
- [ ] A measurable date/milestone tells the reader what to monitor
- [ ] Original source link correct, draft review date correct, no publishing approval assumed

## Intelligence-led review prioritization

The queue recomputes headline-only intelligence from each source title. Within a comparable source timestamp tier, reported outages, recoveries and incidents receive verification priority. No headline label establishes a confirmed event or price direction. Literal figures are displayed as figures to check, and each candidate carries a targeted research question. Sectors without a current briefing and without recent eligible leads are marked for source expansion; those with available leads are marked for source review. Statistical notifications and held editorial leads remain excluded.

## Non-negotiable editorial standard: bad information is worse than no information

- Never invent facts, quotes, figures, causal links, dates, counterparties, operational status, price moves or source reviews. A headline alone is not enough to write a source-read briefing.
- Read accessible original reporting or authorized primary evidence; never bypass a paywall. If evidence is inaccessible or incomplete, leave the unsupported detail out or keep the story pending. Do not infer facts from snippets.
- Paraphrase in original language; quote only brief necessary attributed excerpts within applicable permissions. Link the original. Preserve units, attribution and the difference between forecasts and measured data.
- Summary: what changed, who, where and the most material supported figure or status. Takeaway: why it matters to a specific energy market, with conditions when not observed. Avoid repeating the summary, generic filler and forced bullish/bearish calls.
- For disputed or consequential claims seek independent primary corroboration; if unavailable explicitly attribute or withhold. Review labels are not proof of factual accuracy. The validation checks structure, not truth.
