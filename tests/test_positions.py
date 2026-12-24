"""Where people stand (assist/positions.py; DESIGN-DYNAMICS.md phase 2): a position is kept only when its quote is word for
word in that speaker's own turn (or their own message), the subject is a listed bet or topic, the person is in the circle
and not the user, and the summary names no feeling or trait; meetings and messages are read once; the user's cross is
final; a position goes with its message; reads write nothing.
On a throwaway database with a stub model; nothing is sent. Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from assist import db, entities, lineage, positions, speakers


def ago(days):
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


ME, BOSS, REP, OUT = 1, 2, 3, 4
T = {"title": "PLT review", "turns": [
    {"t": 10, "end": 40, "me": True, "speaker": None, "lines": ["Can we hold the February date for the agent runtime?"]},
    {"t": 45, "end": 90, "me": False, "speaker": "Rae Report", "lines": ["Honestly the February date cannot hold unless two engineers move from mining."]},
    {"t": 95, "end": 120, "me": False, "speaker": "Ada Boss", "lines": ["I want the board deck to show the runtime in February regardless."]},
]}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.con = c = db.connect(Path(self.tmp.name) / "t.db")
        db.migrate(c)
        entities.ensure_schema(c)
        speakers.ensure_schema(c)
        positions.ensure_schema(c)
        c.execute("INSERT OR IGNORE INTO sources(id, system, name) VALUES ('outlook.inbox','outlook','i'), ('granola','granola','g')")
        c.executemany("INSERT INTO people(id, name, is_me, manager_id, profile_md) VALUES (?,?,?,?,?)", [
            (ME, "Sam Doe", 1, BOSS, None), (BOSS, "Ada Boss", 0, None, None), (REP, "Rae Report", 0, ME, None), (OUT, "Ola Outside", 0, None, None)])
        c.execute("INSERT INTO initiatives(id, slug, name, goal, active, match_regex) VALUES (7, 'plt', 'PLT', 'The agentic foundation', 1, 'PLT|runtime')")
        c.execute("INSERT INTO items(id, source_id, external_id, kind, ts, subject, text, pulled_at) VALUES (100, 'granola', 'n1', 'note', ?, 'PLT review', 'x', ?)",
                  (ago(2), ago(0)))
        c.execute("INSERT INTO meetings(id, note_item_id, title, starts_at, status) VALUES (5, 100, 'PLT review', ?, 'analysed')", (ago(2),))
        for name, pid, me in (("Sam Doe", ME, 1), ("Rae Report", REP, 0), ("Ada Boss", BOSS, 0)):
            c.execute("INSERT INTO meeting_speakers(meeting_id, name, person_id, is_me, words, turns, share) VALUES (5, ?, ?, ?, 80, 1, 0.3)", (name, pid, me))
        c.commit()
        p = mock.patch.object(speakers, "transcript", lambda con, mid: T if mid == 5 else None)
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()


def model(entries):
    return lambda p: json.dumps({"positions": entries})


class Meetings(Base):
    def test_only_quotes_at_their_own_turn(self):
        subj = positions.subjects(self.con)
        good = {"name": "Rae Report", "subject": "B7", "stance": "concerned", "summary": "said the February date cannot hold without two engineers",
                "quote": "the February date cannot hold unless two engineers move", "t": "00:50"}
        wrong_turn = dict(good, name="Ada Boss")                                       # Rae's words given to Ada
        feeling = dict(good, summary="was frustrated about the February date")
        unknown = dict(good, subject="B99")
        me_too = dict(good, name="Sam Doe", quote="Can we hold the February date for the agent runtime", t="00:15")
        kept, dropped = positions.check_meeting(T, {"Rae Report", "Ada Boss"}, {"positions": [good, wrong_turn, feeling, unknown, me_too]}, "Sam Doe", subj)
        self.assertEqual([k["name"] for k in kept], ["Rae Report"])
        self.assertEqual(sum(dropped.values()), 4)

    def test_the_database_is_free_while_a_meeting_is_read(self):
        """24 Dec 2026: a meeting with no transcript left a write open, and the next one's model run held the database."""
        self.con.execute("INSERT INTO meetings(id, title, starts_at, status) VALUES (6, 'No transcript', ?, 'analysed')", (ago(1),))
        self.con.execute("INSERT INTO meeting_speakers(meeting_id, name, person_id, is_me, words, turns, share) VALUES (6, 'Rae Report', ?, 0, 80, 1, 0.3)", (REP,))
        self.con.commit()
        seen = []

        def run(p):
            seen.append(self.con.in_transaction)
            return json.dumps({"positions": []})
        positions.from_meetings(self.con, run_model=run, log=lambda *_: None)
        self.assertEqual(seen, [False])

    def test_read_once_and_stored_as_likely(self):
        calls = []
        entry = {"name": "Ada Boss", "subject": "B7", "stance": "asks", "summary": "asked for the runtime to be in the board deck for February",
                 "quote": "I want the board deck to show the runtime in February regardless", "t": "01:40"}

        def run(p):
            calls.append(p)
            self.assertIn("<transcript>", p)          # the transcript is an untrusted block
            self.assertNotIn("Ola Outside", p)          # only people in the circle are listed
            return json.dumps({"positions": [entry]})
        self.assertEqual(positions.from_meetings(self.con, run_model=run, log=lambda *_: None), 1)
        self.assertEqual(positions.from_meetings(self.con, run_model=run, log=lambda *_: None), 0)   # read once
        self.assertEqual(len(calls), 1)
        r = self.con.execute("SELECT * FROM positions").fetchone()
        self.assertEqual((r["person_id"], r["stance"], r["label"], r["meeting_id"], r["t"]), (BOSS, "asks", "likely", 5, 95))

    def test_moved_and_the_users_cross_is_final(self):
        a = {"name": "Rae Report", "subject": "B7", "stance": "concerned", "summary": "said the February date cannot hold without two engineers",
             "quote": "the February date cannot hold unless two engineers move", "t": "00:50"}
        positions.from_meetings(self.con, run_model=model([a]), log=lambda *_: None)
        self.con.execute("INSERT INTO positions(person_id, subject_type, subject_id, stance, summary, quote, item_id, at, label, created_at) "
                         "VALUES (?, 'initiative', 7, 'supports', 'backed the plan', 'we can do this by February', 999, ?, 'confirmed', ?)", (REP, ago(20), ago(20)))
        s = positions.for_subject(self.con, "initiative", 7)
        self.assertEqual(s[0]["stance"], "concerned")
        self.assertEqual(s[0]["moved"]["from"], "supports")
        self.assertIn("moved from supports", positions.line(s[0]))
        self.assertTrue(positions.set_verdict(self.con, s[0]["id"], "wrong"))
        self.assertEqual(positions.for_subject(self.con, "initiative", 7)[0]["stance"], "supports")

    def test_lines_by_topic(self):
        a = {"name": "Rae Report", "subject": "B7", "stance": "concerned", "summary": "said the February date cannot hold without two engineers",
             "quote": "the February date cannot hold unless two engineers move", "t": "00:50"}
        positions.from_meetings(self.con, run_model=model([a]), log=lambda *_: None)
        self.assertTrue(positions.lines(self.con, [REP], "PLT steering"))
        self.assertEqual(positions.lines(self.con, [REP], "Holiday party"), [])


class Messages(Base):
    def setUp(self):
        super().setUp()
        c = self.con
        c.execute("INSERT INTO items(id, source_id, external_id, kind, ts, subject, text, pulled_at) VALUES (200, 'outlook.inbox', 'm1', 'mail', ?, 'PLT plan', 'x', ?)",
                  (ago(1), ago(0)))
        c.execute("INSERT INTO mail_messages(item_id, graph_id, folder, from_address, subject, body_text, synced_at) VALUES (200, 'g200', 'inbox', 'rae@x.example', "
                  "'PLT plan', 'Sam, I would rather we move the runtime to March and keep mining stable until then. Thanks, Rae', ?)", (ago(0),))
        c.execute("INSERT INTO mentions(ref_type, ref_id, entity_type, entity_id, confidence, role) VALUES ('item', 200, 'initiative', 7, 0.9, 'filed')")
        c.execute("INSERT INTO mentions(ref_type, ref_id, entity_type, entity_id, confidence, role) VALUES ('item', 200, 'person', ?, 1.0, 'from')", (REP,))
        c.commit()

    def test_written_and_confirmed_then_gone_with_the_mail(self):
        e = {"name": "Rae Report", "subject": "B7", "stance": "proposes", "summary": "proposed moving the runtime to March",
             "quote": "move the runtime to March and keep mining stable", "ref": "E200"}
        fake = {"name": "Rae Report", "subject": "B7", "stance": "opposes", "summary": "refused the plan", "quote": "this plan will never work at all", "ref": "E200"}
        self.assertEqual(positions.from_messages(self.con, run_model=model([e, fake]), log=lambda *_: None), 1)
        r = self.con.execute("SELECT label, item_id FROM positions").fetchone()
        self.assertEqual((r["label"], r["item_id"]), ("confirmed", 200))
        self.assertEqual(positions.from_messages(self.con, run_model=model([e]), log=lambda *_: None), 0)   # read once
        lineage.forget_items(self.con, [200])
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM positions").fetchone()[0], 0)

    def test_reads_write_nothing(self):
        before = self.con.total_changes
        positions.for_subject(self.con, "initiative", 7)
        positions.for_person(self.con, REP)
        positions.lines(self.con, [REP, BOSS], "PLT")
        self.assertEqual(self.con.total_changes, before)


if __name__ == "__main__":
    unittest.main()
