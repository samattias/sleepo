"""Actions from reading the room (assist/room_actions.py): a concern on a heavy bet with no exchange since becomes one
suggestion (pre-wire), an exchange after it stops it, a concern in a recent meeting asks to close the loop, nothing is
suggested twice, at most two a run, and a dry run stores nothing.
On a throwaway database; no model. Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import unittest

from assist import positions, room_actions, tasks
from test_dynamics import Base, ago, REP, PEER


class Room(Base):
    def setUp(self):
        super().setUp()
        positions.ensure_schema(self.con)
        tasks.ensure_schema(self.con)
        self.con.execute("INSERT INTO initiatives(id, slug, name, weight, active) VALUES (7, 'plt', 'PLT', 5, 1)")
        self.con.execute("INSERT INTO initiatives(id, slug, name, weight, active) VALUES (8, 'misc', 'Misc', 2, 1)")
        self.con.execute("INSERT INTO items(id, source_id, external_id, kind, ts, subject, text, pulled_at) VALUES (900, 'granola', 'n9', 'note', ?, 'PLT', 'x', ?)", (ago(1), ago(0)))
        self.con.execute("INSERT INTO meetings(id, note_item_id, title, starts_at, status) VALUES (9, 900, 'PLT review', ?, 'analysed')", (ago(1),))
        self.con.commit()

    def pos(self, pid, ini, stance, days, meeting=True):
        self.con.execute("INSERT INTO positions(person_id, subject_type, subject_id, stance, summary, quote, meeting_id, t, item_id, at, label, created_at) "
                         "VALUES (?, 'initiative', ?, ?, 'said the date cannot hold', 'the date cannot hold without two engineers', ?, 60, ?, ?, 'likely', ?)",
                         (pid, ini, stance, 9 if meeting else None, None if meeting else 555, ago(days), ago(days)))

    def test_concern_without_an_exchange_since(self):
        self.pos(REP, 7, "concerned", 1)
        got = room_actions.suggest(self.con, log=lambda *_: None)
        self.assertEqual(len(got), 1)                         # the same person and bet: one suggestion, the concern first
        self.assertTrue(got[0]["title"].startswith("Answer Rae's concern"))
        self.assertEqual(self.con.execute("SELECT status, origin, initiative_id FROM tasks").fetchone()[:], ("suggested", "room", 7))
        self.assertEqual(room_actions.suggest(self.con, log=lambda *_: None), [])   # never twice

    def test_an_exchange_after_it_stops_it(self):
        self.pos(REP, 7, "opposes", 6)
        sent = self.mail("sam.doe@acme.example", ["rae.report@acme.example"], ago(2), subject="PLT")
        for ent, eid, role in (("initiative", 7, "filed"), ("person", REP, "to")):
            self.con.execute("INSERT INTO mentions(ref_type, ref_id, entity_type, entity_id, confidence, role) VALUES ('item', ?, ?, ?, 0.95, ?)", (sent, ent, eid, role))
        self.assertEqual(room_actions.prewire(self.con), [])

    def test_light_bets_and_support_ask_nothing(self):
        self.pos(REP, 8, "opposes", 5, meeting=False)        # a light bet
        self.pos(PEER, 7, "supports", 5, meeting=False)       # support needs no pre-wire
        self.assertEqual(room_actions.prewire(self.con), [])

    def test_at_most_two_and_dry_stores_nothing(self):
        for pid in (REP, PEER):
            self.pos(pid, 7, "concerned", 1)
        self.con.execute("INSERT INTO people(id, name, manager_id) VALUES (20, 'Noel Third', 1)")
        self.pos(20, 7, "opposes", 1)
        got = room_actions.suggest(self.con, log=lambda *_: None, dry=True)
        self.assertEqual(len(got), 2)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM tasks").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
