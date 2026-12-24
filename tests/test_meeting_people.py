"""Who was in a recorded meeting (assist/meeting_people.py). Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import json
import tempfile
import unittest
from pathlib import Path

from assist import db, meeting_people


class Candidates(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.con = c = db.connect(Path(self.tmp.name) / "t.db")
        db.migrate(c)
        c.execute("INSERT OR IGNORE INTO sources(id, system, name) VALUES ('granola','granola','g'), ('cal','outlook','c')")
        c.executemany("INSERT INTO people(id, name, is_me) VALUES (?,?,0)", [(2, "Dana Talbot"), (3, "Omar Other"), (4, "Ana Third")])
        c.executemany("INSERT INTO people_aliases VALUES (?,?)", [("dana talbot", 2), ("omar other", 3), ("ana third", 4), ("dana@example.com", 2),
                                                                 ("omar@example.com", 3), ("ana@example.com", 4)])

        def ev(i, subject, people):
            c.execute("INSERT INTO items(id, source_id, external_id, kind, ts, payload, pulled_at) VALUES (?, 'cal', ?, 'event', '2026-12-22T16:00:00Z', ?, 'x')",
                      (i, f"e{i}", json.dumps({"subject": subject, "attendees": people})))
        ev(10, "Planning", ["dana@example.com"])
        ev(11, "Something else at the same time", ["omar@example.com", "ana@example.com"])

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def who(self, speakers, event=10):
        self.con.execute("DELETE FROM meetings")
        self.con.execute("DELETE FROM items WHERE id=1")
        self.con.execute("INSERT INTO items(id, source_id, external_id, kind, ts, payload, pulled_at) VALUES (1, 'granola', 'n', 'note', '2026-12-22T16:01:00Z', ?, 'x')",
                         (json.dumps({"_speakers": speakers}),))
        self.con.execute("INSERT INTO meetings(id, title, note_item_id, event_item_id, starts_at) VALUES (1, 'Planning', 1, ?, '2026-12-22T16:01:00Z')", (event,))
        m = self.con.execute("SELECT * FROM meetings WHERE id=1").fetchone()
        return {c["name"]: c["sources"] for c in meeting_people.candidates(self.con, m).values()}

    def test_a_recording_that_is_its_own_meeting_asks_about_nobody_else(self):
        """24 Dec 2026: a call with two colleagues asked whether six people invited elsewhere at that time had been there."""
        self.assertEqual(set(self.who({"Dana Talbot": 40})), {"Dana Talbot"})

    def test_without_that_the_meeting_beside_it_is_still_a_guess(self):
        self.assertEqual(set(self.who({})), {"Dana Talbot", "Omar Other", "Ana Third"})       # nobody named in the recording
        self.assertEqual(self.who({"Omar Other": 30}, event=None)["Ana Third"], ["overlap"])   # matched to nothing


if __name__ == "__main__":
    unittest.main()
