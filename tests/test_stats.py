import unittest
from datetime import date

from backend.stats import calculate_activity, calculate_rates, calculate_stats


def application(version, *statuses):
    return {"resume_version_id": version, "history": [{"status": status} for status in statuses]}


class StatsTests(unittest.TestCase):
    def test_rejection_after_interview_preserves_milestones(self):
        apps = [
            application(1, "Applied", "OA", "Interview", "Rejected"),
            application(1, "Applied", "Interview", "Interview", "Offer"),
            application(2, "Applied", "Ghosted"),
            application(None, "Applied", "Withdrawn"),
        ]
        stats = calculate_stats(apps, [{"id": 1, "name": "A"}, {"id": 2, "name": "B"}])
        self.assertEqual(stats["overall"]["total"], 4)
        self.assertEqual(stats["overall"]["metrics"]["response"], {"count": 2, "rate": 0.5})
        self.assertEqual(stats["overall"]["metrics"]["oa"]["count"], 1)
        self.assertEqual(stats["overall"]["metrics"]["interview"]["count"], 2)
        self.assertEqual(stats["overall"]["metrics"]["offer"]["count"], 1)
        self.assertEqual(stats["by_version"][0]["metrics"]["interview"]["rate"], 1)
        self.assertEqual(stats["by_version"][1]["metrics"]["response"]["count"], 0)
        self.assertEqual(stats["by_version"][2]["total"], 1)

    def test_rejection_counts_as_response_without_inferred_milestones(self):
        result = calculate_rates([application(None, "Rejected")])["metrics"]
        self.assertEqual(result["response"]["count"], 1)
        self.assertEqual(result["interview"]["count"], 0)
        self.assertEqual(result["oa"]["count"], 0)

    def test_empty_group(self):
        result = calculate_rates([])
        self.assertEqual(result["total"], 0)
        self.assertTrue(all(metric == {"count": 0, "rate": 0} for metric in result["metrics"].values()))

    def test_calendar_streaks_and_timeline(self):
        apps = [
            {"date_applied": "2026-01-01", "history": [
                {"status": "Interview", "changed_at": "2026-01-03T12:00:00+00:00"},
                {"status": "Interview", "changed_at": "2026-01-04T12:00:00+00:00"},
                {"status": "OA", "changed_at": "2026-01-02T12:00:00+00:00"}]},
            {"date_applied": "2026-01-02", "history": []},
            {"date_applied": "2026-01-02", "history": []},
            {"date_applied": "2026-01-04", "history": []},
            {"date_applied": "2026-01-05", "history": []},
        ]
        result = calculate_activity(apps, date(2026, 1, 6))
        self.assertEqual(result["current_streak"], 2)
        self.assertEqual(result["longest_streak"], 2)
        self.assertEqual(result["calendar"]["2026-01-02"], 2)
        self.assertEqual(result["timeline"][-1], {
            "date": "2026-01-05", "applications": 5, "oa": 1, "interview": 1, "offer": 0})
        self.assertEqual(calculate_activity(apps, date(2026, 1, 7))["current_streak"], 0)
