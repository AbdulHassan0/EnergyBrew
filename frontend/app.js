/* EnergyBrew morning edition — source-linked research, never invented reporting. */
(function () {
  "use strict";
  const LABELS = {
    "Natural Gas": "NATURAL GAS",
    "LNG": "LNG",
    "Power & Electricity": "POWER & ELECTRICITY",
    "Oil & Energy": "OIL & ENERGY",
    "Infrastructure & Investment": "INFRASTRUCTURE",
    "Geopolitics": "GEOPOLITICS"
  };
  const CATEGORIES = Object.keys(LABELS);
  const ORIGIN = {
    official_rss: { name: "Official publisher feed", date: "Publisher feed date" },
    regulatory_notice: { name: "Regulatory notice", date: "Regulatory publication date" },
    global_discovery: { name: "Global discovery lead", date: "First indexed" },
    company_announcement: { name: "Company announcement", date: "Release feed date" }
  };
  const model = { stories: [], morning: [], view: "morning", category: "All", search: "", sort: "rank", savedOnly: false, shown: 9, saved: new Set(), read: new Set(), refreshing: false, snapshot_utc: null, reviewedMorning: null };
  // Only briefs emitted by the versioned static build may appear. The live
  // collector-state URL is metadata-only and must not become a second author.
  const sourceReadBriefs = new Map();
  const BRIEF_STATUS = "source_reviewed_draft_not_approved";
  function storeBuiltBriefs(data) {
    if (!data || !Array.isArray(data.stories)) return;
    sourceReadBriefs.clear();
    for (const story of data.stories) {
      if (!story || story.brief_status !== BRIEF_STATUS ||
          story.evidence_url !== story.url ||
          !["summary", "market_takeaway", "watch"].every((key) =>
            typeof story[key] === "string" && story[key].length >= 25) ||
          !["key_signal", "signal_kind", "market_lens", "time_horizon", "event_group"]
            .every((key) => typeof story[key] === "string" && story[key].trim())) continue;
      sourceReadBriefs.set(story.url, {
        title: story.title,
        observed: story.observed_time_utc,
        summary: story.summary,
        market_takeaway: story.market_takeaway,
        watch: story.watch,
        key_signal: story.key_signal,
        signal_kind: story.signal_kind,
        market_lens: story.market_lens,
        time_horizon: story.time_horizon,
        event_group: story.event_group,
        source_review_date: story.source_review_date,
        evidence_url: story.evidence_url,
        reviewed_source_url: safeURL(story.reviewed_source_url) || story.url,
        brief_status: BRIEF_STATUS
      });
    }
  }
  function applyBuiltBrief(story) {
    // Strip all untrusted editorial fields before applying an exact packaged match.
    const clean = { ...story };
    for (const key of ["summary", "market_takeaway", "watch", "key_signal", "signal_kind",
      "market_lens", "time_horizon", "event_group", "source_review_date", "evidence_url", "reviewed_source_url", "brief_status"]) {
      delete clean[key];
    }
    const brief = sourceReadBriefs.get(story.url);
    if (!brief || brief.title !== story.title ||
        brief.observed !== story.observed_time_utc) return clean;
    return { ...clean, summary: brief.summary, market_takeaway: brief.market_takeaway,
      watch: brief.watch, key_signal: brief.key_signal, signal_kind: brief.signal_kind,
      market_lens: brief.market_lens, time_horizon: brief.time_horizon,
      event_group: brief.event_group, source_review_date: brief.source_review_date,
      evidence_url: brief.evidence_url, reviewed_source_url: brief.reviewed_source_url, brief_status: brief.brief_status };
  }

  const $ = (id) => document.getElementById(id);
  const make = (tag, klass, text) => {
    const n = document.createElement(tag);
    if (klass) n.className = klass;
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  };
  const savedKey = "energybrew.saved.v1";
  const readKey = "energybrew.read.v1";
  function safeURL(raw) {
    try {
      const url = new URL(raw);
      if (!["https:", "http:"].includes(url.protocol)) return null;
      return url.href;
    } catch (_) { return null; }
  }
  function timeText(raw, detailed) {
    const date = new Date(raw);
    if (!raw || !Number.isFinite(date.getTime())) return "Date not confirmed";
    const options = { timeZone: "UTC", month: "short", day: "numeric", year: "numeric" };
    if (detailed) Object.assign(options, { hour: "2-digit", minute: "2-digit", hour12: false });
    return new Intl.DateTimeFormat("en-US", options).format(date) + (detailed ? " UTC" : "");
  }
  function originDate(story) {
    const definition = ORIGIN[story.origin];
    const basis = story.time_basis || "";
    const label = basis.includes("unverified") || story.origin === "global_discovery" ? "Index time, not publication date" :
      story.origin === "company_announcement" ? "Release-feed date, unverified" :
      (definition ? definition.date : "Source timestamp");
    return label + " · " + timeText(story.observed_time_utc, false);
  }
  function icon(name) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "1.7");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("aria-hidden", "true");
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    const paths = {
      arrow: "M7 17 17 7M8 7h9v9",
      bookmark: "M6 4h12v16l-6-4-6 4V4Z",
      check: "m5 12 4 4L19 6"
    };
    path.setAttribute("d", paths[name] || paths.arrow);
    svg.append(path);
    return svg;
  }
  function link(story, label, klass) {
    const a = make("a", klass || "article-link", label);
    a.href = safeURL(story.url) || "#";
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    a.setAttribute("aria-label", (klass === "source-link" ? "Original reporting for " + story.title : label) + " — opens in a new tab");
    return a;
  }
  function button(story, action) {
    const isRead = model.read.has(story.id);
    const isSaved = model.saved.has(story.id);
    const isActive = action === "read" ? isRead : isSaved;
    const label = action === "read" ? (isRead ? "Read" : "Mark read") : (isSaved ? "Saved" : "Save");
    const b = make("button", action === "read" ? "read-btn" : "save-btn");
    b.append(icon(action === "read" ? "check" : "bookmark"), make("span", "", label));
    b.type = "button";
    b.setAttribute("aria-pressed", String(isActive));
    const actionLabel = action === "read"
      ? (isRead ? "Mark unread: " : "Mark read: ") : (isSaved ? "Remove saved: " : "Save: ");
    b.setAttribute("aria-label", actionLabel + story.title);
    b.dataset[action] = story.id;
    return b;
  }
  function briefingBody(story, morning = false) {
    const block = make("div", "story-brief");
    if (story.brief_status === BRIEF_STATUS &&
        story.evidence_url === story.url &&
        typeof story.summary === "string" &&
        typeof story.market_takeaway === "string" &&
        typeof story.key_signal === "string") {
      block.classList.add("is-source-read");
      const context = make("p", "story-context");
      context.append(make("span", "story-context-kind", story.signal_kind || "Reported"));
      context.append(make("span", "", story.market_lens || ""));
      context.append(make("span", "", story.time_horizon || ""));
      // The desk snapshot has a real timestamp, but a six-day-old original
      // article is background, not an overnight market development.
      const ageHours = (Date.parse(model.snapshot_utc) - Date.parse(story.observed_time_utc)) / 3600000;
      if (Number.isFinite(ageHours) && ageHours >= 72) {
        const ageDays = Math.floor(ageHours / 24);
        context.append(make("span", "story-context-age",
          "Earlier context · " + ageDays + (ageDays === 1 ? " day" : " days") + " before snapshot"));
      }
      if (!morning) block.append(context);
      block.append(make("p", "story-summary", story.summary));
      const figure = make("p", "story-key-signal");
      figure.append(make("strong", "", "Key signal"), document.createTextNode(" " + story.key_signal));
      if (!morning) block.append(figure);
      const takeaway = make("p", "story-market-take");
      takeaway.append(make("strong", "", "Market takeaway"), document.createTextNode(" " + story.market_takeaway));
      block.append(takeaway);
      const reviewed = story.source_review_date ? " · Reviewed " + story.source_review_date : "";
      if (!morning) block.append(make("span", "story-brief-status",
        "Source-read draft" + reviewed + " · Editorial review pending"));
    } else {
      block.classList.add("is-pending");
      block.append(make("p", "story-brief-pending",
        "Market brief pending source review. Open the original report for details."));
    }
    return block;
  }
  function relatedAngle(story) {
    if (!story.event_group) return null;
    const related = model.stories.find((item) =>
      item.url !== story.url &&
      item.event_group === story.event_group &&
      item.brief_status === BRIEF_STATUS &&
      safeURL(item.url));
    if (!related) return null;
    const paragraph = make("p", "story-related");
    paragraph.append(make("strong", "", "Related perspective: "));
    paragraph.append(link(related, related.title, "related-link"));
    return paragraph;
  }
  function storyActions(story) {
    const controls = make("div", "story-controls");
    const alternate = story.reviewed_source_url && story.reviewed_source_url !== story.url;
    const source = link(alternate ? {...story, url:story.reviewed_source_url} : story, alternate ? "Reviewed source" : "Original source", "source-link");
    source.append(icon("arrow"));
    controls.append(source, button(story, "read"), button(story, "save"));
    if (Array.isArray(story.needs_editor_review) && story.needs_editor_review.length) {
      controls.append(make("span", "story-flag", "Review needed"));
    }
    return controls;
  }
  function meta(story) {
    const n = make("div", "article-meta");
    n.append(make("span", "publisher-name", story.source || story.domain || "Original source"));
    n.append(make("span", "", originDate(story)));
    return n;
  }
  function featuredArticle(story) {
    const article = make("article", "featured-article" + (model.read.has(story.id) ? " is-read" : ""));
    article.append(make("div", "story-tag", (LABELS[story.category] || "ENERGY") + " · FIRST SIP"));
    const h = make("h3");
    h.append(link(story, story.title, "article-link"));
    article.append(h, briefingBody(story));
    const related = relatedAngle(story);
    if (related) article.append(related);
    article.append(meta(story), storyActions(story));
    return article;
  }
  function storyArticle(story, index, morning = false) {
    const article = make("article", "story-item" + (morning ? " is-morning" : "") + (model.read.has(story.id) ? " is-read" : ""));
    if (!morning) article.append(make("span", "story-index", String(index).padStart(2, "0")));
    const body = make("div", "story-body");
    if (!morning) body.append(make("div", "story-tag", LABELS[story.category] || "ENERGY"));
    const h = make("h3");
    h.append(link(story, story.title, "article-link"));
    body.append(h, briefingBody(story, morning));
    const related = relatedAngle(story);
    if (related && !morning) body.append(related);
    if (morning) {
      const footer = make("div", "morning-story-footer");
      footer.append(meta(story), storyActions(story));
      body.append(footer);
    } else body.append(meta(story), storyActions(story));
    article.append(body);
    return article;
  }
  const MORNING_MAX_AGE_HOURS = 48;
  function morningCut(stories) {
    // Reader time and the saved scan must BOTH be respected. An old briefing
    // cannot become "today's" news merely because its URL remains in a new
    // research shortlist, or because the visitor keeps a tab open overnight.
    const scanTime = Date.parse(model.snapshot_utc || "");
    const asOf = Math.max(Date.now(), Number.isFinite(scanTime) ? scanTime : 0);
    const selected = [];
    const usedEvents = new Set();
    const allowed = new Set(model.reviewedMorning || []);
    // Reserve a geopolitical angle before commodity categories consume shared events.
    const selectionOrder = ["Geopolitics", ...CATEGORIES.filter(c => c !== "Geopolitics")];
    for (const category of selectionOrder) {
      let count = 0;
      for (const s of stories) {
        if (count >= 3) break;
        if (!allowed.has(s.url) || s.category !== category || s.brief_status !== BRIEF_STATUS ||
            s.evidence_url !== s.url) continue;
        const observed = Date.parse(s.observed_time_utc || "");
        const ageHours = (asOf - observed) / 3600000;
        if (!Number.isFinite(ageHours) || ageHours < 0 ||
            ageHours > MORNING_MAX_AGE_HOURS) continue;
        const eventKey = s.event_group || s.url;
        if (usedEvents.has(eventKey)) continue;
        usedEvents.add(eventKey);
        selected.push(s);
        count += 1;
      }
    }
    return selected;
  }
  function estimatedReadMinutes(stories) {
    // Estimate only from displayed source-read content; not a measured reader
    // speed or a guarantee of five minutes. A 200 wpm baseline is explanatory.
    const words = stories.reduce((count, story) => {
      const text = [story.title, story.summary, story.market_takeaway,
        story.key_signal].filter((x) => typeof x === "string").join(" ").trim();
      return count + (text ? text.split(/\s+/).length : 0);
    }, 0);
    return Math.max(1, Math.ceil(words / 200));
  }
  function filtered() {
    const q = model.search.trim().toLowerCase();
    const stories = model.stories.filter((s) => {
      const tags = Array.isArray(s.coverage_themes) ? s.coverage_themes : [s.category];
      if (model.category !== "All" && !tags.includes(model.category)) return false;
      if (model.savedOnly && !model.saved.has(s.id)) return false;
      if (q && ![s.title, s.source, s.domain, s.category, s.summary || "", s.market_takeaway || "",
        s.market_lens || "", s.key_signal || "", s.time_horizon || ""].join(" ").toLowerCase().includes(q)) return false;
      return true;
    });
    if (model.sort === "recent") {
      stories.sort((a, b) => (Date.parse(b.observed_time_utc) || 0) -
        (Date.parse(a.observed_time_utc) || 0));
    } else if (model.sort === "source") {
      stories.sort((a, b) => (a.source || "").localeCompare(b.source || "") ||
        a.title.localeCompare(b.title));
    }
    return stories;
  }
  function sectorId(category) {
    return "sector-" + category.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/-$/g, "");
  }
  function renderSectorJumps() {
    const nav = $("sector-jumps");
    nav.replaceChildren();
    for (const category of CATEGORIES) {
      const count = model.stories.filter((story) => story.category === category).length;
      const selected = model.morning.filter((story) => story.category === category).length;
      const jump = make("button", "sector-jump");
      jump.type = "button";
      jump.dataset.jumpCategory = category;
      jump.append(make("span", "", category === "Power & Electricity" ? "Power" :
        category === "Infrastructure & Investment" ? "Infrastructure" : category));
      jump.append(make("span", "jump-count", selected + "/" + count));
      jump.setAttribute("aria-label", "Jump to " + category + ", " + selected +
        " in the morning brew from " + count + " research leads");
      nav.append(jump);
    }
  }
  function updateProgress() {
    const total = model.morning.length;
    const count = model.morning.filter((s) => model.read.has(s.id)).length;
    $("progress-count").textContent = count + " of " + total + " marked read";
    $("progress-track").setAttribute("aria-valuemax", String(total));
    $("progress-track").setAttribute("aria-valuenow", String(count));
    $("progress-fill").style.width = (total ? count / total * 100 : 0) + "%";
  }
  function render() {
    const morning = model.view === "morning";
    document.querySelectorAll("[data-view]").forEach((tab) => {
      const active = tab.dataset.view === model.view;
      tab.classList.toggle("is-selected", active);
      tab.setAttribute("aria-pressed", String(active));
    });
    document.querySelectorAll("[data-category]").forEach((tab) => {
      const active = tab.dataset.category === model.category;
      tab.classList.toggle("is-selected", active);
      tab.setAttribute("aria-pressed", String(active));
    });
    $("desk-tools").hidden = morning;
    $("reading-progress").hidden = !morning;
    $("open-all-stories").hidden = !morning;
    $("sector-jumps").hidden = !morning;
    $("clear-filters").hidden = model.category === "All" && !model.savedOnly && !model.search.trim() && model.sort === "rank";
    document.body.classList.toggle("reading-morning", morning);
    if (morning) renderSectorJumps();
    $("mode-caption").textContent = morning ? "Concise source-linked briefs" : "All source-linked research, including leads still awaiting a market briefing";
    $("saved-filter").textContent = "Saved (" + model.saved.size + ")";
    $("saved-filter").setAttribute("aria-pressed", String(model.savedOnly));
    const stories = morning ? model.morning : filtered();
    const covered = new Set(stories.map((s) => s.category)).size;
    $("results-label").textContent = morning
      ? stories.length + " market briefings · " + covered + "/" + CATEGORIES.length +
        " sectors covered · about " + estimatedReadMinutes(stories) + " min"
      : "Showing " + stories.length + " of " + model.stories.length + " research leads";
    $("featured").replaceChildren();
    $("stories-list").replaceChildren();
    if (!stories.length) {
      const empty = make("div", "feed-state empty-state");
      empty.append(make("h3", "", model.stories.length ? "No matches in this view." : "No research leads available."));
      empty.append(make("p", "", model.stories.length ? "Try another sector or clear your search and saved filters." : "Check the next hosted collector scan."));
      if (model.stories.length) {
        const reset = make("button", "btn btn-outline", "Clear all filters");
        reset.type = "button";
        reset.dataset.resetFilters = "true";
        empty.append(reset);
      }
      $("stories-list").append(empty);
    } else if (morning) {
      // The preview is visibly organized into the six research beats.
      // Thin sectors are explicitly marked rather than padded with noise.
      let index = 0;
      for (const category of CATEGORIES) {
        const sectorStories = stories.filter((s) => s.category === category);
        const totalInDesk = model.stories.filter((s) => s.category === category).length;
        const section = make("section", "morning-sector");
        section.dataset.sector = category;
        section.id = sectorId(category);
        const heading = make("div", "morning-sector-heading");
        const headingText = make("h3", "morning-sector-title", category);
        headingText.tabIndex = -1;
        heading.append(headingText);
        heading.append(make("span", "morning-sector-count",
          sectorStories.length + (sectorStories.length === 1 ? " headline" : " headlines") +
          (totalInDesk > sectorStories.length ? " · " + totalInDesk + " in research" : "")));
        section.append(heading);
        if (!sectorStories.length) {
          const recent = model.stories.filter(s => s.category === category &&
            Number.isFinite(Date.parse(s.observed_time_utc)) &&
            Math.max(Date.now(), Date.parse(model.snapshot_utc) || 0) - Date.parse(s.observed_time_utc) >= 0 &&
            Math.max(Date.now(), Date.parse(model.snapshot_utc) || 0) - Date.parse(s.observed_time_utc) <= MORNING_MAX_AGE_HOURS * 3600000);
          section.append(make("p", "sector-gap", recent.length
            ? "No separate reviewed brief in this edition. Recent research is available in the desk."
            : "No source-read market briefing yet. No recent eligible source-linked updates in this snapshot."));

        } else {
          for (const story of sectorStories) {
            index++;
            section.append(storyArticle(story, index, true));
          }
        }
        if (totalInDesk > sectorStories.length) {
          const explore = make("button", "sector-explore", "Explore all " + totalInDesk + " " + category + " leads →");
          explore.type = "button";
          explore.dataset.openBeat = category;
          section.append(explore);
        }
        $("stories-list").append(section);
      }
    } else {
      stories.slice(0, model.shown).forEach((story, i) => $("stories-list").append(storyArticle(story, i + 1)));
    }
    $("more").hidden = morning || stories.length <= model.shown;
    $("sort-order").value = model.sort;
    updateProgress();
  }
  function setView(next) {
    model.view = next === "desk" ? "desk" : "morning";
    model.shown = 9;
    if (history.replaceState) history.replaceState(null, "", model.view === "desk" ? "#desk" : "#edition");
    render();
  }
  function restoreFocusAfterAction(element, action, id) {
    render();
    const candidate = Array.from(document.querySelectorAll("[data-" + action + "]"))
      .find((node) => node.dataset[action] === id);
    if (candidate) candidate.focus({ preventScroll: true });
    else $("saved-filter").focus({ preventScroll: true });
  }
  function refreshMorningAge() {
    if (!model.stories.length) return;
    const current = morningCut(model.stories);
    if (current.length !== model.morning.length ||
        current.some((story, i) => story.url !== model.morning[i].url)) {
      model.morning = current;
      render();
    }
  }
  function resetFilters() {
    model.category = "All";
    model.search = "";
    model.savedOnly = false;
    model.sort = "rank";
    model.shown = 9;
    $("search").value = "";
    render();
  }
  function showToast(text) {
    const toast = $("toast");
    toast.textContent = text;
    toast.classList.add("is-visible");
    clearTimeout(showToast.timer);
    showToast.timer = setTimeout(() => toast.classList.remove("is-visible"), 2000);
  }
  function loadSet(key) {
    try {
      const list = JSON.parse(localStorage.getItem(key) || "[]");
      return Array.isArray(list) ? new Set(list.filter((v) => typeof v === "string").slice(0, 500)) : new Set();
    } catch (_) { return new Set(); }
  }
  function storeSet(key, list) {
    try { localStorage.setItem(key, JSON.stringify(Array.from(list).slice(-500))); } catch (_) {}
  }
  function collectorStatus(data) {
    const metrics = data.metrics || {};
    const official = Date.parse(metrics.latest_official_scan_utc || "");
    const discovery = Date.parse(metrics.latest_gal_sample_utc || "");
    const officialOld = !Number.isFinite(official) || Date.now() - official > 12 * 3600000;
    const discoveryOld = !Number.isFinite(discovery) || Date.now() - discovery > 35 * 60000;
    return officialOld || discoveryOld ? "Status needs review" : "Recent scan observed";
  }
  function updateIssue(data) {
    const stamp = data.generated_utc || data.build_utc;
    $("edition-date").textContent = "Snapshot · " + timeText(stamp, true);
    $("stat-selected").textContent = String(model.stories.length);
    $("stat-domains").textContent = String(Number(data.unique_domains_in_selection) || new Set(model.stories.map((s) => s.domain)).size);
    const hoursOld = (Date.now() - Date.parse(stamp || "")) / 3600000;
    $("scan-status").textContent = Number.isFinite(hoursOld) && hoursOld >= 0 && hoursOld < 12
      ? "Research updated within 12h" : "Research snapshot needs refresh";
    const age = Date.now() - Date.parse(stamp || "");
    $("snapshot-warning").hidden = !(Number.isFinite(age) && age > 24 * 3600000);
    $("snapshot-warning").textContent = "Research snapshot is over 24 hours old (" +
      timeText(stamp, true) + "). Verify timestamps at the original sources.";
  }
  // Live metadata is public research state, not an editorially approved edition.
  // Always attempt the collector-state snapshot so the app does not depend on a
  // periodic Pages rebuild to display additional six-sector research headlines.
  const LIVE_DESK_URL = "https://raw.githubusercontent.com/AbdulHassan0/EnergyBrew/collector-state/state/desk_latest.json";
  function normalizeDesk(desk) {
    if (!desk || !Array.isArray(desk.stories)) throw new Error("Invalid collector research desk");
    const mapped = desk.stories.filter((s) => s && typeof s.title === "string" &&
      CATEGORIES.includes(s.category) && safeURL(s.url)).map((s) => ({
        id: safeURL(s.url), title: s.title, url: safeURL(s.url),
        source: s.source || s.domain || "Original source",
        domain: s.domain || "", category: s.category,
        coverage_themes: Array.isArray(s.coverage_themes)
          ? s.coverage_themes.filter((x) => CATEGORIES.includes(x)) : [s.category],
        origin: s.origin, observed_time_utc: s.observed_time_utc,
        time_basis: s.time_basis, publisher_time_verified: s.publisher_time_verified === true,
        needs_editor_review: Array.isArray(s.needs_editor_review) ? s.needs_editor_review : [],
        editorial_status: "research_only_not_approved"
      }));
    return {
      generated_utc: desk.generated_utc,
      stories: mapped,
      unique_domains_in_selection: new Set(mapped.map((s) => s.domain).filter(Boolean)).size,
      metrics: {}, health: {}, status: "research_only_not_approved"
    };
  }
  async function fetchJSON(url, options = {}) {
    const response = await fetch(url, { cache: "no-store", ...options });
    if (!response.ok) throw new Error("Research data HTTP " + response.status);
    return response.json();
  }
  function snapshotTime(data) {
    const n = Date.parse((data && (data.generated_utc || data.build_utc)) || "");
    return Number.isFinite(n) ? n : 0;
  }
  // Reprocessing one saved publisher scan can change story selection WITHOUT
  // changing its legitimate collection timestamp. Compare visible metadata,
  // not only the scan clock, or a cached Pages feed hides improved research.
  function storyFingerprint(data) {
    if (!data || !Array.isArray(data.stories)) return "";
    return JSON.stringify(data.stories.map((s) => [
      s.url, s.title, s.category, s.source, s.origin, s.time_basis,
      s.summary || "", s.market_takeaway || "", s.watch || "",
      s.key_signal || "", s.signal_kind || "", s.market_lens || "", s.time_horizon || "",
      Array.isArray(s.needs_editor_review) ? s.needs_editor_review : []
    ]));
  }
  function installFeed(data, isPackaged = false) {
    if (!data || !Array.isArray(data.stories) || !data.stories.length)
      throw new Error("No research leads in source");
    // A first-party static build is the sole trusted source of brief drafts.
    if (isPackaged) {
      storeBuiltBriefs(data);
      model.reviewedMorning = Array.isArray(data.morning_review?.selected_urls) ? data.morning_review.selected_urls : [];
    }
    model.stories = data.stories.filter((s) => s && typeof s.title === "string" &&
      CATEGORIES.includes(s.category) && safeURL(s.url)).map((s) => ({
        ...applyBuiltBrief(s), id: safeURL(s.url)
      }));
    if (!model.stories.length) throw new Error("No recognized six-sector leads");
    model.snapshot_utc = data.generated_utc || null;
    model.morning = morningCut(model.stories);
    updateIssue(data);
    $("loading").hidden = true;
    $("error").hidden = true;
    render();
  }
  async function fetchFeed(manual = false) {
    if (model.refreshing) return;
    model.refreshing = true;
    const before = storyFingerprint({ stories: model.stories });
    $("refresh-feed").disabled = true;
    if (manual) {
      $("refresh-status").textContent = "Checking saved research…";
    } else {
      $("loading").hidden = false;
    }
    $("error").hidden = true;
    const build = document.querySelector('meta[name="energybrew-build"]')?.content || "initial";
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 8000);
    // Fetch the public research history in parallel but never block the
    // bundled research preview waiting on cross-origin GitHub access.
    const live = fetchJSON(LIVE_DESK_URL, { signal: controller.signal })
      .then(normalizeDesk).catch(() => null).finally(() => clearTimeout(timeout));
    let bundled = null;
    try {
      bundled = await fetchJSON("./data/feed.json?v=" + encodeURIComponent(build));
      installFeed(bundled, true);
    } catch (_) {
      const fallback = await live;
      if (fallback) {
        try { installFeed(fallback); } catch (_) { bundled = null; }
      }
      if (!$("loading").hidden) {
        $("loading").hidden = true;
        $("error").hidden = false;
        $("results-label").textContent = "RESEARCH FEED UNAVAILABLE";
      }
      $("refresh-feed").disabled = false;
      model.refreshing = false;
      if (manual) $("refresh-status").textContent = fallback
        ? "Checked saved research." : "Live source unavailable. Try again.";
      return;
    }
    // Keep the bundled preview fast; still wait for the real public collector.
    // Reprocessed same-timestamp research can replace unchanged Pages data.
    const fresh = await live;
    if (fresh) {
      const liveTime = snapshotTime(fresh);
      const bundleTime = snapshotTime(bundled);
      const newer = liveTime > bundleTime;
      const revisedSameScan = liveTime === bundleTime &&
        storyFingerprint({stories: fresh.stories.map(applyBuiltBrief)}) !== storyFingerprint(bundled);
      if (newer || revisedSameScan) {
        try { installFeed(fresh); } catch (_) { /* keep last valid snapshot */ }
      }
    }
    $("refresh-feed").disabled = false;
    model.refreshing = false;
    if (manual) {
      const changed = storyFingerprint({ stories: model.stories }) !== before;
      $("refresh-status").textContent = changed ? "Updated research loaded." :
        fresh ? "No changes to research headlines." :
        "Live source unavailable; showing the saved snapshot.";
    }
  }
  document.addEventListener("click", (event) => {
    const mobileLink = event.target.closest(".mobile-menu a");
    if (mobileLink) document.querySelector(".mobile-nav").open = false;
    const save = event.target.closest("[data-save]");
    if (save) {
      const id = save.dataset.save;
      if (model.saved.has(id)) { model.saved.delete(id); showToast("Removed from saved stories"); }
      else { model.saved.add(id); showToast("Saved for later"); }
      storeSet(savedKey, model.saved);
      restoreFocusAfterAction(save, "save", id);
      return;
    }
    const read = event.target.closest("[data-read]");
    if (read) {
      const id = read.dataset.read;
      if (model.read.has(id)) { model.read.delete(id); showToast("Marked unread"); }
      else { model.read.add(id); showToast("Marked read"); }
      storeSet(readKey, model.read);
      restoreFocusAfterAction(read, "read", id);
      return;
    }
    const reset = event.target.closest("[data-reset-filters]");
    if (reset) { resetFilters(); $("search").focus({ preventScroll: true }); return; }
    const jump = event.target.closest("[data-jump-category]");
    if (jump) {
      const target = $(sectorId(jump.dataset.jumpCategory));
      if (!target) return;
      target.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
      const heading = target.querySelector("h3");
      if (heading) heading.focus({ preventScroll: true });
      return;
    }
    const beatLink = event.target.closest("[data-open-beat]");
    if (beatLink) {
      model.category = beatLink.dataset.openBeat;
      setView("desk");
      $("desk").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
      const selected = document.querySelector('[data-view="desk"]');
      if (selected) selected.focus({ preventScroll: true });
      return;
    }
    const sector = event.target.closest("[data-category]");
    if (sector) {
      model.category = sector.dataset.category;
      model.shown = 9;
      render();
      return;
    }
    const tab = event.target.closest("[data-view]");
    if (tab) { setView(tab.dataset.view); return; }
    const morningLink = event.target.closest("[data-switch-morning]");
    if (morningLink) {
      event.preventDefault();
      setView("morning");
      $("edition").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
      return;
    }
    const full = event.target.closest("[data-switch-desk]");
    if (full) {
      event.preventDefault();
      setView("desk");
      $("desk").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    }
  });
  $("open-all-stories").addEventListener("click", () => {
    setView("desk");
    $("desk").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  });
  $("saved-filter").addEventListener("click", () => { model.savedOnly = !model.savedOnly; model.shown = 9; render(); });
  $("search").addEventListener("input", (event) => { model.search = event.target.value || ""; model.shown = 9; render(); });
  $("sort-order").addEventListener("change", (event) => {
    model.sort = ["rank", "recent", "source"].includes(event.target.value) ? event.target.value : "rank";
    model.shown = 9;
    render();
  });
  $("clear-filters").addEventListener("click", () => {
    resetFilters();
    $("search").focus({ preventScroll: true });
  });
  $("more").addEventListener("click", () => { model.shown += 9; render(); });
  $("retry").addEventListener("click", () => fetchFeed());
  $("refresh-feed").addEventListener("click", () => fetchFeed(true));
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      const menu = document.querySelector(".mobile-nav");
      if (menu && menu.open) {
        menu.open = false;
        menu.querySelector("summary").focus();
      }
    }
  });
  document.addEventListener("pointerdown", (event) => {
    const menu = document.querySelector(".mobile-nav");
    if (menu && menu.open && !menu.contains(event.target)) menu.open = false;
  });
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) refreshMorningAge();
  });
  window.addEventListener("hashchange", () => {
    if (location.hash === "#desk" && model.view !== "desk") setView("desk");
    if (location.hash === "#edition" && model.view !== "morning") setView("morning");
  });
  model.saved = loadSet(savedKey);
  model.read = loadSet(readKey);
  if (window.location.hash === "#desk") model.view = "desk";
  fetchFeed();
})();
