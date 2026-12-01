"""Real RSS regression corpus: must catch material energy headlines, reject junk.

These are actual publisher titles seen by EnergyBrew at the 2026-12-01
hosted scan. No text from article bodies is used, saved or summarized.
"""
import unittest
from editorial import evaluate
from research_desk import entry
from sector_taxonomy import secondary_themes
from datetime import datetime, timedelta, timezone

NOW=datetime(2026,12,1,4,2,tzinfo=timezone.utc)

CASES = [
    ("U.S. emergency oil reserves fall to a 44-year low","Oil & Energy","Oil & Gas 360"),
    ("Permian midstream consolidation gains momentum with Targa acquisition","Oil & Energy","Oil & Gas 360"),
    ("Venezuela looks to oil investment and IMF support for economic recovery","Oil & Energy","Oil & Gas 360"),
    ("Tehran power cuts expose Iran’s growing energy infrastructure challenges","Power & Electricity","Oil & Gas 360"),
    ("Oil rebounds as recovering Middle East exports weigh on monthly prices","Oil & Energy","Oil & Gas 360"),
    ("Solar’s Long Boom Faces a Reckoning as Chinese Growth Craters","Power & Electricity","Energy Connects"),
    ("Machado Proposes Venezuela Oil Law to Spur Investment Boom","Oil & Energy","Energy Connects"),
    ("Oil Set for First Monthly Decline Since June on Rising Supply","Oil & Energy","Energy Connects"),
    ("The US solar manufacturing landscape in 2026","Power & Electricity","pv magazine Global"),
    ("US battery fleet grows 49% with 18.2 GW added in 12 months, says EIA","Power & Electricity","pv magazine Global"),
    ("EBRD weighs funding for 1.95 GW solar, 3.9 GWh battery project in Egypt","Power & Electricity","pv magazine Global"),
    ("Australia launches 5GW renewable energy tender for NEM regions","Power & Electricity","Power Technology"),
    ("CIP secures funding for La Alegría Solar project in Mexico","Infrastructure & Investment","Power Technology"),
    ("StarCharge links 1GW/4GWh BESS in Inner Mongolia to grid","Power & Electricity","Power Technology"),
    ("EIB, UniCredit agree to mobilise $1.75bn for European wind energy","Power & Electricity","Power Technology"),
    ("Petronas broadens Vietnam upstream position with three PSCs","Oil & Energy","Offshore Technology"),
    ("LetkoBrosseau plans to oppose Canadian Natural’s $1.8bn Advantage bid","Oil & Energy","Offshore Technology"),
    ("ITLOS rejects Argentina’s bid to halt Falklands oil scheme","Oil & Energy","Offshore Technology"),
    ("Finder Energy, TIMOR GAP reach FID on KTJ oil project in Timor-Leste","Oil & Energy","Offshore Technology"),
    ("Egypt’s Gas Sector Remains Attractive Despite Production Drop","Natural Gas","OilPrice.com News"),
    ("Duke Doubles Down on Coal and Wants Hoosiers to Cover the Costs","Power & Electricity","CleanTechnica"),
    ("Taiwan votes in favour of return to nuclear energy","Power & Electricity","World Nuclear News"),
    ("Palisades enters cold shutdown on road to restart","Power & Electricity","World Nuclear News"),
    ("Milestone submissions for Bruce C project","Power & Electricity","World Nuclear News"),
    ("Polish city of Łódź to consider SMR deployment","Power & Electricity","World Nuclear News"),
    ("Temelín's first unit switching to Westinghouse fuel","Power & Electricity","World Nuclear News"),
    ("Eco Wave Power to explore potential wave energy expansion in Africa","Power & Electricity","Renewable Energy World"),
    ("Minesto eyes shallow-water sites, high-speed tidal flows for new Dragon deployments","Power & Electricity","Renewable Energy World"),
]

NEGATIVE = [
    ("Five easy ways to cook with olive oil","OilPrice.com News"),
    ("Which essential oil is best for dry skin?","CleanTechnica"),
    ("5 Oil Stocks to Watch as OPEC+ Leaves 2027 Wide Open","OilPrice.com News"),
    ("How to photograph the solar system in summer","pv magazine Global"),
    ("Nuclear weapons race accelerates","Global News"),
    ("The Musk Effect: EV Sales Continue To Skew Heavily Male","CleanTechnica"),
    ("RE-Alliance — The Power of Friends","Renewable Energy World"),
    ("EU parliamentary elections and party polling swing sharply","Carbon Brief"),
    ("Trump approves tax cut for remote workers","OilPrice.com News"),
]


class RealRssCorpusTests(unittest.TestCase):
    def test_28_real_market_headlines_recovered_by_beat(self):
        for title,beat,source in CASES:
            with self.subTest(title=title):
                q=evaluate(title,source=source)
                self.assertTrue(q["editorial_candidate"],str((source,q)))
                self.assertEqual(q["category"],beat,str((source,q)))

    def test_unrelated_words_and_financial_listicles_stay_out(self):
        for title,source in NEGATIVE:
            with self.subTest(title=title):
                q=evaluate(title,source=source)
                self.assertFalse(q["editorial_candidate"],q)

    def test_only_specialist_feed_can_resolve_ambiguous_nuclear_facility(self):
        title="Palisades enters cold shutdown on road to restart"
        self.assertFalse(evaluate(title,source="Some Generic Publisher")["editorial_candidate"])
        self.assertEqual(evaluate(title,source="World Nuclear News")["category"],
                         "Power & Electricity")

    def test_rss_editor_rescores_with_publisher_context(self):
        a={
            "url":"https://world-nuclear-news.org/articles/palisades",
            "title":"Palisades enters cold shutdown on road to restart",
            "published_utc":(NOW-timedelta(hours=2)).isoformat(),
            "first_collector_observed_utc":(NOW-timedelta(hours=1)).isoformat(),
            "published_precision":"timestamp",
            "source":"World Nuclear News",
            "source_class":"specialist_publisher",
        }
        row=entry(a,"official_rss",NOW)
        self.assertIsNotNone(row)
        self.assertEqual(row["category"],"Power & Electricity")
        self.assertTrue(row["publisher_time_verified"])
        self.assertFalse(row["independent_corroboration_verified"])

    def test_no_generic_power_energy_money_trigger(self):
        for s in ("The Power of Now book review",
                  "Student energy when learning math",
                  "Fund manager invests $50m in software",
                  "Permian Basin pickleball tournament gets underway"):
            q=evaluate(s)
            self.assertFalse(q["editorial_candidate"],q)

if __name__=="__main__":
    unittest.main()
