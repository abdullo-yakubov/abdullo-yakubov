import datetime as dt
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch
import update_dashboard as dashboard

def repository(name, stars=0, forks=0, **kwargs):
    return dict(name=name, stargazers_count=stars, forks_count=forks, fork=False,
                archived=False, language="C#", private=False) | kwargs

def contribution_data():
    return dict(totalCommitContributions=12, totalPullRequestContributions=3,
                totalPullRequestReviewContributions=2, totalIssueContributions=1,
                contributionCalendar=dict(totalContributions=3, weeks=[
                    dict(contributionDays=[dict(date="2026-12-07", contributionCount=0),
                                           dict(date="2026-12-08", contributionCount=3)])]))

class DashboardTests(unittest.TestCase):
    def test_escaping(self):
        self.assertIn("&lt;", dashboard.text(0, 0, "<unsafe> & text"))
        ET.fromstring(dashboard.svg(100, "A & B", dashboard.text(0, 0, "<text>"), "test"))

    def test_overview_values_and_date(self):
        svg = dashboard.overview(contribution_data(), [repository("Demo", 4)])
        ET.fromstring(svg)
        for value in ("12", "3", "4", "Public repositories", "Updated"):
            self.assertIn(value, svg)

    def test_calendar(self):
        svg = dashboard.calendar(contribution_data())
        ET.fromstring(svg)
        self.assertIn("2026-12-08: 3 contributions", svg)
        self.assertIn("3 contributions", svg)

    def test_empty_calendar_fails(self):
        data = contribution_data()
        data["contributionCalendar"]["weeks"] = []
        with self.assertRaises(ValueError):
            dashboard.calendar(data)

    def test_popular_excludes_forks_archives_and_profile(self):
        svg = dashboard.popular([repository("repo-z", 2), repository("repo-a", 2, 1),
                                 repository("forked", 99, fork=True),
                                 repository("archived", 99, archived=True),
                                 repository(dashboard.USER, 99)])
        ET.fromstring(svg)
        self.assertLess(svg.index("repo-a"), svg.index("repo-z"))
        self.assertNotIn(">forked<", svg)
        self.assertNotIn(">archived<", svg)
        self.assertNotIn(">" + dashboard.USER + "<", svg)

    def test_repositories_pagination(self):
        batch = [repository(str(i)) for i in range(100)]
        with patch.object(dashboard, "request", side_effect=[batch, [repository("last")]]) as request:
            self.assertEqual(101, len(dashboard.get_repositories()))
            self.assertEqual(2, request.call_count)

    def test_graphql_error(self):
        with patch.object(dashboard, "request", return_value={"errors":[{"message":"denied"}]}):
            with self.assertRaises(RuntimeError):
                dashboard.graphql("query", {})

    def test_time_window(self):
        now = dt.datetime(2026, 12, 11, 3, 23, tzinfo=dt.timezone.utc)
        with patch.object(dashboard, "TODAY", now):
            self.assertEqual("2025-12-12T00:00:00+00:00", dashboard.time_range(365)["from"])

if __name__ == "__main__":
    unittest.main()
