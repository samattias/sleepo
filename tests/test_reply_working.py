"""The reply Sam is working on is kept per email (assist/reply_working.py): Use in reply from the chat and his edits survive
leaving the email; an empty text clears it; it is email-derived text, so it goes after RETENTION_DAYS.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from assist import db, reply_working
from assist.retention import RETENTION_DAYS


class Working(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.con = db.connect(Path(self.tmp.name) / "t.db")
        db.migrate(self.con)
        self.con.execute("PRAGMA foreign_keys=OFF")   # the emails themselves are not needed here

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def test_kept_updated_and_cleared(self):
        reply_working.put(self.con, 5, "Hi Ellis,\n\nYes.\n\n-Sam", "replyall", "chat")
        w = reply_working.get(self.con, 5)
        self.assertEqual((w["body"], w["mode"], w["source"]), ("Hi Ellis,\n\nYes.\n\n-Sam", "replyall", "chat"))
        reply_working.put(self.con, 5, "Hi Ellis, yes from Friday.", None, "edit")   # an edit keeps the mode it had
        w = reply_working.get(self.con, 5)
        self.assertEqual((w["mode"], w["source"]), ("replyall", "edit"))
        reply_working.put(self.con, 5, "   ")
        self.assertIsNone(reply_working.get(self.con, 5))

    def test_gone_after_the_retention_period(self):
        reply_working.put(self.con, 6, "text")
        old = (datetime.now(timezone.utc) - timedelta(days=RETENTION_DAYS + 1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.con.execute("UPDATE reply_working SET updated_at=?", (old,))
        self.assertIsNone(reply_working.get(self.con, 6))

    def recommend(self, item, mode, to=()):
        self.con.execute("INSERT INTO reply_predrafts (item_id, status, subject, body, notes, mode, created_at, recipients) "
                         "VALUES (?, 'ok', 'Re: x', 'Recommended', '', ?, '2026-12-16T09:05:00Z', ?)", (item, mode, json.dumps(list(to))))
        self.con.commit()

    def test_a_text_without_a_mode_is_answered_as_recommended(self):
        """23 Dec 2026: a reply-all changed in Ask SleePO came back as Reply, dropping everyone on copy."""
        self.recommend(7, "replyall")
        reply_working.put(self.con, 7, "Shorter.", source="chat")
        self.assertEqual(reply_working.get(self.con, 7)["mode"], "replyall")
        self.con.execute("UPDATE reply_working SET mode=NULL WHERE item_id=7")   # one kept before the fix
        self.assertEqual(reply_working.get(self.con, 7)["mode"], "replyall")
        reply_working.put(self.con, 7, "Shorter.", "reply", "edit")              # his own choice wins, and stays
        reply_working.put(self.con, 7, "Shorter still.", source="chat")
        self.assertEqual(reply_working.get(self.con, 7)["mode"], "reply")

    def test_a_forward_keeps_who_it_goes_to(self):
        self.recommend(8, "forward", ["sam@example.com"])
        reply_working.put(self.con, 8, "Please look at this.", source="chat")
        w = reply_working.get(self.con, 8)
        self.assertEqual((w["mode"], w["recipients"]), ("forward", ["sam@example.com"]))
        reply_working.put(self.con, 8, "Please look at this.", "forward", "edit", ["lee@example.com"])
        reply_working.put(self.con, 8, "Please look.", source="chat")
        self.assertEqual(reply_working.get(self.con, 8)["recipients"], ["lee@example.com"])
        reply_working.put(self.con, 8, "Thanks.", "reply", "edit")   # now a reply: the forward's person is not copied on it
        self.assertEqual(reply_working.get(self.con, 8)["recipients"], [])

    def test_text_changed_while_it_was_written_is_kept(self):
        reply_working.put(self.con, 9, "Before.", "replyall", "edit")
        j = {"item_id": 9, "body": "New version.", "mode": "replyall", "current": "Before.", "shown": "", "kept": "Before.", "asked_at": "2020-01-01T00:00:00Z", "add": []}
        reply_working.put(self.con, 9, "Before, and my own line.", "replyall", "edit")
        self.assertTrue(reply_working.keep_result(self.con, j))
        self.assertEqual(reply_working.get(self.con, 9)["body"], "Before, and my own line.")
        reply_working.put(self.con, 9, "Before.", "replyall", "edit")            # only the save of the text it started from
        self.assertFalse(reply_working.keep_result(self.con, j))
        self.assertEqual(reply_working.get(self.con, 9)["body"], "New version.")

    def test_reading_writes_nothing(self):
        reply_working.put(self.con, 10, "text")
        before = self.con.total_changes
        reply_working.get(self.con, 10), reply_working.get(self.con, 11), reply_working.response(self.con, 11)
        self.assertEqual(self.con.total_changes, before)
        self.assertFalse(self.con.in_transaction)


if __name__ == "__main__":
    unittest.main()
