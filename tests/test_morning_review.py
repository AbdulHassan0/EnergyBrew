import unittest
from morning_review import build_morning
from briefing import STATUS
def story(beat, url, group, ready=True):
    s={"category":beat,"url":"https://example.org/"+url,"title":"Energy development "+url,
       "source":"Example","observed_time_utc":"2026-12-01T05:00:00+00:00","publisher_time_verified":True,"event_group":group}
    if ready: s.update(brief_status=STATUS,evidence_url=s["url"],summary="The company announced an energy development.",market_takeaway="The development could alter regional supply.")
    return s
class MorningReviewTests(unittest.TestCase):
    def test_missing_brief_routes_to_sector(self):
        x=build_morning([story("Oil & Energy","oil","oil",False)],"2026-12-01T06:00:00+00:00")
        self.assertEqual(x["coverage"]["Oil & Energy"]["status"],"omission")
        self.assertEqual(x["revision_tasks"][0]["category"],"Oil & Energy")
        self.assertEqual(x["status"],"needs_revision")
        self.assertEqual(x["selected_urls"],[])
    def test_scarce_category_and_duplicate(self):
        x=build_morning([story("Oil & Energy","oil","shared"),story("Geopolitics","geo","shared"),story("Geopolitics","geo2","distinct")],"2026-12-01T06:00:00+00:00")
        self.assertEqual(set(x["selected_urls"]),{"https://example.org/oil","https://example.org/geo2"})
    def test_empty_unknown_is_not_quiet(self):
        x=build_morning([],"2026-12-01T06:00:00+00:00")
        self.assertEqual(x["coverage"]["LNG"]["status"],"fetch_failure")
