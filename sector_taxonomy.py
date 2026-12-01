"""High-confidence sector overlap from publisher titles, not article-body data.

Secondary labels are *not* additional events, publication approval or verified
facts. Downstream URL/event dedup ensures the same report is shown once.
"""
from __future__ import annotations
import re

BEATS=("Natural Gas","LNG","Power & Electricity","Oil & Energy",
       "Infrastructure & Investment","Geopolitics")
INFRA_ASSET=re.compile(
    r"\b(?:pipelines?|gas transmission|power transmission|"
    r"transmission (?:lines?|corridors?|network|projects?|plans?|investment)|"
    r"substations?|interconnect(?:ion|ors?)|"
    r"(?:lng|export|import|regasification) terminals?|"
    r"(?:power|electricity) distribution|"
    r"grid (?:buildout|expansion|investment|infrastructure|projects?)|"
    r"data cent(?:er|re)s?|liquefaction facilities?)\b",re.I)
INFRA_ACTION=re.compile(
    r"\b(?:expands?|expansion|construction|build(?:s|ing|out)?|"
    r"breaks? ground|approved?|licenses?|permits?|propos(?:es|ed|al)|"
    r"plans?|plan(?:ned|ning)|invest(?:ment|ing|s)?|financ(?:ing|ed|e)|"
    r"acquir(?:es|ed|ing)|acquisition|merger|"
    r"capacity additions?|final investment decision|fid|"
    r"in.service|contract awarded|spend(?:ing|s)?|"
    r"transmission (?:plans?|upgrade|investment|projects?)|"
    r"development)\b",re.I)
GAS=re.compile(r"\b(?:natural gas|henry hub|haynesville|waha gas|"
               r"gas[- ]fired|shale gas|gas (?:pipeline|storage|supply|demand|"
               r"hub|basis|transit|transmission)|bossier shale)\b",re.I)
LNG=re.compile(r"\b(?:lng|liquefied natural gas|regasification|liquefaction|feedgas|cheniere)\b",re.I)
POWER=re.compile(
    r"\b(?:electricity|electric grid|power grid|power generation|"
    r"transmission (?:line|network|project|plan|investment|expansion)|"
    r"power distribution|grid (?:plan|operator|investment|expansion)|"
    r"grid reliability|power market|energy storage|nuclear (?:plant|fuel)|"
    r"uranium enrichment|solar (?:power|farm|plant)|wind (?:power|farm)|"
    r"data cent(?:er|re) (?:electricity|power|load|demand))\b",re.I)
OIL=re.compile(
    r"\b(?:crude oil|crude|oil (?:production|exports?|imports?|fields?|"
    r"suppl(?:y|ies)|pipelines?|tankers?|prices?|markets?|inventor(?:y|ies))|"
    r"brent crude|wti|opec|refiner(?:y|ies)|refining|petroleum)\b",re.I)
GEO_ACTION=re.compile(r"\b(?:sanctions?|embargo|blockad(?:e|ed)|"
                      r"missile attacks?|drone attacks?|export bans?|"
                      r"war|conflict)\b",re.I)
GEO_HOOK=re.compile(r"\b(?:oil|crude|lng|natural gas|energy supplies|"
                    r"petroleum|power grid|gas transit|tankers?)\b",re.I)


def secondary_themes(title, primary):
    """Emit a title-evidenced multi-label set, preserving the original beat."""
    title=" ".join(str(title or "").split())
    themes=[primary] if primary in BEATS else []
    # Generic data-center software investment is not energy infrastructure.
    # A data-center-only asset requires physical buildout/site/load evidence.
    data_centre_asset = re.search(r"\bdata cent(?:er|re)s?\b",title,re.I)
    site_or_power = re.search(
        r"\b(?:campus|facility|facilities|sites?|construction|"
        r"build(?:s|ing|out)?|megawatts?|mw|gigawatts?|gw|"
        r"power|electricity|grid|utility|transmission|capacity)\b",title,re.I)
    has_infra = bool(INFRA_ASSET.search(title) and INFRA_ACTION.search(title)
                     and (not data_centre_asset or site_or_power
                          or re.search(r"\b(?:pipeline|transmission|substation|"
                                       r"interconnection|terminal)\b",title,re.I)))
    for beat,hit in (
        ("Natural Gas",GAS.search(title)),
        ("LNG",LNG.search(title)),
        ("Power & Electricity",POWER.search(title)),
        ("Oil & Energy",OIL.search(title)),
        ("Infrastructure & Investment",has_infra),
        ("Geopolitics",GEO_ACTION.search(title) and GEO_HOOK.search(title)),
    ):
        if hit and beat not in themes:
            themes.append(beat)
    return themes
