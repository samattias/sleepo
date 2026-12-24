"""The mirror (assist/mirror.py; DESIGN-DYNAMICS.md phase 4): the user's own side, as counts with their windows: promises
kept, who they copy their manager on, decisions people with a stake have not heard about; one question only for a pattern
(two concerns or more from someone they work with), never a single remark; off by a setting; reads only.
On a throwaway database. Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import unittest

from assist import mirror, positions, tasks
from test_dynamics import Base, ago, BOSS, PEER, REP, EXT


class Mirror(Base):
    def setUp(self):
        super().setUp()
        positions.ensure_schema(self.con)
        tasks.ensure_schema(self.con)

    def test_promises_and_copying_the_manager(self):
        for k, (status, by) in enumerate([("done", "auto:sent"), ("done", "sam"), ("dropped", "sam"), ("dropped", "archive")]):
            self.con.execute("INSERT INTO loops(kind, title, status, closed_by, origin_at, fact_type, fact_id, created_at) "
                             "VALUES ('promise', ?, ?, ?, ?, 'commitment', ?, ?)", (f"p{k}", status, by, ago(5), k, ago(5)))
        self.mail("sam.doe@acme.example", ["rae.report@acme.example"], ago(2), cc=["ada.boss@acme.example"])
        d = mirror.build(self.con)
        self.assertIn("Of 3 promises you made in 60 days: 2 done, 1 you dropped.", d["lines"])
        self.assertTrue(any("copied your manager on 1 emails" in x and "Rae Report (1)" in x for x in d["lines"]))

    def pos(self, pid, n):
        for k in range(n):
            self.con.execute("INSERT INTO positions(person_id, subject_type, subject_id, stance, summary, quote, item_id, at, label, created_at) "
                             "VALUES (?, 'initiative', 1, 'concerned', 's', 'the date cannot hold.', ?, ?, 'confirmed', ?)", (pid, 100 + pid * 10 + k, ago(k + 1), ago(1)))

    def test_one_question_for_a_pattern_only(self):
        self.con.execute("INSERT INTO initiatives(id, slug, name, active) VALUES (1, 'plt', 'PLT', 1)")
        self.pos(EXT, 3)                   # outside the people the user works with directly
        self.pos(PEER, 1)                  # a single remark
        self.assertIsNone(mirror.question(self.con))
        self.pos(REP, 2)
        q = mirror.question(self.con)
        self.assertEqual(q["person_id"], REP)
        self.assertIn("2 times this week", q["text"])
        self.assertIn("“the date cannot hold”.", q["text"])

    def test_off_and_reads_only(self):
        before = self.con.total_changes
        mirror.build(self.con)
        self.assertEqual(self.con.total_changes, before)
        self.con.execute("INSERT INTO settings(key, value) VALUES ('dynamics_mirror', 'off')")
        self.assertTrue(mirror.build(self.con)["off"])


if __name__ == "__main__":
    unittest.main()
