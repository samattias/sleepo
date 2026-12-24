"""Knowledge › Summary (assist/knowledge_summary.py; Sam, 16 Dec 2026): everything SleePO holds, counted by kind, with what
each is made of and how much came in this week. The numbers follow the rules the pages and the sidebar use (personal
meetings out, summary-only chat rows out, links by the display rule), and building the page writes nothing.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from assist import db, entities, knowledge_summary


def ago(days):
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


class Summary(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "t.db"
        self.con = db.connect(self.path)
        self.addCleanup(self.con.close)
        db.migrate(self.con)
        p = mock.patch.object(entities, "thresholds", return_value={})   # never the live database's settings
        p.start(); self.addCleanup(p.stop)
        c = self.con
        for sid in ("outlook.inbox", "outlook.sent", "teams", "slack", "granola", "calendar", "sharepoint", "local", "acme-kb", "public-docs"):
            c.execute("INSERT OR IGNORE INTO sources(id, system, name) VALUES (?, ?, ?)", (sid, sid, sid))
        rows = [  # id, source, kind, ts, noise
            (1, "outlook.inbox", "mail", ago(2), 0), (2, "outlook.inbox", "mail", ago(40), 1), (3, "outlook.sent", "sent", ago(1), 0),
            (10, "teams", "chat", ago(1), 0), (11, "teams", "chat", ago(20), 0), (12, "slack", "channel", ago(3), 0),
            (13, "teams", "chat", ago(2), 0),   # an old summary-only row: no chat_messages row, not counted
            (20, "granola", "note", ago(3), 0), (21, "granola", "note", ago(30), 0), (22, "granola", "note", ago(1), 0),
            (30, "calendar", "event", ago(3), 0), (31, "calendar", "event", ago(4), 1),
            (40, "sharepoint", "doc", ago(2), 0), (41, "local", "doc", ago(50), 0), (42, "acme-kb", "doc", ago(60), 0), (43, "public-docs", "doc", ago(60), 0),
        ]
        c.executemany("INSERT INTO items (id, source_id, external_id, kind, ts, pulled_at, noise) VALUES (?, ?, ?, ?, ?, ?, ?)",
                      [(i, s, f"x{i}", k, ts, ts, n) for i, s, k, ts, n in rows])
        c.executemany("INSERT INTO mail_messages (item_id, graph_id, folder, conversation_id, received_at, synced_at) VALUES (?, ?, ?, ?, ?, ?)",
                      [(i, f"g{i}", "inbox", conv, ts, ts) for i, conv, ts in ((1, "t1", ago(2)), (2, "t2", ago(40)), (3, "t1", ago(1)))])
        c.execute("INSERT INTO mail_attachments (item_id, graph_id, name, is_inline) VALUES (1, 'a1', 'deck.pptx', 0)")
        c.execute("INSERT INTO mail_attachments (item_id, graph_id, name, is_inline) VALUES (1, 'a2', 'logo.png', 1)")
        c.executemany("INSERT INTO chat_messages (item_id, source_id, external_id, conversation_id, conversation_kind, sent_at) VALUES (?, ?, ?, ?, ?, ?)",
                      [(10, "teams", "c10", "a", "dm", ago(1)), (11, "teams", "c11", "a", "dm", ago(20)), (12, "slack", "c12", "b", "channel", ago(3))])
        c.executemany("INSERT INTO meetings (id, note_item_id, title, starts_at, ends_at, status) VALUES (?, ?, ?, ?, ?, ?)",
                      [(1, 20, "Pricing", ago(3), (datetime.now(timezone.utc) - timedelta(days=3) + timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ"), "analysed"),
                       (2, 21, "Roadmap", ago(30), None, "digested"), (3, 22, "Personal sync", ago(1), None, "personal")])
        c.executemany("INSERT INTO people (id, name, is_me, affiliation) VALUES (?, ?, ?, ?)",
                      [(1, "Me", 1, "employee"), (2, "Gray", 0, "employee"), (3, "Reese", 0, "partner"), (4, "Someone", 0, None)])
        c.executemany("INSERT INTO mentions (ref_type, ref_id, entity_type, entity_id, confidence, source, verdict) VALUES (?, ?, ?, ?, ?, ?, ?)",
                      [("item", 1, "person", 2, 0.9, "entities", None), ("item", 3, "person", 2, 0.3, "entities", None),
                       ("item", 10, "person", 3, 0.95, "entities", "rejected"), ("item", 20, "initiative", 1, 0.4, "claude", "confirmed")])
        c.commit()

    def build(self):
        return knowledge_summary.build(self.con)

    def tile(self, d, key):
        return next(t for g in d["groups"] for t in g["tiles"] if t["key"] == key)

    def parts(self, t):
        return {p["label"]: p["n"] for p in t["parts"]}

    def test_conversations(self):
        d = self.build()
        mail = self.tile(d, "mail")
        self.assertEqual((mail["n"], mail["new"]), (3, 2))
        self.assertEqual(self.parts(mail), {"received": 2, "sent": 1, "threads": 2})
        self.assertIn("1 automated or noise", mail["note"])
        msgs = self.tile(d, "messages")
        self.assertEqual((msgs["n"], msgs["new"]), (3, 2), "summary-only chat rows are not messages")
        self.assertEqual(self.parts(msgs), {"Teams": 2, "Slack": 1, "conversations": 2})
        meet = self.tile(d, "meetings")
        self.assertEqual((meet["n"], meet["new"]), (2, 1), "personal meetings are out of scope")
        self.assertEqual(self.parts(meet).get("calendar events"), 1, "noise events are not counted")
        self.assertEqual(self.parts(meet).get("hours"), 1)   # 30 minutes, rounded
        self.assertEqual(meet["to"], "/meetings")

    def test_relationships_and_links(self):
        d = self.build()
        people = self.tile(d, "people")
        self.assertEqual(people["n"], 3, "the user is not one of their own people")
        self.assertEqual(self.parts(people), {"colleagues": 1, "at partners": 1, "not classified yet": 1})
        links = self.tile(d, "links")
        # shown: the confident one and the confirmed one; not the weak one, never the rejected one
        self.assertEqual(links["n"], 2)
        self.assertEqual(self.parts(links), {"to people": 1, "to bets": 1})
        self.assertEqual(links["to"], "/explore/graph")

    def test_documents(self):
        d = self.build()
        files, att, ref = (self.tile(d, k) for k in ("files", "attachments", "reference"))
        self.assertEqual((files["n"], files["new"]), (2, 1))   # SharePoint (2 days ago) and a local file (50 days)
        self.assertEqual((att["n"], att["new"]), (1, 1), "a picture inside an email is not an attachment")
        self.assertEqual(self.parts(ref), {"knowledge base notes": 1, "product docs pages": 1})
        self.assertEqual(d["total"], 3 + 3 + 2 + 2 + 1 + 2)
        self.assertTrue(d["first"].startswith(ago(40)[:10]), "since the oldest email or meeting")

    def test_reads_only(self):
        before = self.con.total_changes
        mtime = self.path.stat().st_mtime_ns
        self.build()
        self.assertEqual(self.con.total_changes, before)
        self.assertEqual(self.path.stat().st_mtime_ns, mtime)

    def test_empty_database(self):
        c = db.connect(Path(self.tmp.name) / "empty.db")
        self.addCleanup(c.close)
        db.migrate(c)
        d = knowledge_summary.build(c)
        self.assertEqual(d["total"], 0)
        self.assertTrue(all(t["parts"] == [] or all(p["n"] for p in t["parts"]) for g in d["groups"] for t in g["tiles"]))


if __name__ == "__main__":
    unittest.main()
