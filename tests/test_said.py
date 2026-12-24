"""What the user said to SleePO before about something (assist/said.py; 24 Dec 2026): found by the thing (every email of a
thread) or by the words, never a deleted conversation, never the one being answered; into a draft only their own words, and
nothing about people matters. Made-up people and companies only.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests -p test_said.py"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import json
import unittest

from assist import chat, lookup, said
from tests.test_lookup import Base, ago


class Said(Base):
    def setUp(self):
        super().setUp()
        self.mail(1, "Can we agree the discount?", subject="Renewal terms", days=5, thread="t1")
        self.mail(2, "Any news on this?", subject="Re: Renewal terms", days=1, thread="t1")
        self.mail(3, "Lunch on Friday?", subject="Lunch", days=1, thread="t3")
        for i, c in ((1, "c1"), (2, "c1"), (3, "c3")):
            self.con.execute("UPDATE mail_messages SET conversation_id=? WHERE item_id=?", (c, i))
        self.con.commit()

    def talk(self, tid, *turns, of=None, title="Renewal terms", days=4, deleted=False):
        self.con.execute("INSERT INTO chat_threads(id, title, created_at, updated_at, draft_of, deleted_at) VALUES (?,?,?,?,?,?)",
                         (tid, title, ago(days), ago(days), f"reply:{of}" if of else None, ago(0) if deleted else None))
        for i, t in enumerate(turns):
            self.con.execute("INSERT INTO chat_turns(thread_id, role, text, created_at) VALUES (?,?,?,?)", (tid, "assistant" if i % 2 else "user", t, ago(days)))
        self.con.commit()

    def test_a_threads_next_email_knows_what_was_said_about_the_last(self):
        self.talk("a", "Push back on the discount, leave the training out", "Draft one", "Shorter", "Draft two", of=1)
        got = said.for_draft(self.con, 2)
        self.assertIn("Push back on the discount, leave the training out", got)
        self.assertNotIn("Shorter", got)      # a quick ask says nothing about the next one
        self.assertNotIn("Draft one", got)    # his words only
        self.assertEqual(said.for_draft(self.con, 3), "")
        self.assertEqual(said.for_draft(self.con, 1), "")   # this very email: its requests already go with its draft

    def test_people_matters_and_deleted_conversations_stay_out(self):
        self.talk("a", "Mention the termination of Leo's contract", "No", of=1)
        self.talk("b", "Offer five percent", "Yes", of=1, deleted=True)
        self.assertEqual(said.for_draft(self.con, 2), "")

    def test_by_the_chip_a_conversation_was_asked_with(self):
        self.talk("a", "What does Ana want here?", "An answer on the discount.")
        self.con.execute("UPDATE chat_turns SET ctx_json=? WHERE thread_id='a' AND role='user'", (json.dumps({"kind": "email", "ref": "1"}),))
        self.assertEqual([d["id"] for d in said.about(self.con, "email", 2)], ["a"])
        self.assertEqual(said.about(self.con, "email", 2, exclude="a"), [])

    def test_by_words(self):
        self.talk("a", "How do we price the renewal for Contoso?", "At list.", title="Contoso renewal")
        self.talk("b", "Plan the offsite", "Here.", title="Offsite")
        self.assertEqual([d["id"] for d in said.matching(self.con, "Contoso renewal price")], ["a"])
        self.assertEqual(said.matching(self.con, "Contoso renewal price", until=ago(9)), [])
        self.assertEqual(said.matching(self.con, "quarterly numbers"), [])

    def test_the_assistant_finds_and_opens_them_the_writer_does_not(self):
        self.talk("abc123", "How do we price the renewal for Contoso?", "At list, 90 a year.\n\n```followups\n[\"Next?\"]\n```", title="Contoso renewal")
        mine = lookup.Desk(self.con, private=True, own=True)
        self.assertIn("[q-abc123]", mine._before("Contoso renewal price"))
        self.assertEqual(mine._before("Contoso renewal price"), "")          # once in an answer
        out = mine.read("q-abc123")
        self.assertIn("At list, 90 a year.", out)
        self.assertNotIn("followups", out)
        here = lookup.Desk(self.con, private=True, own=True)
        here.here = "abc123"
        self.assertEqual(here._before("Contoso renewal price"), "")          # never the conversation it is in
        self.assertNotIn("90 a year", lookup.Desk(self.con).read("q-abc123"))   # not evidence for a draft


if __name__ == "__main__":
    unittest.main()
