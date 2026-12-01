"""Conservative, explainable relevance signals for EnergyBrew editorial research.
This ranks candidates; it does not verify facts, approve stories, or grant content rights.
"""
from __future__ import annotations
import re
from collections import defaultdict
from geopolitics import geopolitical_evidence

# Strong sector-specific phrases; generic words such as "project", "commission",
# "energy", "oil" inside another word, or "capacity" alone do not qualify a story.
BEATS = {
    "Natural Gas": {
        "natural gas": 13, "gas pipeline": 10, "gas storage": 12,
        "gas-fired": 9, "henry hub": 13, "haynesville": 12,
        "bossier shale": 10, "waha": 10, "perryville": 10, "gillis": 10,
        "methane": 6, "gas production": 11, "gas supply": 11,
        "gas demand": 11, "pipeline capacity": 7, "gas prices": 11,
        "gas-fired power": 10, "gas transmission": 10,
        "algonquin gas transmission": 12, "northwest pipeline": 10,
        "interstate pipeline": 10, "texas eastern": 10, "trunkline": 10,
        "transco": 10, "columbia gulf": 10, "gulf run": 10,
        "gas basis": 12, "gas deal": 10, "gas deals": 10,
        "gas pacts": 10, "gas project": 9, "gas fields": 9,
        "gas field": 9, "shale gas": 10,
        "gas sector": 10, "gas output": 10, "gas reserves": 10,
        "gas contracts": 10,
    },
    "LNG": {
        "lng": 15, "liquefied natural gas": 17, "liquefied": 11,
        "lng export": 14, "lng exports": 14, "lng terminal": 14,
        "lng project": 12, "lng cargo": 14, "lng tanker": 12,
        "lng feedgas": 14, "feedgas": 12, "regasification": 12,
        "lng offtake": 14, "lng supply": 13, "lng contract": 14,
        "cheniere": 13, "venture global": 13, "nextdecade": 12,
        "golden pass": 12, "plaquemines lng": 12,
        "sabine pass": 12, "freeport lng": 12, "cameron lng": 12,
        "commonwealth lng": 12, "sempra infrastructure": 10,
    },
    "Power & Electricity": {
        "electricity": 11, "power grid": 11, "grid reliability": 11,
        "power demand": 11, "power plant": 10, "transmission line": 9,
        "electric transmission": 10, "interconnection": 9,
        "data center": 10, "load growth": 9, "power generation": 9,
        "generation capacity": 8, "capacity market": 10,
        "ercot": 12, "pjm": 10, "miso": 10, "caiso": 10, "nyiso": 10,
        "iso-ne": 10, "offshore wind": 9, "electrification": 5,
        "nuclear plant": 9, "utility rates": 7, "power prices": 10,
        "vistra": 10, "calpine": 10, "nrg energy": 10,
        "southwest power pool": 10, "iso new england": 10,
        "grid": 8, "power needs": 9, "transmission projects": 9,
        "grid operator": 9, "grid operators": 9, "energy bills": 9,
        "gas turbines": 9, "gas turbine": 9, "battery storage": 9,
        "virtual power plant": 9, "vpps": 9, "large load": 9,
        "nextera": 9, "eversource": 9, "national grid": 9,
        "siemens energy": 9, "ge vernova": 9, "renewables": 8,
        "energy storage": 9, "capacity auction": 10,
        "spp": 10, "transmission plan": 10,
        "transmission investment": 12,
        "uranium enrichment": 12, "nuclear fuel": 11,
        "solar power": 9, "wind power": 9,
        "solar": 9, "battery": 9, "bess": 10,
        "nuclear energy": 11, "nuclear": 9, "smr": 10,
        "renewable energy": 10, "wind energy": 9,
        "smart meter": 9, "power cuts": 10, "blackout": 10,
        "wave power": 10, "tidal energy": 10,
        "coal": 9, "renewable diesel": 9,
    },
    "Oil & Energy": {
        "crude oil": 12, "brent": 11, "wti": 11, "oil prices": 11,
        "oil production": 10, "oil exports": 10, "oil pipeline": 10,
        "refinery": 10, "petroleum": 9, "opec": 10, "drilling": 7,
        "gasoline": 8, "diesel": 7, "oilfield": 7, "oil and gas": 10,
        "upstream": 7, "offshore production": 10,
        "chevron": 11, "exxonmobil": 11, "exxon mobil": 11,
        "conocophillips": 11, "diamondback energy": 9,
        "oil inventories": 12, "oil inventory": 12, "crude inventories": 12,
        "oil imports": 9, "oil import": 9, "vaca muerta": 9,
        "fracking": 9, "enquest": 9, "adnoc": 9,
        "supertanker": 9, "supertankers": 9, "bpd": 9,
        "petrobras": 9, "refining": 8,
        "oil fields": 10, "oil field": 10, "kurdistan oil": 11,
        "oil": 9, "crude": 9, "midstream": 10,
        "permian": 10, "oil project": 10, "oil reserves": 10,
        "petronas": 10, "canadian natural": 10,
        "ethanol": 9, "refiners": 9,
    },
    "Infrastructure & Investment": {
        "pipeline project": 10, "pipeline expansion": 12,
        "lng terminal": 12, "export terminal": 11, "export facility": 9,
        "final investment decision": 12, "energy acquisition": 10,
        "pipeline permit": 10, "in-service date": 10,
        "gas infrastructure": 10, "grid expansion": 10,
        "transmission project": 10, "ferc": 7,
        "pipeline approval": 12, "lng project": 10,
        "transmission plan": 12, "transmission investment": 12,
        "grid investment": 10, "power distribution": 9,
        "data center construction": 10,
        "midstream": 9, "project financing": 10,
        "solar project": 10, "oil project": 10,
        "capacity addition": 10, "energy infrastructure": 10,
        "kinder morgan": 10, "energy transfer": 9,
        "williams companies": 9, "pipeline takeaway": 10,
    },
    "Geopolitics": {},  # requires a specific, energy-linked global risk
}

def occurrences(text, phrase):
    # Underscores count as word characters: electricity_demand is a tag name,
    # not an article mentioning electricity. Word boundaries also prevent
    # e.g. "oil" from matching "boiler" or "spoiled".
    return bool(re.search(r"(?<![a-z0-9_])" + re.escape(phrase) + r"(?![a-z0-9_])", text, re.I))


def non_article_reason(title, url=""):
    """Reject obvious landing/tag pages, not foreign-language energy articles."""
    from urllib.parse import urlsplit
    title = (title or "").strip().lower()
    if not title:
        return "empty_title"
    if re.match(r"^(?:tag|tags|category|categories|archive|archives|topics?)\s*:", title):
        return "archive_title"
    # Paid/promotional placement must never be mistaken for independent news,
    # even when its headline contains strong LNG, grid or pipeline keywords.
    if re.match(r"^\[?(?:sponsored(?: content)?|partner content|paid content|advertorial)\]?\s*[:|-]", title):
        return "sponsored_content_title"
    # Indexing services frequently return live quote dashboards and category
    # headlines alongside actual publisher articles. Neither is a dated story.
    if re.search(r"\bnews,?\s+stories\s+and\s+headlines\b", title):
        return "news_category_landing_title"
    if re.search(r"\bshare\s+price\s+today\b|\bstock\s+price\s+today\b", title):
        return "live_stock_quote_page"
    # Retrospective historic incidents can contain many sector keywords but
    # they are not current market developments.
    if re.match(r"^(?:today in history|this day in history|on this day)\b", title):
        return "historical_retrospective"
    if not url:
        return None
    path = urlsplit(url).path.lower()
    # A publisher-sponsored article is advertising, not independent reporting.
    # Match deliberate URL path segments, never arbitrary words in story slugs.
    if re.search(r"/(?:spons|sponsored|sponsored-content|partner-content|paid-content|advertorial)(?:/|$)", path):
        return "sponsored_content_url"
    # Only reject explicit top-level taxonomy paths. Do not throw away
    # legitimate articles simply because a URL has a category directory.
    if re.fullmatch(r"/(?:tag|tags|category|categories|archive|archives|topic|topics)/[^/]+/?", path):
        return "taxonomy_page"
    # Proven unwanted example: /category/energy/lng. Avoid blanket rejection
    # of arbitrary nested category paths, which can contain real articles.
    if re.fullmatch(r"/(?:category|topics?)/(?:energy|markets|business)/(?:lng|oil|gas|power|energy|electricity)/?",path):
        return "taxonomy_page"
    return None


LOW_VALUE_PATTERNS = (
    r"^(?:today in history|this day in history|on this day)\b",
    r"\bhow to save (?:electricity|energy) at home\b",
    r"\benergy.saving tips\b",
    r"\b(?:students?|schoolchildren)\b.{0,60}\b(?:conserve|saving|awareness)\b.{0,40}\b(?:electricity|energy)\b",
    r"\b(?:schools?|students?)\b.{0,60}\benergy awareness\b",
    r"\b(?:cooking|recipes?|cleaning)\b.{0,50}\b(?:natural gas|gas stove|gas burner)\b",
    r"\b(?:oil|energy) stocks? (?:to buy|to watch|picks?)\b",
    r"\b(?:penny|dividend) stocks?\b.{0,40}\b(?:oil|energy)\b",
    r"\b(?:nuclear weapons?|nuclear submarines?|solar eclipses?)\b",
)


def evaluate(title, excerpt="", source=""):
    title = (title or "").lower()
    excerpt = (excerpt or "").lower()[:900]
    contributions = defaultdict(int)
    evidence = defaultdict(list)
    for category, terms in BEATS.items():
        for phrase, weight in terms.items():
            title_hit = occurrences(title, phrase)
            excerpt_hit = occurrences(excerpt, phrase)
            if phrase == "permian":
                if not re.search(
                    r"\b(?:energy|gas|oil|midstream|upstream|pipeline|"
                    r"drilling|well|production|shale|refinery|basin|"
                    r"takeaway|exports?|storage|petroleum|operator)\b",title):
                    continue
            if phrase == "oil":
                # Oil market headlines often say only 'oil'. Match the word,
                # never unrelated motor oil, cooking, cosmetics or stock tips.
                if re.search(r"\b(?:cooking|olive|fish|essential|motor|vegetable|hair|skin|paint|coconut|canola) oil\b|\boil (?:painting|change)\b",title):
                    continue
            if phrase == "solar":
                if re.search(r"\bsolar (?:system|eclipse|flare|storm)\b",title) and not re.search(
                        r"\b(?:electricity|power|grid|energy|photovoltaic|solar farm)\b",title):
                    continue
            if phrase == "nuclear":
                if re.search(r"\bnuclear (?:weapons?|bombs?|warheads?|submarines?|war|strikes?)\b",title) and not re.search(
                        r"\b(?:energy|plant|power|electricity|reactor|grid)\b",title):
                    continue
            if phrase == "battery":
                if not re.search(r"\b(?:storage|gwh|mwh|megawatts?|gigawatts?|grid|solar|electricity|energy|fleet|renewables?)\b",title):
                    continue
            if phrase == "grid":
                # "grid" by itself could be a spreadsheet or puzzle. Require
                # an explicit electricity/energy-system clue in title or feed context.
                context=title+" "+excerpt
                if not any(occurrences(context, clue) for clue in (
                    "power","energy","electricity","utility","utilities",
                    "transmission","pjm","ercot","miso","generation","data center",
                    "nuclear","substation","renewable","gas turbine","interconnection"
                )):
                    continue
            if phrase == "gas prices":
                # Bare "gas prices" in US headlines typically refers to
                # gasoline at the pump, not natural-gas futures. Require a
                # natural-gas market anchor before applying that signal.
                context = title + " " + excerpt
                gas_market_anchors = (
                    "natural gas", "henry hub", "ttf", "nbp", "mmbtu",
                    "gas futures", "gas storage", "gas pipeline",
                    "gas hub", "wholesale gas", "european gas",
                    "gas supply", "gas demand", "lng",
                )
                if not any(occurrences(context, clue) for clue in gas_market_anchors):
                    continue
            if phrase == "brent":
                # Brent Cross and other proper names are not crude benchmarks.
                # Require explicit price/oil context even for a lone "Brent".
                context = title + " " + excerpt
                oil_context = ("crude", "oil", "barrel", "bbl", "petroleum",
                               "futures", "wti", "opec", "benchmark", "baril", "barril")
                if occurrences(context, "brent cross") or not any(
                    occurrences(context, clue) for clue in oil_context
                ):
                    continue
            if title_hit or excerpt_hit:
                contributions[category] += weight * (3 if title_hit else 1)
                evidence[category].append(phrase)
    # Specialized publisher titles use trusted *feed topic context*, not
    # assumed article content. 'Palisades cold shutdown' is nuclear power news
    # on World Nuclear News, but not necessarily on an unrelated general site.
    if source == "World Nuclear News" and re.search(
        r"\b(?:reactors?|plants?|smrs?|nuclear|uranium|fuel|palisades|temel[ií]n|bruce c|"
        r"restart|shutdown|power|westinghouse|construction|milestones?)\b",title):
        if contributions["Power & Electricity"] < 30:
            contributions["Power & Electricity"] = 30
            evidence["Power & Electricity"].append("specialist_nuclear_publisher_and_title")
    if source == "Renewable Energy World" and re.search(
        r"\b(?:wave energy|wave power|tidal|hydro|geothermal)\b",title) and re.search(
        r"\b(?:projects?|expands?|expansion|deployment|deploy|generation|"
        r"plants?|sites?|capacity|electricity|power)\b",title):
        if contributions["Power & Electricity"] < 27:
            contributions["Power & Electricity"] = 27
            evidence["Power & Electricity"].append("specialist_renewable_publisher_and_title")
    geopolitics = geopolitical_evidence(title)
    if geopolitics:
        # A declared oil/gas/power hook is higher confidence than an inferred
        # regional escalation whose commodity implications await review.
        inferred = any(x.startswith("energy_market_exposure:inferred_") for x in geopolitics)
        contributions["Geopolitics"] = 68 if inferred else min(97, 72 + 6 * len(geopolitics))
        evidence["Geopolitics"] = geopolitics
    if not contributions:
        return {"category":"Cross-sector", "relevance_score":0, "editorial_candidate":False, "evidence":[]}
    best = "Geopolitics" if geopolitics else max(BEATS, key=lambda category: contributions[category])
    score = min(100, contributions[best])
    if any(re.search(pattern, title) for pattern in LOW_VALUE_PATTERNS):
        score = min(score, 20)  # Keep low-market-impact items out of top candidate feeds.
    # Only use high-confidence sector signals as a shortlist threshold;
    # single weak observations are still saved as research data.
    return {"category":best, "relevance_score":score,
            "editorial_candidate":score >= 22, "evidence":sorted(evidence[best])}

def normalized_event_title(title):
    """Conservative exact-title event key. Does not claim independent fact-checking."""
    words = re.findall(r"[a-z0-9]+", (title or "").lower())
    return " ".join(words)
