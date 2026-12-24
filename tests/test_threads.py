"""One rule says which emails are one thread (assist/threads.py). On a throwaway database.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import json
import tempfile
import unittest
from pathlib import Path

from assist import db, threadparse, threads


class Same(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.con = db.connect(Path(tmp.name) / "t.db")
        self.addCleanup(self.con.close)
        db.migrate(self.con)

    def mail(self, n, subject, frm, to, conv=None):
        at = f"2026-12-{10 + n:02d}T09:00:00Z"
        iid, _ = db.upsert_item(self.con, "outlook.inbox", f"mail:{n}", "mail", at, subject=subject)
        self.con.execute("INSERT INTO mail_messages (item_id, graph_id, folder, conversation_id, from_name, from_address, to_json, cc_json, subject, received_at, body_text, synced_at) "
                         "VALUES (?, ?, 'inbox', ?, 'x', ?, ?, '[]', ?, ?, 'x', ?)", (iid, f"g{n}", conv, frm, json.dumps([{"address": t} for t in to]), subject, at, at))
        return iid

    def test_the_same_words_are_not_the_same_thread(self):
        """24 Dec 2026: two emails titled "After our call", with nobody in common, were read as one thread."""
        a = self.mail(1, "After our call", "ada@example.org", ["me@example.org"])
        self.mail(2, "Re: After our call", "ben@example.org", ["carl@example.org"])
        self.assertEqual(threads.ids(self.con, a, with_people=False), [a])

    def test_a_forward_to_new_people_stays_in_the_thread(self):
        a = self.mail(1, "Budget for the spring event", "ada@example.org", ["me@example.org"])
        b = self.mail(2, "FW: Budget for the spring event", "dee@example.org", ["eve@example.org"])
        self.assertEqual(threads.ids(self.con, a, with_people=False), [a, b])
        self.assertEqual(threads.ids(self.con, a), [a])   # the strict rule: task links, Needs response

    def test_someone_in_common_or_one_conversation(self):
        a = self.mail(1, "Budget for the spring event", "ada@example.org", ["me@example.org"], conv="c1")
        b = self.mail(2, "Re: Budget for the spring event", "ben@example.org", ["ada@example.org"])
        c = self.mail(3, "Another subject altogether", "ben@example.org", [], conv="c1")
        self.assertEqual(threads.ids(self.con, a), [a, b, c])


class Shown(unittest.TestCase):
    """An email's own words as the Inbox shows them (assist/threadparse.py)."""

    def test_paragraphs_stay_and_the_name_under_thanks(self):
        text = "Hi Jo,\n\nTwo questions:\n1. The limits?\n2. The slide?\n\nThanks,\nOwen\n\nOwen Price\nHead of Partners\n+44 20 7946 0000\nowen@example.org"
        self.assertEqual(threadparse.clean(text, "Owen Price"), "Hi Jo,\n\nTwo questions:\n1. The limits?\n2. The slide?\n\nThanks,\nOwen")

    def test_a_signature_without_a_closing_goes_whole(self):
        self.assertEqual(threadparse.clean("See you Monday.\n\nOwen Price\nHead of Partners", "Owen Price"), "See you Monday.")

    def test_outlook_s_empty_line_after_every_line_is_not_a_paragraph(self):
        text = "Hi Jo,\n\n\n\nThe list:\n\n- one\n\n- two\n\n\n\nBest regards,\n\nOwen"
        self.assertEqual(threadparse.clean(text, "Owen Price"), "Hi Jo,\n\nThe list:\n- one\n- two\n\nBest regards,\nOwen")

    def test_every_paragraph_spaced_alike(self):
        self.assertEqual(threadparse.clean("Hi Jo,\n\nThe first thing.\n\nThe second thing.", "Owen Price"), "Hi Jo,\n\nThe first thing.\n\nThe second thing.")


if __name__ == "__main__":
    unittest.main()
