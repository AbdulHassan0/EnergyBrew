"""Explicit EnergyBrew source cadence and licensing registry.

Only DAILY_SOURCES go through the morning publisher RSS collector. Slow official
releases are useful primary-source CONTEXT, never counted as daily journalism.
A source's RSS accessibility does NOT give EnergyBrew syndication rights.
All outputs store only original article title, publisher, timestamp and URL.
"""
from __future__ import annotations

DAILY_SOURCES = (
    ("EIA Today in Energy", "https://www.eia.gov/rss/todayinenergy.xml"),
    ("OilPrice.com News", "https://oilprice.com/rss.xml"),
    ("Utility Dive News", "https://www.utilitydive.com/feeds/news/"),
    # Hosted probe 2026-12-01: 2 fresh independent URLs over last 24h.
    # This is metadata/link research ONLY, not permission to republish articles.
    ("Renewable Energy World", "https://www.renewableenergyworld.com/feed/"),
    ("Offshore Technology", "https://www.offshore-technology.com/feed/"),
    ("Power Technology", "https://www.power-technology.com/feed/"),
    ("pv magazine Global", "https://www.pv-magazine.com/feed/"),
    ("Carbon Brief", "https://www.carbonbrief.org/feed/"),
    ("CleanTechnica", "https://cleantechnica.com/feed/"),
    ("Oil & Gas 360", "https://www.oilandgas360.com/feed/"),
    ("World Nuclear News", "https://world-nuclear-news.org/rss"),
    ("Energy Connects", "https://www.energyconnects.com/feed/"),
    # Research metadata only; no reproduction of publisher article content.
    ("gCaptain Maritime", "https://gcaptain.com/feed/"),
    ("Baird Maritime", "https://www.bairdmaritime.com/feed/"),
)

# Poll only weekly in an isolated regulatory/reference state file. No article
# is promoted to an edition by simply existing in REFERENCE_SOURCES.
REFERENCE_SOURCES = (
    ("EIA What's New", "https://www.eia.gov/about/new/WNtest3.php"),
    ("EIA Press Releases", "https://www.eia.gov/rss/press_rss.xml"),
    ("EIA Congressional Testimony", "https://www.eia.gov/rss/testimony.xml"),
    ("EIA Presentations", "https://www.eia.gov/rss/presentations.xml"),
    ("DOE Energy News", "https://www.energy.gov/rss/energygov/2193718"),
    ("DOE Grid Deployment", "https://www.energy.gov/rss/oe/4819948"),
    ("US NRC Nuclear News", "https://www.nrc.gov/public-involve/rss?feed=news"),
    ("DOE Hydrocarbons Releases", "https://www.energy.gov/rss/hgeo/2282977"),
    ("DOE Hydrocarbons Blog", "https://www.energy.gov/rss/hgeo/2283029"),
    ("European Commission DG Energy", "https://energy.ec.europa.eu/node/2/rss_en"),
    ("Federal Register notices", "https://www.federalregister.gov/api/v1/documents.rss?conditions%5Bagencies%5D%5B%5D=federal-energy-regulatory-commission"),
    ("PJM Inside Lines", "https://insidelines.pjm.com/feed/"),
    ("ISO New England Newswire", "https://isonewswire.com/feed/"),
)

# Critical original-authority decisions can be infrequent yet market-moving.
# These are NOT independent journalism and NEVER satisfy publisher diversity.
# This fast watch keeps six high-impact original sources visible between
# weekly historical/reference scans without treating every RSS item as news.
CRITICAL_OFFICIAL_EVENT_SOURCES = (
    ("US NRC Nuclear News", "https://www.nrc.gov/public-involve/rss?feed=news"),
    ("DOE Energy News", "https://www.energy.gov/rss/energygov/2193718"),
    ("European Commission DG Energy", "https://energy.ec.europa.eu/node/2/rss_en"),
    ("Federal Register notices", "https://www.federalregister.gov/api/v1/documents.rss?conditions%5Bagencies%5D%5B%5D=federal-energy-regulatory-commission"),
    ("PJM Inside Lines", "https://insidelines.pjm.com/feed/"),
    ("ISO New England Newswire", "https://isonewswire.com/feed/"),
)

PARKED_SOURCES = {
    "Offshore Energy News": {
        "url": "https://www.offshore-energy.biz/feed",
        "reason": "Repeated upstream HTTP 429; 12 consecutive failures. No automated retry or alternate-host bypass.",
        "resumption": "Review written provider permission / observed expiration before restoring direct polling",
    },
}

# Discovery only; none is on an automatic collection schedule.
SOURCE_CANDIDATES = {
    "World Oil Latest News": {
        "url": "https://www.worldoil.com/rss?feed=news",
        "beats": ["Natural Gas", "LNG", "Oil & Energy", "Geopolitics"],
        "reason": "Hosted probe parsed RSS but observed zero fresh links; publisher rights review pending",
    },
    "World Oil Haynesville": {
        "url": "https://www.worldoil.com/rss?feed=topic:haynesville",
        "beats": ["Natural Gas"],
        "reason": "Zero fresh links at hosted probe; metadata syndication clearance not established",
    },
    "World Oil LNG": {
        "url": "https://www.worldoil.com/rss?feed=topic:lng",
        "beats": ["LNG"],
        "reason": "Zero fresh links at hosted probe; rights review pending",
    },
    "Canary Media": {
        "url": "https://www.canarymedia.com/rss.rss",
        "beats": ["Power & Electricity", "Infrastructure & Investment", "LNG"],
        "reason": "Two fresh links on probe; automated syndication of Canary stories is restricted. Do not auto-publish.",
    },
    "BSEE Offshore News": {
        "url": "https://bsee_prod.opengov.ibmcloud.com/feed/news-items/rss.xml",
        "beats": ["Oil & Energy", "Infrastructure & Investment"],
        "reason": "Original government URL unreachable on hosted probe",
    },

    "Data Center Dynamics": {
        "url": "https://www.datacenterdynamics.com/rss/",
        "beats": ["Power & Electricity", "Infrastructure & Investment"],
        "reason": "Hosted RSS probe: 20 recent URLs / 24h (Dec 1, 2026), but DCD website terms forbid commercial copying/distribution and downloaded-material databases without prior written permission. Remains blocked pending permission.",
    },
    "The Maritime Executive": {
        "url": "https://www.maritime-executive.com/articles.rss",
        "beats": ["LNG", "Oil & Energy", "Geopolitics"],
        "reason": "Hosted RSS probe parsed 68 feed items, but zero links dated within last 24h on Dec 1, 2026. No demonstrated current daily suitability; energy-only relevance and rights also unresolved.",
    },
    "Energy Intelligence": {
        "url": "https://www.energyintel.com/rss-feed",
        "beats": ["Natural Gas", "LNG", "Oil & Energy", "Power & Electricity", "Geopolitics"],
        "reason": "Dedicated energy publisher; subscriptions and permitted reuse require review, not automatic publishing",
    },
    "Oil & Gas IQ": {
        "url": "https://www.oilandgasiq.com/rss-feeds",
        "beats": ["Natural Gas", "LNG", "Infrastructure & Investment", "Oil & Energy"],
        "reason": "Publisher explicitly limits RSS to non-commercial use; license required for commercial newsletter",
    },
    "LNG Prime": {
        "url": "https://lngprime.com/feed/",
        "beats": ["LNG"],
        "reason": "Blocked for direct automated collection pending permission",
    },
    "Natural Gas Intelligence": {
        "url": "https://www.naturalgasintel.com/feed/",
        "beats": ["Natural Gas", "LNG"],
        "reason": "Live hosted probe: 10 fresh RSS links/24h. NGI site restricts automated extraction/redistribution of content and has contractual licensing; DO NOT enable recurring commercial use without written permission",
    },
    "EnergyNow.com": {
        "url": "https://energynow.com/news/",
        "beats": ["Natural Gas", "LNG", "Oil & Energy", "Infrastructure & Investment", "Geopolitics"],
        "reason": "Google index hints frequently point to EnergyNow-branded news/press releases; independent original newsroom reporting cannot be assumed, and US/Canadian syndication/automated republication rights require written confirmation. No verified direct daily RSS feed. Candidate only.",
    },
    "Hart Energy": {
        "url": "https://www.hartenergy.com/",
        "beats": ["Natural Gas", "LNG", "Oil & Energy", "Infrastructure & Investment"],
        "reason": "Independent trade publisher of gas, LNG, shale and midstream reporting with paid subscriber content. Current public RSS endpoint, 24h publication volume and commercial indexing/reuse permission NOT verified. Candidate research only.",
    },
    "Pipeline & Gas Journal": {
        "url": "https://www.pgjonline.com/news",
        "beats": ["Natural Gas", "LNG", "Infrastructure & Investment", "Oil & Energy"],
        "reason": "Official site carries dated daily midstream, gas-pipeline and LNG project news, including Nov 30 2026. HTML news page only; no verified original RSS endpoint or commercial syndication permission. Candidate research only, never automated scrape.",
    },
    "Gas Processing & LNG": {
        "url": "https://www.gasprocessingnews.com/news/",
        "beats": ["Natural Gas", "LNG", "Infrastructure & Investment"],
        "reason": "Official industry news desk carries daily gas-processing and LNG developments. No verified daily RSS endpoint and no commercial collection/retention/republication clearance. Candidate source research only, not active.",
    },
    "Natural Gas World": {
        "url": "https://www.naturalgasworld.com/news",
        "beats": ["Natural Gas", "LNG", "Geopolitics"],
        "reason": "Publisher terms restrict spidering, systematic storage and RSS to personal viewing. Limited summaries have separate attribution and daily-count conditions, not general commercial permission. Rights review needed; DO NOT automatically ingest or redistribute.",
    },
    "S&P Global Energy Natural Gas": {
        "url": "https://www.spglobal.com/content/spglobal/energy/us/en/rss/natural-gas.xml",
        "beats": ["Natural Gas"],
        "reason": "Official publisher RSS listing exposes a Natural Gas feed, but current hosted publication frequency, commercial retention/reuse permissions and syndicated-article origins are unverified. Candidate only; not an active collector.",
    },
    "S&P Global Energy LNG": {
        "url": "https://www.spglobal.com/content/spglobal/energy/us/en/rss/lng.xml",
        "beats": ["LNG"],
        "reason": "Official publisher RSS listing exposes a separate LNG feed; no licensed downstream republication, original-publication clock or fresh-hosted-probe evidence yet. Candidate only.",
    },
    "Interfax Energy Gas": {
        "url": "http://interfaxenergy.com/energy/natural-gas-news-analysis/supply-demand/feed/",
        "beats": ["Natural Gas", "LNG"],
        "reason": "Publisher explicitly offers its RSS only for individual non-commercial use. Commercial EnergyBrew collection/redistribution is BLOCKED without prior permission; archived page is not freshness evidence.",
    },
}

SECTOR_SOURCE_PLAN = {
    "Natural Gas": ("OilPrice.com News", "EIA Today in Energy", "Offshore Technology", "Oil & Gas 360", "Energy Connects"),
    "LNG": ("OilPrice.com News", "Offshore Technology", "Oil & Gas 360", "Energy Connects", "gCaptain Maritime", "Baird Maritime"),
    "Power & Electricity": ("Utility Dive News", "Renewable Energy World", "Power Technology", "pv magazine Global", "World Nuclear News", "CleanTechnica", "Carbon Brief", "OilPrice.com News", "Energy Connects"),
    "Oil & Energy": ("OilPrice.com News", "EIA Today in Energy", "Offshore Technology", "Oil & Gas 360", "Energy Connects", "gCaptain Maritime", "Baird Maritime"),
    "Infrastructure & Investment": ("Utility Dive News", "Renewable Energy World", "Offshore Technology", "Power Technology", "pv magazine Global", "World Nuclear News", "Oil & Gas 360", "Energy Connects", "gCaptain Maritime", "Baird Maritime"),
    "Geopolitics": ("OilPrice.com News", "Offshore Technology", "Oil & Gas 360", "Carbon Brief", "Energy Connects", "gCaptain Maritime", "Baird Maritime"),
}
# Original editorial reporting != a government statistical/agency publication.
# EIA Today in Energy remains useful, but cannot satisfy a second independent
# newsroom requirement alongside OilPrice.com. Energy Connects also links to
# syndicated reporting from other newsrooms, so it is NOT a separate verified
# editorial publisher until source-by-source rights/provenance is reviewed.
INDEPENDENT_EDITORIAL_PUBLISHERS = frozenset({
    "OilPrice.com News", "Utility Dive News", "Renewable Energy World",
    "Offshore Technology", "Power Technology", "pv magazine Global",
    "Carbon Brief", "CleanTechnica", "Oil & Gas 360", "World Nuclear News",
    "gCaptain Maritime", "Baird Maritime",
})
SECTOR_MIN_INDEPENDENT_PUBLISHERS = 2

assert set(CRITICAL_OFFICIAL_EVENT_SOURCES).issubset(set(REFERENCE_SOURCES))
assert set(name for name, _ in CRITICAL_OFFICIAL_EVENT_SOURCES).isdisjoint(
    name for name, _ in DAILY_SOURCES)
assert set(name for name, _ in DAILY_SOURCES).isdisjoint(
    name for name, _ in REFERENCE_SOURCES)
assert set(name for name, _ in DAILY_SOURCES).isdisjoint(PARKED_SOURCES)
assert set(name for name, _ in DAILY_SOURCES).isdisjoint(SOURCE_CANDIDATES)
assert len(SECTOR_SOURCE_PLAN) == 6
assert all(set(beat_sources) <= set(dict(DAILY_SOURCES))
           for beat_sources in SECTOR_SOURCE_PLAN.values())
