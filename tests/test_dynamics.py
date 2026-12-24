"""Reading the room (assist/dynamics.py; DESIGN-DYNAMICS.md, Sam, 17 Dec 2026): who it covers and how they relate to the
user, a track record counted only from evidence (never the archive or an expiry), reply times both ways, escalations
(the user's manager or a participant's manager added to a thread), stakeholders of a bet and whether they were consulted,
the audience of a draft, and the block a draft carries leaving out every judgement of reliability.
On a throwaway database; reads only. Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from assist import db, dynamics, entities, speakers


def ago(days, hours=0):
    return (datetime.now(timezone.utc) - timedelta(days=days, hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")


ME, BOSS, PEER, REP, DEEP, EXT = 1, 2, 3, 4, 5, 6


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.con = c = db.connect(Path(self.tmp.name) / "t.db")
        db.migrate(c)
        entities.ensure_schema(c)
        speakers.ensure_schema(c)
        c.execute("INSERT OR IGNORE INTO sources(id, system, name) VALUES ('outlook.inbox','outlook','i'), ('outlook.sent','outlook','s'), "
                  "('granola','granola','g')")
        c.executemany("INSERT INTO people(id, name, is_me, manager_id, title, profile_md) VALUES (?,?,?,?,?,?)", [
            (ME, "Sam Doe", 1, BOSS, "Chief Product Officer", None),
            (BOSS, "Ada Boss", 0, None, "CEO", "# Ada Boss\n## Owns\n- The board and the budget\n"),
            (PEER, "Pat Peer", 0, BOSS, "VP Sales", None),
            (REP, "Rae Report", 0, ME, "VP Engineering", "# Rae Report\n## Owns\n- Platform and releases\n- Headcount (16)\n"),
            (DEEP, "Dee Deep", 0, REP, "Engineer", None),
            (EXT, "Exa Partner", 0, None, "Alliance lead", "# Exa\n## Owns\n- The partnership\n")])
        c.executemany("INSERT INTO people_aliases VALUES (?,?)", [
            ("sam.doe@acme.example", ME), ("ada.boss@acme.example", BOSS), ("pat.peer@acme.example", PEER), ("rae.report@acme.example", REP),
            ("dee.deep@acme.example", DEEP), ("exa@partner.example", EXT), ("ada boss", BOSS), ("pat peer", PEER), ("rae report", REP),
            ("dee deep", DEEP), ("exa partner", EXT)])
        c.commit()
        self.n = 0

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def item(self, src, kind, ts, subject=None):
        self.n += 1
        self.con.execute("INSERT INTO items(id, source_id, external_id, kind, ts, subject, text, pulled_at) VALUES (?,?,?,?,?,?,?,?)",
                         (self.n, src, f"e{self.n}", kind, ts, subject, "x", ago(0)))
        return self.n

    def mail(self, frm, to, ts, cc=(), subject="Budget", conv="c1"):
        mine = frm.startswith("sam.")
        i = self.item("outlook.sent" if mine else "outlook.inbox", "sent" if mine else "mail", ts, subject)
        self.con.execute("INSERT INTO mail_messages(item_id, graph_id, folder, from_address, from_name, to_json, cc_json, subject, conversation_id, "
                         "received_at, sent_at, synced_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                         (i, f"g{i}", "sentitems" if mine else "inbox", frm, frm.split("@")[0], json.dumps([{"address": a} for a in to]),
                          json.dumps([{"address": a} for a in cc]), subject, conv, ts, ts, ago(0)))
        return i


class WhoAndHow(Base):
    def test_relations_and_circle(self):
        rel = {p: dynamics.relation(self.con, p) for p in (BOSS, PEER, REP, DEEP, EXT)}
        self.assertEqual(rel, {BOSS: "manager", PEER: "peer", REP: "report", DEEP: "team", EXT: "external"})
        circ = dynamics.circle(self.con)
        self.assertEqual(set(circ), {BOSS, PEER, REP, EXT})      # manager, peers, reports, anyone with a profile
        self.assertNotIn(ME, circ)

    def test_stake(self):
        s = dynamics.stake(self.con, REP)
        self.assertIn("Platform and releases", s["owns"])
        self.con.execute("INSERT INTO initiatives(slug, name, key_people, active) VALUES ('plt','PLT', ?, 1)", (json.dumps(["Rae Report"]),))
        self.assertEqual(dynamics.stake(self.con, REP)["bets"], ["PLT"])


class TrackRecord(Base):
    def loop(self, status, closed_by=None, due=None, closed_days=None, origin_days=20, activity_days=None):
        self.n += 1
        self.con.execute("INSERT INTO loops(kind, title, person_id, status, closed_by, due, closed_at, origin_at, last_activity_at, fact_type, fact_id, created_at) "
                         "VALUES ('waiting', ?, ?, ?, ?, ?, ?, ?, ?, 'commitment', ?, ?)",
                         (f"t{self.n}", REP, status, closed_by, due, ago(closed_days) if closed_days is not None else None, ago(origin_days),
                          ago(activity_days) if activity_days is not None else None, self.n, ago(origin_days)))

    def test_only_evidence_counts(self):
        self.loop("done", "auto:review", due=ago(10)[:10], closed_days=12)     # on time
        self.loop("done", "sam", due=ago(10)[:10], closed_days=5)              # 5 days late
        self.loop("open", due=ago(3)[:10])                                      # overdue
        self.loop("open", activity_days=25, origin_days=30)                     # silent
        self.loop("dropped", "archive")                                         # says nothing
        self.loop("dropped", "archive:expired")
        t = dynamics.track_record(self.con, REP)
        self.assertEqual((t["n"], t["delivered"], t["late"], t["overdue"], t["silent"]), (4, 2, 1, 1, 1))
        self.assertIn("Of 4 things owed to you", t["line"])
        self.assertIn("1 overdue", t["line"])

    def test_too_few_says_nothing(self):
        self.loop("done", "auto:review")
        self.loop("done", "auto:review")
        self.assertEqual(dynamics.track_record(self.con, REP)["line"], "")


class Replies(Base):
    def test_both_ways(self):
        for k in range(4):
            conv = f"t{k}"
            self.mail("sam.doe@acme.example", ["rae.report@acme.example"], ago(10 + k, 10), subject=f"Plan {k}", conv=conv)
            self.mail("rae.report@acme.example", ["sam.doe@acme.example"], ago(10 + k, 6), subject=f"Re: Plan {k}", conv=conv)   # 4 h later
            self.mail("sam.doe@acme.example", ["rae.report@acme.example"], ago(10 + k, 4), subject=f"Re: Plan {k}", conv=conv)   # 2 h later
        r = dynamics.reply_times(self.con, REP)
        self.assertEqual((r["theirs"], r["mine"]), (4.0, 2.0))
        self.assertIn("they answer your mail in about 4 h", r["line"])

    def test_a_third_party_breaks_nothing(self):
        self.mail("pat.peer@acme.example", ["sam.doe@acme.example"], ago(5))
        self.assertIsNone(dynamics.reply_times(self.con, REP)["theirs"])


class Escalations(Base):
    def test_manager_added(self):
        self.mail("pat.peer@acme.example", ["sam.doe@acme.example"], ago(3), conv="x")
        self.mail("sam.doe@acme.example", ["pat.peer@acme.example"], ago(2), conv="x", subject="Re: Budget")
        last = self.mail("pat.peer@acme.example", ["sam.doe@acme.example"], ago(1), cc=["ada.boss@acme.example"], conv="x", subject="Re: Budget")
        e = dynamics.escalations(self.con, 14)
        self.assertEqual(len(e), 1)
        self.assertEqual(e[0]["item_id"], last)
        self.assertEqual(e[0]["added"][0]["id"], BOSS)
        self.assertIn("your manager", e[0]["line"])
        self.assertIn(last, dynamics.escalation_for(self.con, [last]))

    def test_the_user_adding_someone_is_not_an_escalation(self):
        self.mail("rae.report@acme.example", ["sam.doe@acme.example"], ago(3), conv="y")
        self.mail("sam.doe@acme.example", ["rae.report@acme.example"], ago(2), cc=["ada.boss@acme.example"], conv="y", subject="Re: Budget")
        self.assertEqual(dynamics.escalations(self.con, 14), [])

    def test_a_participants_manager(self):
        self.mail("pat.peer@acme.example", ["sam.doe@acme.example", "dee.deep@acme.example"], ago(3), conv="z")
        self.mail("pat.peer@acme.example", ["sam.doe@acme.example", "dee.deep@acme.example"], ago(1), cc=["rae.report@acme.example"], conv="z",
                  subject="Re: Budget")
        e = dynamics.escalations(self.con, 14)
        self.assertEqual(e[0]["added"][0]["why"], "Dee Deep's manager")


class Bets(Base):
    def test_stakeholders_and_consulted(self):
        self.con.execute("INSERT INTO initiatives(id, slug, name, key_people, active) VALUES (9, 'plt', 'PLT', ?, 1)", (json.dumps(["Rae Report", "Pat Peer"]),))
        sent = self.mail("sam.doe@acme.example", ["rae.report@acme.example"], ago(2), subject="PLT plan")
        self.con.execute("INSERT INTO mentions(ref_type, ref_id, entity_type, entity_id, confidence, role) VALUES ('item', ?, 'initiative', 9, 0.9, 'filed')", (sent,))
        self.con.execute("INSERT INTO mentions(ref_type, ref_id, entity_type, entity_id, confidence, role) VALUES ('item', ?, 'person', ?, 1.0, 'to')", (sent, REP))
        c = {x["id"]: x for x in dynamics.consulted(self.con, 9)}
        self.assertEqual(set(c), {REP, PEER})
        self.assertEqual(c[REP]["last"]["how"], "your email")
        self.assertIsNone(c[PEER]["last"])


class Drafts(Base):
    def test_audience(self):
        a = dynamics.audience(self.con, ["pat.peer@acme.example", "Exa Partner"], ["Ada Boss"], first="Sam")
        self.assertIn("manager_on", a["flags"])
        self.assertIn("boss_and_report", a["flags"])     # the CEO is the peer's manager too
        self.assertIn("mixed", a["flags"])
        self.assertTrue(any("Sam's manager" in ln for ln in a["lines"]))
        self.assertTrue(any("Ada Boss is Pat Peer's manager" in ln for ln in a["lines"]))

    def test_a_draft_never_carries_a_track_record(self):
        for k in range(4):
            self.con.execute("INSERT INTO loops(kind, title, person_id, status, closed_by, origin_at, fact_type, fact_id, created_at) "
                             "VALUES ('waiting', ?, ?, 'done', 'auto:review', ?, 'commitment', ?, ?)", (f"t{k}", REP, ago(5), k, ago(5)))
        brief = dynamics.block(self.con, [REP], "briefs")
        draft = dynamics.block(self.con, [REP], "drafts")
        self.assertIn("things owed to you", brief)
        self.assertNotIn("things owed", draft)
        self.assertIn("Platform and releases", draft)
        self.assertIn("never a judgement of character", draft)

    def test_reads_only(self):
        before = self.con.total_changes
        dynamics.circle(self.con); dynamics.escalations(self.con); dynamics.block(self.con, [REP, BOSS, EXT], "briefs")
        dynamics.audience(self.con, ["pat.peer@acme.example"], [])
        self.assertEqual(self.con.total_changes, before)


if __name__ == "__main__":
    unittest.main()
