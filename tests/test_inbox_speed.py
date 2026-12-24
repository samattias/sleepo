"""What the Inbox waits for (Sam, 23 Dec 2026: "Speed up the Inbox"): the view every page shares is built with a handful of
queries however many pulls there have been, the list carries only what a row uses, and the sidebar's day is small.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from assist import api, db, views
from assist.routes import mail


class InboxSpeed(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "t.db"
        self.con = db.connect(self.path)
        self.addCleanup(self.con.close)
        db.migrate(self.con)
        for sid in ("outlook.inbox", "acme-kb", "granola"):
            self.con.execute("INSERT OR IGNORE INTO sources(id, system, name) VALUES (?, ?, ?)", (sid, sid, sid))

    def pulls(self, n):
        for i in range(n):
            pid = self.con.execute("INSERT INTO pulls (source_id, note, finished_at) VALUES ('outlook.inbox', ?, ?)",
                                   (f"pull {i}", f"2026-12-{1 + i % 28:02d}T10:{i % 60:02d}:00Z")).lastrowid
            if i % 2:
                self.item(1000 + i, pid, ts=f"2026-12-01T0{i % 9}:00:00Z")

    def item(self, iid, pid=None, sid="outlook.inbox", ts="2026-12-01T09:00:00Z", **f):
        r = {"kind": "mail", "subject": "Hi", "from_name": "Ann Example", "text": "a gist", "url": "https://example.com/1", "noise": 0, **f}
        self.con.execute(f"INSERT INTO items (id, source_id, external_id, ts, pulled_at, pull_id, {', '.join(r)}) VALUES (?, ?, ?, ?, ?, ?, {', '.join('?' * len(r))})",
                         (iid, sid, f"x{iid}", ts, ts, pid, *r.values()))

    def queries(self):
        seen = []
        self.con.set_trace_callback(seen.append)
        try:
            views.bootstrap(self.con)
        finally:
            self.con.set_trace_callback(None)
        return len(seen)

    def test_past_pulls_cost_the_shared_view_nothing(self):
        before = self.queries()
        self.pulls(200)
        self.assertEqual(self.queries(), before)   # it had been one query for each

    def test_a_sources_page_still_lists_each_pull_newest_first(self):
        self.pulls(6)
        t = views.stream(self.con, "outlook.inbox")
        self.assertEqual([x["title"] for x in t], ["pull 5", "pull 3", "pull 1"])   # a pull that stored nothing has no table
        self.assertEqual(t[0]["heading"], "1 items")
        self.assertEqual(t[0]["rows"][0]["c"][1:4], ["Ann Example", "Hi", "a gist"])
        self.assertEqual(t[0]["rows"][0]["l"], [{"label": "open", "url": "https://example.com/1"}])
        self.assertEqual(views.stream(self.con, "granola"), [])
        self.assertEqual(views.stream(self.con, "nothing"), [])

    def rows(self):
        self.con.commit()
        with mock.patch.object(mail, "con", lambda: db.connect(self.path)):
            return {r["id"]: r for r in json.loads(mail.api_mail("inbox", 100).body)}

    def test_the_list_carries_what_a_row_uses_and_no_empty_fields(self):
        self.item(1)
        self.item(2, text="")
        self.con.execute("INSERT INTO mail_messages (item_id, graph_id, folder, from_address, to_json, cc_json, preview, is_read, has_attachments, received_at, synced_at) "
                         "VALUES (2, 'g2', 'inbox', 'ann@example.com', ?, ?, 'the preview', 0, 1, '2026-12-01T09:00:00Z', 'x')",
                         (json.dumps([{"name": "Bo Example", "address": "bo@example.com"}]), json.dumps([{"address": "cy@example.com"}])))
        got = self.rows()
        self.assertEqual(got[1], {"id": 1, "ts": "2026-12-01T09:00:00Z", "from_name": "Ann Example", "subject": "Hi", "preview": "a gist"})
        self.assertEqual(got[2]["to"], ["Bo Example", "cy@example.com"])
        self.assertEqual(got[2]["preview"], "the preview")
        self.assertEqual(got[2]["is_read"], 0)        # unread is a 0 and must arrive
        self.assertEqual(got[2]["has_attachments"], 1)
        self.assertNotIn("web_link", got[2])

    def test_read_mail_is_not_sent_as_unread(self):
        self.item(3)
        self.con.execute("INSERT INTO mail_messages (item_id, graph_id, folder, is_read, received_at, synced_at) VALUES (3, 'g3', 'inbox', 1, 'x', 'x')")
        self.assertEqual(self.rows()[3]["is_read"], 1)

    def test_the_day_every_page_reads_has_no_pull_history(self):
        self.pulls(20)
        with mock.patch.object(api, "snapshot", lambda: views.bootstrap(self.con)):
            d = json.loads(api.api_today().body)
        self.assertNotIn("coverage", d)
        self.assertIn("calendar_today", d)


if __name__ == "__main__":
    unittest.main()
