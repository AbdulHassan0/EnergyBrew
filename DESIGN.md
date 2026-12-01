# EnergyBrew visual system

<!-- Distinct product redesign, November 2026. Source: Impeccable craft-floor and Read-mode guidance. -->

## Design intent
A newspaper folded beside a morning coffee, not a Bloomberg terminal. The product is a newsletter readers can enjoy in five minutes. Use clear editorial hierarchy, a single compelling headline area, restraint in the reading column and a coffee-colored ritual motif.

## Visual world
- Warm oat paper \`#F7F2E9\`, cream \`#FCFAF5\`, espresso ink \`#28211C\`.
- Deep roasted coffee \`#392B25\`, burnt persimmon \`#C75B37\` for intentional emphasis.
- Faded sage \`#556D59\` as quiet secondary detail and source status.
- Serif display: Fraunces (with Georgia fallback). Sans UI: DM Sans (with Arial fallback). Avoid using display type in controls.
- Shapes: rectangular print panels, restrained 1px rules, occasional corner rounding on buttons only, no glass or generic metric cards.
- Logo: confident EnergyBrew wordmark plus one consistent authored cup SVG icon.
- Photography not required. Focus on typography, a single coffee-cup vector device and a large five-minute numeral.
- Motion: a single meaningful reading-progress fill, no entrance animation.
- Information cues: provenance as visible, precise text; no fake publication credentials.

## Surface: / (Read, with Persuade introduction)
### First viewport
Brand masthead; hero promise \`Your daily shot of energy.\`; five-minute coffee ritual artwork; one primary action to open the research edition.

### Main visitor path
1. Understand the five-minute newsletter promise.
2. Preview a small, diverse set of **unapproved** research leads.
3. Mark morning items read, save, or follow source links.
4. Switch to a deeper source-linked desk when desired.
5. Learn how editorial verification and email delivery differ from the existing preview.

### Functional vocabulary
- \`The morning brew\` = short six-link preview, not an approved published issue.
- \`Full research desk\` = ranked source-linked candidate feed with category filters and search.
- Reading progress reflects manually marked stories, not unverified analytics.
- Source links are external and explicit; origin labels show the actual date basis.

### Status and honesty
Make the preview disclaimer and exact refresh date visible. If feed loading fails, report it and provide retry. Old feed snapshots do not become falsely dated as today's edition. Newsletter email signup is visibly not available yet.

## Interaction and responsive
- Mobile-first semantic content order, desktop split hero, single-column reading on phones.
- Controls reachable with keyboard and with 44px-ish hit areas.
- Article headlines remain readable without cramped cards.
- Search/filters, publisher sorting and saved-only view remain in the full desk, while the six visible morning sections have quick-jump controls.
- Morning / Full Desk links switch the actual reading mode, not only the URL anchor; keyboard focus stays meaningful after saving and marking stories read.
- The illustrated hero remains a short brand moment on desktop. On narrow screens it yields to the first headlines instead of consuming the entire first viewport.
- Decorative duplicate sector tickers are removed in favor of actual, counted sector-jump controls (selected / total).
- A reader-triggered "Check for updates" confirms the current public collector snapshot without implying editorial approval or a fresh publisher scan.
- Respect reduced motion and never rely on color alone.

## Reader-first refinement — December 2026
- The morning feed is the destination, not a marketing afterthought: the home hero is compact and the page moves quickly into six real research sectors.
- Keep Fraunces headlines and DM Sans controls. Strong espresso/cream contrast, sparse persimmon accent, warm paper and subtle rules organize the reading experience.
- A slim sector-jump row, explicit per-sector counts and useful empty states make incomplete research coverage discoverable without padding or fake stories.
- Show source attribution and time basis at every headline. Display a clear age warning when the research snapshot exceeds 24 hours; all displayed times are UTC, not implied publication clocks.
- Full Desk exposes original research order, newest recorded source timestamps (may be index rather than publication time), publisher A–Z ordering, search, saved-only and clear filters.
- On small screens, the navigation becomes a native details/summary menu. Controls are at least roughly 44px high, and the research text reflows to one readable column without horizontal card overflow.
- Preserve focus across read/bookmark updates, persist preferences locally, retain reduced-motion support, and verify the deployed browser DOM plus desktop/mobile screenshots in GitHub Pages CI.

## Non-goals for this build
No working email capture without a real backend, no invented article summaries, no unsupported market-impact claims, no stock market charts or mock commodity prices.

## Market briefing cards — December 2026
- Read mode emphasizes the content, not a giant headline: 21px desktop / 19px mobile Fraunces title; original 15–16px DM Sans sourced summary and separate explanatory market takeaway.
- Every sourced market brief is an original short write-up, grounded in a directly read URL and tied to exact source title and publisher timestamp in `editorial/briefs.json`.
- `briefing.py` validates URLs, editorial source metadata, explicit status, and length; `site_builder.py` only attaches briefs when title, URL and original source time all match.
- Briefs remain unapproved editorial drafts, never automatic email or independently fact-checked claims. The "market takeaway" is explicitly analytical context and avoids asserting unverified prices.
- Live raw collector state never supplies invented summaries. The browser carries vetted briefs forward only for an exact URL/title/timestamp match and shows a compact pending-review message for other stories.
- Card reading order is headline → two-sentence source summary → market takeaway → watch item → source attribution/time → saved/read actions. Fallback links remain visible when source details cannot be verified.
- No scraped commercial article bodies are retained or republished; five original paraphrased briefs were prepared after reviewing their linked reports, with review dates and source evidence preserved.


## Editorial typography — verified design roles, December 2026

Read-mode typography uses two families, not a rotating set of decorative fonts.
- Fraunces 500: wordmark-display expression, primary story headlines, and major page headings only. Body and navigation never use this face.
- DM Sans 400–700: article source/date metadata, section titles, buttons, filters, counts, body paragraphs and research notices.
- Semantic `rem` scale: 12px supporting label; 14px source/date and controls; 16px ordinary reading body; 18px section title; 24–27px article headline; larger display reserved for the hero.
- Small uppercase labels are not used for article groups or essential reading metadata. Write section names in title case and count labels in plain language.
- Keep story headlines within roughly 38ch and allow the browser to break long words; use ~1.31 line height for display heads and ~1.55 for body/prose.
- The morning view omits ornamental item numbers, avoiding a competing typographic column. The full desk may preserve order numbers.
- Metadata and action text must not return to 10–11px for ordinary reading; never sacrifice mobile readability to keep all actions on one row.
- Support 200% browser zoom, text spacing overrides and keyboard focus. No publisher timestamp is represented as independently fact-checked.
- Reference research: USWDS Typography (comfortable 16px body; reading measure), WCAG 2.2 (contrast, resizing and spacing), and Nielsen Norman Group on legibility and comprehension.

## Compact top-of-page hierarchy — December 2026
The introductory hero and research masthead are complementary but not competing:
- Hero: one concise editorial brand promise, one supporting sentence, and a small 05-minute coffee mark; **no** full-height graphic panel, giant cup illustration or duplicate five-minute stamp.
- Briefing intro: "The morning brew." heading and optional one-line description on the left; exact UTC snapshot and a functioning refresh control grouped on the right.
- The manual refresh state appears in the control group, not as a floating paragraph above the headline. Empty state takes no vertical space.
- Heading scale desktop: brand statement approximately 38–51px, briefing approximately 35–43px. No forced title line breaks. Mobile automatically wraps and hides the decorative minute mark.
- Use a narrow 1px dividing rule and the paper/cream shift for section boundaries; no busy card, second badge or ornamental concentric circles.
- Keep the unapproved research disclaimer visible as a simple bordered text row; preserve verification claims and original-source links.
- Spacing: vertical blocks follow an ~8px rhythm; top sections should not reserve heights larger than their content. Actual news should remain close to the top of the viewport.

## Market usefulness and uncertainty — December 2026
- Each reviewed story has a single **key signal** directly supported by its linked original report and plainly classified as forecast, investment decision, negotiation, company plan, preliminary vote, or reported possibility.
- Group the impact by relevant commodity or transmission channel and an explicit time horizon. These identify **which market can be affected and when**, not a claim that a price move has occurred.
- Put the event's facts ahead of conditional market reasoning. "Market takeaway" is a scenario rather than trading advice or a verified price direction.
- Link related original reports about the same underlying event; do not count one OPEC negotiation twice in the five-minute morning selection. Distinct source links stay available in the Full Research Desk.
- "Watch" names a measurable milestone, policy decision or observed data release whenever the underlying source supports one.
- Missing details stay missing. The only route to a published briefing is source review, editorial approval and rights clearance.

- **Source age is not issue freshness.** Every reviewed brief is compared to the actual research snapshot time; a feed item three or more days old receives an explicit "Earlier context" cue rather than masquerading as current news. Newer research scans do not manufacture fresh publisher dates.

- Show **measured content coverage, not fictional completeness**: the morning bar counts unique source-reviewed events, the number of sectors containing an actual briefing, and an approximate reading time calculated from those visible words at 200 wpm.
- If a sourced article disappears from the latest research shortlist, its editorial overlay remains in the registry but does not appear as fresh reporting in the reader. Other sources remain separate in the full research desk.
