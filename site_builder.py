"""Build the dependency-free EnergyBrew static site from private collector state.

Only source-linked metadata is exported. No fabricated stories, source dates, or
editorial approvals are ever generated.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from reviewer import digest, validate_report
from evidence_fetch import SENSITIVE, _valid_url, private_path
from market_intelligence import headline_intelligence

CATEGORIES = ("Natural Gas", "LNG", "Power & Electricity", "Oil & Energy", "Infrastructure & Investment", "Geopolitics")
ORIGINS = ("official_rss", "regulatory_notice", "global_discovery", "company_announcement")
ASSETS = ("index.html", "styles.css", "app.js")


def read_json(path: Path, required: bool = False) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    if required:
        raise ValueError(f"Missing or invalid research JSON: {path}")
    return {}


def safe_url(raw: object) -> str | None:
    if not isinstance(raw, str):
        return None
    url = raw.strip()
    parsed = urlparse(url)
    if parsed.scheme not in ("https", "http") or not parsed.hostname or parsed.username or parsed.password:
        return None
    if SENSITIVE.search(url) or any(x in parsed.query.lower() for x in ("token=","api_key=","password=","secret=","key=","signature=")):
        return None
    return url[:2048]


def clean_text(value: object, limit: int = 200) -> str:
    text = " ".join(str(value or "").split())[:limit]
    return "" if SENSITIVE.search(text) else text


def export_story(row: object, registry: dict | None = None) -> dict | None:
    if not isinstance(row, dict):
        return None
    title = clean_text(row.get("title"), 300)
    url = safe_url(row.get("url"))
    origin = row.get("origin")
    if not title or not url or SENSITIVE.search(title) or SENSITIVE.search(url) or origin not in ORIGINS:
        return None
    category = row.get("category")
    if category == "Natural Gas & LNG":
        category = "Natural Gas"
    if category not in CATEGORIES:
        return None
    themes = row.get("coverage_themes")
    themes = [("Natural Gas" if x == "Natural Gas & LNG" else x) for x in themes if x in CATEGORIES or x == "Natural Gas & LNG"] if isinstance(themes, list) else []
    if category not in themes:
        themes.insert(0, category)
    flags = row.get("needs_editor_review")
    story = {
        "id": hashlib.sha256(url.encode("utf-8")).hexdigest()[:18],
        "title": title,
        "url": url,
        "domain": clean_text(row.get("domain"), 100),
        "source": clean_text(row.get("source") or row.get("domain"), 120),
        "category": category,
        "coverage_themes": list(dict.fromkeys(themes)),
        "origin": origin,
        "observed_time_utc": clean_text(row.get("observed_time_utc"), 50),
        "time_basis": clean_text(row.get("time_basis"), 80),
        "publisher_time_verified": bool(row.get("publisher_time_verified")) if origin == "official_rss" else False,
        "needs_editor_review": [clean_text(x, 80) for x in flags[:6]] if isinstance(flags, list) else [],
        "editorial_status": "research_only_not_approved",
        "market_intelligence": headline_intelligence(title, category),
    }
    return story


def reviewed_selection(final=None, report=None, receipt=None):
    """All-or-nothing public projection of a single private preview run."""
    empty={c:"fetch_failure" for c in CATEGORIES}
    if final is None and report is None and receipt is None:
        return [],empty,"not_reviewed",None
    if not all(isinstance(x,dict) for x in (final,report,receipt)):
        raise ValueError("Incomplete reviewed edition receipt")
    checked=validate_report(report)
    if (receipt.get("draft_sha256")!=digest(final) or
        receipt.get("review_sha256")!=digest(report) or
        receipt.get("mode")!="preview" or receipt.get("forced") is not False or
        receipt.get("sent") is not False):
        raise ValueError("Preview receipt does not match final edition and review")
    coverage=dict(checked.category_status)
    if receipt.get("decision")!="publish" or any(
        i.severity=="blocker" or (i.severity=="major" and
        i.problem!="Material fetched development omitted") for i in checked.issues):
        return [],coverage,"review_blocked",final.get("edition_date")
    rows=final.get("stories")
    if not isinstance(rows,list): raise ValueError("Invalid reviewed selection")
    public=[]; seen=set()
    for s in rows:
        url=s.get("source_url"); actual=s.get("reviewed_source_url")
        category=s.get("section"); kind=s.get("source_kind")
        fields={"title":s.get("title"),"summary":s.get("summary"),
                "market_takeaway":s.get("why_it_matters"),"source":s.get("publisher"),
                "source_date":s.get("source_date"),"source_line":s.get("source_line"),
                "observed_time_utc":s.get("observed_time_utc")}
        if (not _valid_url(url) or not _valid_url(actual) or category not in CATEGORIES or
            kind not in ("original","alternative") or (kind=="original")!=(url==actual) or
            url in seen or any(not isinstance(v,str) or not v.strip() or SENSITIVE.search(v) for v in fields.values())):
            raise ValueError("Unsafe or incomplete reviewed story")
        if kind=="alternative" and not fields["source_line"].startswith("Facts from primary source"):
            raise ValueError("Alternative must identify primary source")
        seen.add(url)
        public.append(dict(fields,id=hashlib.sha256(url.encode()).hexdigest()[:18],
            url=url,reviewed_source_url=actual,source_kind=kind,category=category,
            coverage_themes=[category],brief_status="source_reviewed_draft_not_approved",
            editorial_status="research_only_not_approved"))
    return public,coverage,"reviewed_preview",final.get("edition_date")


def build_data(desk: dict, metrics: dict | None = None, health: dict | None = None,
               briefs: dict | None = None, *, final=None, report=None, receipt=None) -> dict:
    if not isinstance(desk.get("stories"), list):
        raise ValueError("No valid research desk stories. Refusing to invent a feed.")
    stories = []
    seen = set()
    for row in desk["stories"]:
        story = export_story(row)
        if story and story["id"] not in seen:
            seen.add(story["id"])
            stories.append(story)
    metrics = metrics or {}
    health = health or {}
    counts = desk.get("selected_topic_coverage_counts") or {}
    if not isinstance(counts, dict):
        counts = {}
    reviewed, coverage, review_status, edition_date = reviewed_selection(final,report,receipt)
    morning={"selected_urls":[s["url"] for s in reviewed],"coverage":coverage,
             "publication_approved":False,"status":review_status,"edition_date":edition_date}
    return {
        "morning_review": morning,
        "reviewed_stories": reviewed,
        "status": "research_only_not_approved",
        "briefing_status": "source_read_drafts_not_approved",
        "source_grounded_brief_count": len(reviewed),
        "disclaimer": "Source-linked research leads only. Not independently verified, approved, or licensed for newsletter publication.",
        "generated_utc": clean_text(desk.get("generated_utc"), 50),
        "build_utc": datetime.now(timezone.utc).isoformat(),
        "unique_relevant_urls_7d": max(0, int(desk.get("unique_relevant_urls_7d") or len(stories))),
        "unique_domains_in_selection": len({s["domain"] for s in stories if s["domain"]}),
        "selected_topic_coverage_counts": {c:max(0,int(counts.get(c,0) or 0)) for c in CATEGORIES},
        "stories": stories,
        "metrics": {
            "status": clean_text(metrics.get("status"), 50),
            "seven_day_pilot_complete": metrics.get("seven_day_pilot_complete") is True,
            "latest_official_scan_utc": clean_text(metrics.get("latest_official_scan_utc"), 50),
            "latest_gal_sample_utc": clean_text(metrics.get("latest_gal_sample_utc"), 50),
            "warnings": [clean_text(x, 160) for x in (metrics.get("warnings") or [])[:8] if isinstance(x, str)]
        },
        "health": {
            "status": clean_text(health.get("status"), 50),
            "official_feeds_connected": max(0,int(health.get("official_feeds_connected",0) or 0)),
            "warnings": [clean_text(x, 160) for x in (health.get("warnings") or [])[:8] if isinstance(x, str)]
        }
    }


def create_site(desk: dict, metrics: dict, health: dict, assets: Path, destination: Path,
                briefs: dict | None = None, *, final=None, report=None, receipt=None) -> dict:
    payload = build_data(desk, metrics, health, briefs=briefs,final=final,report=report,receipt=receipt)
    destination.mkdir(parents=True, exist_ok=True)
    for filename in ASSETS:
        source = assets / filename
        if not source.is_file():
            raise FileNotFoundError(f"Required frontend asset is missing: {source}")
        shutil.copy2(source, destination / filename)

    # GitHub Pages caches JS/CSS separately from index.html. A query string on
    # the PAGE URL does not refresh stale ./app.js. Fingerprint the resources in
    # the generated HTML, and give feed.json a build-specific cache key too.
    page = destination / "index.html"
    html = page.read_text(encoding="utf-8")
    css_ref = './styles.css'
    js_ref = './app.js'
    if html.count(css_ref) != 1 or html.count(js_ref) != 1 or "</head>" not in html:
        raise ValueError("Missing expected frontend asset references; refusing to publish stale assets.")
    css_hash = hashlib.sha256((destination / "styles.css").read_bytes()).hexdigest()[:14]
    js_hash = hashlib.sha256((destination / "app.js").read_bytes()).hexdigest()[:14]
    feed_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:14]
    html = html.replace(css_ref, f"{css_ref}?v={css_hash}")
    html = html.replace(js_ref, f"{js_ref}?v={js_hash}")
    html = html.replace("</head>", f'<meta name="energybrew-build" content="{feed_hash}">' + chr(10) + "</head>")
    page.write_text(html, encoding="utf-8")

    data_dir = destination / "data"
    data_dir.mkdir(exist_ok=True)
    (data_dir / "feed.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    (destination / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
    (destination / ".nojekyll").write_text("", encoding="utf-8")
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--desk", type=Path, required=True)
    parser.add_argument("--metrics", type=Path, required=True)
    parser.add_argument("--health", type=Path, required=True)
    parser.add_argument("--assets", type=Path, default=Path("frontend"))
    parser.add_argument("--briefs", type=Path, help="Source-read original brief drafts; no automatic summary generation")
    parser.add_argument("--final", type=Path, help="Private reviewer final.json with matching review and decision siblings")
    parser.add_argument("--out", type=Path, default=Path("dist"))
    args = parser.parse_args(argv)
    run = private_path(args.final.parent) if args.final else None
    if args.final and args.final.name!="final.json": raise ValueError("Expected reviewer final.json")
    result = create_site(read_json(args.desk, required=True), read_json(args.metrics), read_json(args.health), args.assets, args.out,
        final=read_json(run/"final.json",True) if run else None,
        report=read_json(run/"review.json",True) if run else None,
        receipt=read_json(run/"decision.json",True) if run else None)
    print(f"Built {args.out} with {len(result['stories'])} source-linked research leads and {result['source_grounded_brief_count']} source-read briefing drafts.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
