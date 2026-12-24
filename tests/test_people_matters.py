"""What was said about somebody's job, health or pay reaches a draft only when everyone it goes to was there
(assist/people_matters.py; 24 Dec 2026). Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from assist import db, lookup, people_matters as P

ME = "ada.lee@northwind.example"


def ago(days):
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


class Words(unittest.TestCase):
    def test_matters_about_people_and_business_that_only_sounds_like_it(self):
        for t in ("Omar is on sick leave until May", "her last day will be the 4th", "a salary review for Ben", "between us: keep this confidential",
                  "his departure and who takes over", "Son arrêt de travail est prolongé", "Interim manager for the team", "the skills gap analysis starts Monday",
                  "Please keep this between you and Mia until Monday", "Please do not share the figures with anyone yet", "The merger is not yet announced"):
            self.assertTrue(P.about(t), t)
        for t in ("a performance issue in the web client", "the notice period in the contract is 90 days", "about 2 days' median salary for an analyst", "departure of the 09:40 train",
                  "termination for convenience", "the average salary cost per process", "This email and any files transmitted with it are confidential",
                  "The API is not public", "Please share this with anyone who needs it", "Keep the gap between the two boxes"):
            self.assertFalse(P.about(t), t)

    def test_notes_lose_the_part_about_it(self):
        notes = "### Roadmap\n- Ship the export in May\n\n### Team\n- Omar is on sick leave\n- Leo covers\n\n### Pricing\n- 40 a seat"
        self.assertEqual(P.without(notes), "### Roadmap\n- Ship the export in May\n\n### Pricing\n- 40 a seat")
        self.assertEqual(P.without("Ship in May.\n\nOmar is on sick leave.\n\n40 a seat."), "Ship in May.\n\n40 a seat.")
        self.assertEqual(P.without("Nothing of the kind."), "Nothing of the kind.")
        turns = [f"turn {i}" for i in range(30)]; turns[15] = "Omar's sick leave runs until May"
        left = P.without_turns(turns)
        self.assertEqual((len(left), "turn 8" in left, "turn 9" in left, "turn 22" in left), (30 - 13, True, False, True))


class Judged(unittest.TestCase):
    """A line in ordinary meeting notes ("Ben: performance and exit"): no single word gives it away, it names somebody and says
    how they do or what is planned for them."""
    NAMES = P.re.compile(r"(?<!\w)(?:Ben Okoye|Ben|Mia|(?i:" + P.SOMEBODY + r"))(?!\w)")

    def test_what_is_said_about_somebody_goes_and_the_work_stays(self):
        notes = ("### Ben: Performance and Exit\n- No assigned work since May\n  - Keep an eye on it\n\n"
                 "### Roadmap\n- Mia ships the export in May\n- Ben is not contributing to the redesign\n  - Third week in a row\n- The importer replaces the old one\n- Pricing goes to the board\n- Tests run at night\n\n"
                 "### Team restructuring\n- Two groups become one\n\n"
                 "### Next Steps\n- **Write the job description for Ben's replacement**\n- **Send the deck** (Mia)")
        self.assertEqual(P.without(notes, self.NAMES),
                         "### Roadmap\n- Mia ships the export in May\n- The importer replaces the old one\n- Pricing goes to the board\n- Tests run at night\n\n### Next Steps\n- **Send the deck** (Mia)")

    def test_lines_about_somebody_and_lines_about_the_work(self):
        for t in ("Ben not engaging with the new team", "Mia's departure and who covers", "Could replace or supplement Ben", "He is frustrated with the pace", "Agreed the Ben hire for March", "Ben has ideas but lacks product depth"):
            self.assertTrue(P.judges(t, self.NAMES), t)
        for t in ("The export is not responding", "Replace the old logo", "Ben ships the export", "Mia sends the contract", "frustrated customers want a fix"):
            self.assertFalse(P.judges(t, self.NAMES), t)
        self.assertTrue(P.judges("Our lawyers told Ben to wait", self.NAMES))
        self.assertFalse(P.judges("Our lawyers told Ben to wait", self.NAMES, mail=True))   # in an email that is business
        self.assertTrue(P.about("Ada_Lee_2026_Compensation_Plan.pdf"))


class Screened(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.con = c = db.connect(Path(self.tmp.name) / "t.db")
        db.migrate(c)
        c.execute("INSERT OR IGNORE INTO sources(id, system, name) VALUES ('outlook.inbox','outlook','i'), ('teams','teams','t'), ('granola','granola','g')")
        c.executemany("INSERT INTO people(id, name, is_me) VALUES (?,?,?)", [(1, "Ada Noel", 1), (2, "Ben Okoye", 0), (3, "Mia Lind", 0), (4, "Omar Haddad", 0)])
        c.executemany("INSERT INTO people_aliases VALUES (?,?)", [("ben@x.example", 2), ("ben.okoye@x.example", 2), ("mia@x.example", 3), ("omar@x.example", 4)])
        self.n = 0

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def item(self, kind, src, subject, text, retention="general"):
        self.n += 1
        self.con.execute("INSERT INTO items(id, source_id, external_id, kind, ts, subject, text, pulled_at, retention) VALUES (?,?,?,?,?,?,?,?,?)",
                         (self.n, src, f"x{self.n}", kind, ago(2), subject, text, ago(0), retention))
        return self.n

    def mail(self, frm, to, cc, subject, text):
        i = self.item("mail", "outlook.inbox", subject, None)
        self.con.execute("INSERT INTO mail_messages(item_id, graph_id, folder, from_address, from_name, to_json, cc_json, subject, body_text, received_at, synced_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                         (i, f"g{i}", "inbox", frm, frm.split("@")[0], json.dumps([{"address": a} for a in to]), json.dumps([{"address": a} for a in cc]), subject, text, ago(2), ago(0)))
        return i

    def linked(self, iid, role, *people):
        for p in people:
            self.con.execute("INSERT INTO mentions(ref_type, ref_id, entity_type, entity_id, confidence, source, role, updated_at) VALUES ('item',?,'person',?,1.0,'entities',?,?)", (iid, p, role, ago(0)))

    def test_an_email_about_it_is_for_those_who_were_on_it(self):
        hr = self.mail("mia@x.example", [ME, "ben@x.example"], [], "Team", "Omar's sick leave runs until May.")
        plain = self.mail("mia@x.example", [ME], [], "Export", "The export ships in May.")
        for readers, hidden in ((["ben.okoye@x.example"], False),        # Ben's other address: the same person
                                (["ben@x.example", "mia@x.example", ME], False), (["omar@x.example"], True), (["ben@x.example", "omar@x.example"], True), ([], True)):
            with self.subTest(readers):
                s = P.Screen(self.con, readers)
                self.assertEqual((s.hides(hr), s.hides(plain)), (hidden, False))

    def test_a_chat_and_a_meeting(self):
        c = self.item("chat", "teams", None, "Omar resigned this morning"); self.linked(c, "dm", 2)
        n = self.item("note", "granola", "Weekly", "x"); self.linked(n, "attendee", 2)
        ben, mia = P.Screen(self.con, ["ben@x.example"]), P.Screen(self.con, ["mia@x.example"])
        self.assertEqual((ben.hides(c), mia.hides(c)), (False, True))
        notes = "### Plan\n- Ship\n\n### Team\n- Omar resigned"
        self.assertEqual((ben.notes(n, notes), mia.notes(n, notes)), (notes, "### Plan\n- Ship"))
        for title in ("Omar's performance review", "Hiring budget and team restructuring with Ben"):   # named so, it is about people throughout
            named = self.item("note", "granola", title, "x"); self.linked(named, "attendee", 2)
            self.assertEqual((ben.hides(named), mia.hides(named), mia.notes(named, "- Ship in May")), (False, True, ""))
        said = self.mail("ben@x.example", [ME], [], "Q3", "We go on with replacing Omar in January.")
        self.assertEqual((ben.hides(said), mia.hides(said)), (False, True))

    def test_a_profile_in_a_draft(self):
        """A draft to somebody never holds what the user noted about how they are judged or what is planned for them."""
        u1, u2 = "30955309-3414-2789-4074-330912114551", "10541145-4551-2073-1203-570643355851"
        a = self.item("note", "granola", "1:1 with Ben", "x"); self.linked(a, "attendee", 2)
        b = self.item("note", "granola", "1:1 with Mia", "x"); self.linked(b, "attendee", 3)
        self.con.execute("UPDATE items SET url='https://notes.granola.ai/d/' || ? WHERE id=?", (u1, a))
        self.con.execute("UPDATE items SET url='https://notes.granola.ai/d/' || ? WHERE id=?", (u2, b))
        md = (f"# Ben Okoye\n## Owns\n- The export and its roadmap\n## Open threads with Ada\n- [ ] Pricing table · [Granola](https://notes.granola.ai/d/{u1})\n- Role under review; legal engaged.\n"
              f"## How they work / what they care about\n- Wants one master document\n- Seen as slow to answer\n## Recent interactions\n- 2 May: showed the prototype · [Granola](https://notes.granola.ai/d/{u1})\n"
              f"- 1 May: Mia expects them to miss the date · [Granola](https://notes.granola.ai/d/{u2})\n- 30 Apr: Per Mia, no answer yet\n## Health\n- On sick leave in June")
        got = P.profile_notes(self.con, 2, md)
        self.assertEqual([x.split(" · ")[0] for x in got.splitlines() if x.startswith("-")], ["- The export and its roadmap", "- [ ] Pricing table", "- Wants one master document", "- 2 May: showed the prototype"])
        self.assertNotIn("Health", got)   # no heading over nothing
        self.assertEqual(P.trimmed("The bet is on track. Omar's sick leave ends in May. Next: ship."), "The bet is on track. Next: ship.")

    def test_a_drafts_lookups(self):
        hr = self.mail("mia@x.example", [ME], [], "Team", "Omar's sick leave runs until May.")
        self.assertIn("nothing to read", lookup.Desk(self.con, readers=["omar@x.example"]).read(f"e-{hr}"))
        self.assertIn("nothing to read", lookup.Desk(self.con).read(f"e-{hr}"))                               # nobody named: kept out
        self.assertIn("until May", lookup.Desk(self.con, readers=["mia@x.example"]).read(f"e-{hr}"))
        self.assertIn("until May", lookup.Desk(self.con, private=True).read(f"e-{hr}"))                       # Ask SleePO answers only the user

    def test_told_in_confidence(self):
        """A figure shared with two people stays with them, also when a task came out of it."""
        from assist import loops
        now = ago(0)
        plan = self.mail("mia@x.example", [ME, "ben@x.example"], [], "Budget", "Total of 4M. Please keep this between you and Ben for now.")
        named = self.mail("mia@x.example", [ME], [], "Confidential: new role", "Ideas attached.")
        export = self.mail("mia@x.example", [ME], [], "Export", "The export ships in May.")
        ben, omar = P.Screen(self.con, ["ben@x.example"]), P.Screen(self.con, ["omar@x.example"])
        self.assertEqual([(ben.hides(i), omar.hides(i)) for i in (plan, named, export)], [(False, True), (True, True), (False, False)])
        loops.ensure_schema(self.con)
        self.con.executemany("INSERT INTO commitments(id, kind, title, status, created_at) VALUES (?,'owed_by_me',?,'open',?)", [(1, "Send a first budget", now), (2, "Send the release date", now), (3, "Omar: skills gap analysis", now)])
        self.con.executemany("INSERT INTO fact_sources(fact_type, fact_id, item_id) VALUES ('commitment',?,?)", [(1, plan), (2, export), (3, export)])
        self.con.executemany("INSERT INTO loops(id, kind, title, fact_type, fact_id, person_id, status, created_at) VALUES (?,'promise',?,'commitment',?,3,'open',?)",
                             [(11, "Send a first budget", 1, now), (12, "Send the release date", 2, now), (13, "Omar: skills gap analysis", 3, now)])
        rows = [dict(r) for r in self.con.execute("SELECT * FROM loops ORDER BY id")]
        self.assertEqual([[l["id"] for l in s.register(rows)] for s in (ben, omar)], [[11, 12], [12]])
        todo = [{"title": "Agree next year's budget", "loop_id": 11, "subtasks": []}, {"title": "Ship the export", "sources": [{"item_id": export}], "subtasks": [
            {"title": "Tell the customers", "sources": [{"loop_id": 12}]}, {"title": "Ask what it may cost", "sources": [{"item_id": plan}]}]}]
        self.assertEqual([[(t["title"], [x["title"] for x in t["subtasks"]]) for t in s.tasks(todo)] for s in (ben, omar)],
                         [[("Agree next year's budget", []), ("Ship the export", ["Tell the customers", "Ask what it may cost"])], [("Ship the export", ["Tell the customers"])]])
        hit = lambda ref, title: {"kind": "commitment", "ref": ref, "title": title, "snippet": ""}
        self.assertEqual([omar.hit(hit("t-1", "Send a first budget")), omar.hit(hit("t-2", "Send the release date")), omar.hit(hit("l-13", "Omar: skills gap analysis"))], [True, False, True])
        news = self.mail("mia@x.example", [ME], [], "News", "Ben's salary review is on Monday.\nPlease send the price list.")   # it mentions pay: what it asks for is still business
        self.assertEqual((omar.hides(news), omar.open("Send the price list", [news]), omar.open("Ben's salary review", [news])), (True, True, False))
        d = lookup.Desk(self.con, readers=["omar@x.example"])
        self.assertEqual([d.allowed(ref, title=t) for ref, t in (("l-11", "Send a first budget"), ("t-1", "Send a first budget"), ("l-12", "Send the release date"), ("t-3", "Omar: skills gap analysis"))],
                         [False, False, True, False])
        self.assertTrue(lookup.Desk(self.con, private=True).allowed("l-11", title="Send a first budget"))

    def test_the_calendar_says_busy(self):
        for subject in ("Team changes with Mia", "Export review"):
            i = self.item("event", "teams", subject, None)
            self.con.execute("UPDATE items SET ts=?, payload=? WHERE id=?", (ago(-1), json.dumps({"subject": subject, "attendees": ["Mia Lind"]}), i))
        got = lookup.Desk(self.con, readers=["omar@x.example"]).calendar()
        self.assertEqual((got.count("· busy"), "Team changes" in got, "Export review" in got), (1, False, True))
        self.assertIn("Team changes", lookup.Desk(self.con, readers=["omar@x.example"], private=True).calendar())

    def test_a_hit_in_a_drafts_material(self):
        from assist import relevance
        hr = self.mail("mia@x.example", [ME], [], "Team", "Omar's sick leave runs until May.")
        hits = [{"kind": "email", "ref": f"e-{hr}", "title": "Team", "ts": ago(2), "snippet": "Omar", "url": ""},
                {"kind": "meeting", "ref": "m-9", "title": "Weekly", "ts": ago(2), "snippet": "Omar is on sick leave", "url": ""},
                {"kind": "meeting", "ref": "m-9", "title": "Weekly", "ts": ago(2), "snippet": "The export ships", "url": ""}]
        self.assertEqual(len(relevance._lines(hits, (), 9)), 3)
        self.assertEqual(relevance._lines(hits, (), 9, P.Screen(self.con, ["omar@x.example"])), [f"- meeting · Weekly · {ago(2)[:10]} · The export ships"])


if __name__ == "__main__":
    unittest.main()
