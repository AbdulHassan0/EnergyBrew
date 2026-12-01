"""Headline-only market-intelligence triage, not verified reporting or price analysis.

All extracted numbers are literal title fragments. Source review and newsletter
approval remain mandatory; this module never reads article bodies.
"""
from __future__ import annotations
import re

STAGES = (
    ("forecast_or_scenario", r"\b(?:forecasts?|forecasted|projected|projection|expects?|expected|predicts?|predicted|estimates?|estimated|outlook|scenario|analysts? (?:project|projects|see|sees|expect|expects))\b|\bsees?\b.{0,55}\b(?:demand|capacity|prices?|growth|output|production)\b"),
    ("risk_or_possibility", r"\b(?:may|might|could|possible|potential|potentially|threatens?|weighs|considering|considers?|at risk|warns? of)\b"),
    ("proposal_or_intent", r"\b(?:proposes?|proposed|seeks?|plans to|planning to|aims to|wants to|targets?|applies for|files for|requests?|intends to|opens? talks|in talks)\b"),
    ("operational_recovery_report", r"\b(?:resumes?|resumed|restarts?|restarted|restores?|restored|reopens?|reopened|back online|returns? to service)\b"),
    ("operational_disruption_report", r"\b(?:shutdown|shuts? down|shut.?in|halts?|halted|suspends?|suspended|curtails?|curtailed|outage|offline|disrupts?|disrupted|cuts? (?:output|production|flows?|supply)|production cuts?|supply cuts?)\b"),
    ("market_price_claim", r"\b(?:prices?|futures?|benchmark)\b.{0,45}\b(?:rises?|falls?|drops?|surges?|plunges?|gains?|climbs?)\b|\b(?:rises?|falls?|drops?|surges?|plunges?)\b.{0,45}\b(?:prices?|futures?|benchmark)\b"),
    ("incident_reported", r"\b(?:attacked?|attacks?|explosion|explodes?|fires?|pipeline leak|spill|strikes? (?:tanker|refinery|terminal))\b"),
    ("approval_or_investment_decision", r"\b(?:approves?|approved|greenlights?|greenlit|authorizes?|authorized|final investment decision|fid|reach(?:es|ed)? fid|take(?:s|n)? fid|permit granted|certificate issued|sanctions? (?:a )?project)\b"),
    ("financing_or_funding", r"\b(?:secures?|secured|obtains?|obtained|raises?|raised|closes?)\b.{0,35}\b(?:funding|financing|capital|loan|debt)\b|\b(?:funding|financing) (?:secured|approved|closed)\b"),
    ("policy_vote_reported", r"\b(?:votes? (?:to|for|in favour of)|preliminary vote|parliament passes)\b"),
    ("commercial_agreement", r"\b(?:signs?|signed|secures?|secured|awards?|awarded|agrees? to|agreement reached|contract signed|offtake agreement|supply agreement)\b"),
    ("reported_data_change", r"\b(?:inventor(?:y|ies)|storage|production|demand|exports?|imports?)\b.{0,45}\b(?:rises?|falls?|increases?|declines?|drops?|grows?|builds?|draws?)\b"),
)
CHANNELS = (
    ("natural_gas", r"\b(?:natural gas|henry hub|gas production|gas storage|gas pipeline|haynesville|permian gas|bcf|mmcf)\b"),
    ("lng", r"\b(?:lng|liquefaction|regasification|feedgas|mtpa)\b"),
    ("power", r"\b(?:power grid|electricity|transmission|power generation|data cent(?:er|re)|solar|wind power|gigawatt|\d+(?:\.\d+)?\s*(?:gw|mw))\b"),
    ("crude_oil", r"\b(?:crude|wti|brent|oil production|refiner(?:y|ies)|opec|barrels? per day|bpd)\b"),
    ("transport_and_logistics", r"\b(?:pipeline|shipping|shipments?|tankers?|vessels?|strait of hormuz|canal|freight|terminal)\b"),
    ("policy_and_regulation", r"\b(?:ferc|regulator|permit|sanctions?|tariffs?|export ban|import ban|opec|quota|lawmakers?|legislation)\b"),
    ("storage_inventory", r"\b(?:storage|inventor(?:y|ies)|stockpiles?|injection|withdrawal)\b"),
    ("investment_and_capacity", r"\b(?:expansion|capacity|investment|fid|construction|new terminal|new train|project approval)\b"),
)
GEOGRAPHIES = (
    ("US", r"(?<![A-Za-z])(?:U\.S\.|US|United States)(?![A-Za-z])"),
    ("Texas", r"\bTexas\b"), ("Louisiana", r"\bLouisiana\b"),
    ("Gulf Coast", r"\bGulf Coast\b"), ("Europe", r"\b(?:Europe|European Union|EU)\b"),
    ("China", r"\bChina\b"), ("Russia", r"\bRussia(?:n)?\b"),
    ("Iraq", r"\bIraq(?:i)?\b"), ("Iran", r"\bIran(?:ian)?\b"),
    ("Strait of Hormuz", r"\bStrait of Hormuz\b"),
    ("Permian", r"\bPermian\b"), ("Haynesville", r"\bHaynesville\b"),
)
QUANTITY = re.compile(
    r"(?<!\w)\d[\d,]*(?:\.\d+)?(?:\s*[-–]\s*\d[\d,]*(?:\.\d+)?)?\s*"
    r"(?:million\s+(?:bpd|barrels per day|tonnes per year)|"
    r"billion\s+(?:bpd|cubic feet per day)|"
    r"MMcf/d|Bcf/d|Mcf/d|MMBtu/d|mtpa|GWh|TWh|GW|MW|kbpd|mbpd|bpd|%)(?!\w)", re.I)
MONEY = re.compile(r"(?<!\w)\$\s*\d[\d,]*(?:\.\d+)?\s*(?:billion|million|bn|[BM])\b", re.I)
YEARS = re.compile(r"\b20(?:2[6-9]|[3-4][0-9])\b")
QUESTIONS = {
    "forecast_or_scenario": "Who made the forecast, for which year and assumptions, and what is actually observed?",
    "risk_or_possibility": "Is this only a reported risk, or has a concrete action occurred? Check primary evidence.",
    "proposal_or_intent": "Is this a proposal, binding commitment, or funded project? Verify decision and timing.",
    "operational_recovery_report": "Which asset resumed, at what operating level, and when was service restored?",
    "operational_disruption_report": "Which asset was affected, for how long, and what measured volumes were interrupted?",
    "incident_reported": "Verify the incident and whether operations or energy flows were actually affected.",
    "approval_or_investment_decision": "What was approved, what approvals remain, and when could capacity enter service?",
    "commercial_agreement": "Are volumes, counterparties, start dates and binding contract terms confirmed?",
    "financing_or_funding": "Is financing committed or conditional, and when can funded construction begin?",
    "policy_vote_reported": "Is this a binding law, a preliminary vote, or an advisory decision?",
    "market_price_claim": "Which benchmark, delivery period and independently sourced price observations apply?",
    "reported_data_change": "What data release, period, baseline, units and revisions support the change?",
    "not_classified": "Read the original source before choosing an event, market variable or implication.",
}
PRIORITY = frozenset(("operational_disruption_report", "operational_recovery_report", "incident_reported"))


def literal_quantities(title: str) -> list[str]:
    """Verbatim headline figures only; never convert units or invent causality."""
    found, spans = [], []
    for pattern in (QUANTITY, MONEY):
        for match in pattern.finditer(title):
            if any(match.start() < b and match.end() > a for a, b in spans):
                continue
            spans.append(match.span())
            found.append((match.start(), " ".join(match.group().split())))
    return [value for _, value in sorted(found)[:4]]


def headline_intelligence(title: str, category: str = "") -> dict:
    """Classify a title for human verification, without certifying its content.

    The category is intentionally NOT used as evidence of market exposure.
    """
    title = " ".join(title.split())[:300] if isinstance(title, str) else ""
    stage = next((name for name, pattern in STAGES if re.search(pattern, title, re.I)),
                 "not_classified")
    return {
        "schema_version": 1,
        "classification_basis": "headline_metadata_only",
        "source_facts_verified": False,
        "market_impact_verified": False,
        "impact_direction": "not_assessed",
        "event_stage": stage,
        "market_channels_mentioned": [
            name for name, pattern in CHANNELS if re.search(pattern, title, re.I)
        ][:6],
        "geographies_mentioned": [
            name for name, pattern in GEOGRAPHIES if re.search(pattern, title, re.I)
        ][:5],
        "quantities_quoted_from_headline": literal_quantities(title),
        "years_mentioned": list(dict.fromkeys(YEARS.findall(title)))[:3],
        "research_question": QUESTIONS[stage],
        "editorial_triage": (
            "priority_source_verification" if stage in PRIORITY
            else "standard_source_verification"),
        "editorial_status": "research_questions_only_not_publishable",
    }
