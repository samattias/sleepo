"""The public repository's numbers (assist/github_stats.py; Sam, 10 Dec 2026: "I'm curious to see who's actually using it"):
GitHub's 14-day traffic kept per day across snapshots, check-in downloads turned into copies in use a day by version, the
weeks the Account page shows, and never in an installed copy. GitHub is faked; nothing touches the live jobs/ folder.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from assist import github_stats, updates


def fake(views=(), clones=(), checkins=None, stars=1):
    """GitHub's answers: views/clones as (day, count, uniques); checkins as {tag: downloads of check-in.json}."""
    rows = lambda xs: [{"timestamp": f"{d}T00:00:00Z", "count": c, "uniques": u} for d, c, u in xs]
    rels = [{"tag_name": t, "assets": [{"name": updates.CHECKIN, "download_count": n}, {"name": "other.zip", "download_count": 99}]}
            for t, n in (checkins or {}).items()] + [{"tag_name": "v2026.11.26", "assets": []}]
    answers = {"repos/o/r": {"stargazers_count": stars, "forks_count": 0, "subscribers_count": 2},
               "repos/o/r/traffic/views": {"count": sum(c for _, c, _ in views), "uniques": 3, "views": rows(views)},
               "repos/o/r/traffic/clones": {"count": sum(c for _, c, _ in clones), "uniques": 9, "clones": rows(clones)},
               "repos/o/r/traffic/popular/referrers": [{"referrer": "sleepo.ai", "count": 3, "uniques": 2}],
               "repos/o/r/releases?per_page=100": rels}
    return lambda path: answers[path]


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for obj, name, value in ((github_stats, "STATE", Path(tmp.name) / "jobs" / "github_stats.json"),
                                 (github_stats, "repo", lambda con=None: "o/r")):
            p = mock.patch.object(obj, name, value)
            p.start()
            self.addCleanup(p.stop)


class Snapshots(Base):
    def test_days_are_kept_past_githubs_fourteen(self):
        github_stats.snapshot("o/r", api=fake(views=[("2026-12-01", 2, 1), ("2026-12-02", 1, 1)], clones=[("2026-12-01", 5, 4)]),
                              today="2026-12-02")
        github_stats.snapshot("o/r", api=fake(views=[("2026-12-02", 4, 2), ("2026-12-03", 1, 1)]), today="2026-12-03")
        st = github_stats._state()
        self.assertEqual(st["days"]["2026-12-01"], {"views": 2, "visitors": 1, "clones": 5, "cloners": 4})   # gone from GitHub, kept here
        self.assertEqual(st["days"]["2026-12-02"]["views"], 4)   # still in GitHub's window: its latest figure
        self.assertEqual([s["day"] for s in st["samples"]], ["2026-12-02", "2026-12-03"])
        github_stats.snapshot("o/r", api=fake(stars=5), today="2026-12-03")   # the same day again replaces that day's snapshot
        st = github_stats._state()
        self.assertEqual(len(st["samples"]), 2)
        self.assertEqual(st["samples"][-1]["stars"], 5)

    def test_only_the_check_in_file_counts_and_no_names_are_kept(self):
        github_stats.snapshot("o/r", api=fake(checkins={"v2026.12.11": 7}), today="2026-12-12")
        st = github_stats._state()
        self.assertEqual(st["samples"][-1]["checkins"], {"v2026.12.11": 7})
        self.assertNotIn("login", json.dumps(st))

    def test_a_failure_keeps_the_numbers_and_says_why(self):
        github_stats.snapshot("o/r", api=fake(views=[("2026-12-01", 2, 1)]), today="2026-12-01")
        self.assertFalse(github_stats.run(api=mock.Mock(side_effect=RuntimeError("HTTP 403: Must have push access"))))
        r = github_stats.report()
        self.assertIn("push access", r["error"])
        self.assertEqual(r["now"]["views14"], 2)


class CopiesInUse(Base):
    def samples(self):
        return [{"day": "2026-12-12", "checkins": {"v2026.12.11": 0}},
                {"day": "2026-12-13", "checkins": {"v2026.12.11": 3}},
                {"day": "2026-12-15", "checkins": {"v2026.12.11": 9, "v2026.12.14": 2}}]   # a day without a snapshot between

    def test_growth_per_day_by_version(self):
        u = github_stats.in_use(self.samples())
        self.assertEqual(u["days"], 3)
        self.assertEqual(u["by_version"], {"2026.12.14": 0.7, "2026.12.11": 3.0})
        self.assertEqual(u["per_day"], 3.7)

    def test_nothing_before_two_snapshots(self):
        self.assertIsNone(github_stats.in_use(self.samples()[:1]))
        self.assertIsNone(github_stats.in_use([]))

    def test_weeks(self):
        st = {"days": {"2026-12-08": {"views": 2, "clones": 10}, "2026-12-14": {"views": 1, "clones": 1},
                       "2026-12-15": {"views": 4, "clones": 0}}, "samples": self.samples()}
        w = github_stats.weeks(st)
        self.assertEqual(w[0], {"week": "2026-12-14", "views": 5, "clones": 1, "in_use": 4.0})   # Mon 14 and Tue 15: 3+1 a day
        self.assertEqual(w[1]["week"], "2026-12-07")
        self.assertEqual((w[1]["views"], w[1]["clones"]), (2, 10))
        self.assertEqual(w[1]["in_use"], 3.0)   # only the 13th was measured that week
        self.assertEqual(len(w), 2)


class Where(unittest.TestCase):
    def test_never_in_an_installed_copy(self):
        with mock.patch.object(updates, "current", return_value="2026.12.11"):
            self.assertIsNone(github_stats.repo())
            self.assertFalse(github_stats.report()["available"])

    def test_the_setting_names_the_repository(self):
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT)")
        con.execute("INSERT INTO settings VALUES ('github_stats_repo', 'someone/sleepo')")
        with mock.patch.object(updates, "current", return_value=None):
            self.assertEqual(github_stats.repo(con), "someone/sleepo")


if __name__ == "__main__":
    unittest.main()
