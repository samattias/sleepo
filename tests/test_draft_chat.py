"""The conversation behind a draft (assist/draft_chat.py; Sam, 26 Nov 2026: Revise and Write new "create a chat in the
assistant, although without showing it", so he sees what he asked and can pick the conversation up in Ask SleePO). On a
throwaway database and workspace folder; no model call, nothing in the live jobs/ folder (the job stores are faked).
Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from assist import chat, claude_open, db, draft_chat, new_mail, replies, reply_working


class FakeJobs:
    def __init__(self):
        self.jobs, self.n = {}, 0

    def start(self, data, args, prompt=None, cwd=None):
        self.n += 1
        jid = f"j{self.n}"
        self.jobs[jid] = {**data, "running": True}
        return jid

    def get(self, jid):
        return self.jobs.get(jid)


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.reply_jobs, self.mail_jobs = FakeJobs(), FakeJobs()
        for p in (mock.patch.dict(os.environ, {"ASSIST_DB": str(root / "t.db")}),
                  mock.patch.object(claude_open, "WORKSPACE", root / "ws"),
                  mock.patch.object(chat, "summarize_later", lambda tid: None),
                  mock.patch.object(replies, "JOBS", self.reply_jobs),
                  mock.patch.object(new_mail, "JOBS", self.mail_jobs),
                  mock.patch("assist.remember.heard", lambda *a, **k: None)):   # never Sam's real heard.jsonl
            p.start()
            self.addCleanup(p.stop)
        self.con = db.connect()
        db.migrate(self.con)
        self.addCleanup(self.con.close)
        self.mail, _ = db.upsert_item(self.con, "outlook.inbox", "mail:1", "mail", "2026-11-26T10:00:00Z", subject="Pricing")
        self.con.execute("INSERT INTO mail_messages (item_id, graph_id, folder, from_name, from_address, to_json, subject, received_at, body_text, synced_at) VALUES "
                         "(?, 'g1', 'inbox', 'Jordan Noel', 'jordan@acme.com', ?, 'Pricing', '2026-11-26T10:00:00Z', 'Can we agree the price by Friday?', '2026-11-26T10:00:00Z')",
                         (self.mail, json.dumps([{"name": "Milo Rio", "address": "milo.ray@example.com"}])))
        self.con.commit()
        self.ref = f"reply:{self.mail}"

    def finish(self, jobs, jid, **out):
        """What the writing run does when it ends: the answer in the conversation, then the job is done."""
        j = jobs.jobs[jid]
        j.update({"ok": True, "notes": "", "unchanged": False, **out})
        draft_chat.answered(j)
        j["running"] = False


class Reply(Base):
    def revise(self, words, current, shown=None):
        with mock.patch.object(replies, "prompt", return_value=("p", {"graph_id": "g1", "conversation_id": "c1", "subject": "Pricing"})):
            return replies.start(self.con, self.mail, words, "/tmp", current=current, shown=shown)

    def test_a_revision_is_a_turn_of_the_drafts_conversation(self):
        jid = self.revise("shorter and warmer", "Hi Jordan,\n\nFriday works for the price.\n\n-Milo")
        st = draft_chat.requests(self.con, self.ref)
        self.assertTrue(st["thread"])
        self.assertEqual([(x["words"], x["how"], x["where"], x["state"]) for x in st["items"]], [("shorter and warmer", "revise", "inbox", "running")])
        t = chat.thread(st["thread"])
        self.assertEqual(t["title"], "Reply: Pricing")
        self.assertIn(draft_chat.START, t["turns"][0]["text"])            # the draft he started from is its first answer
        self.assertIn(f"```email {self.mail}\nHi Jordan,", t["turns"][0]["text"])
        self.assertEqual(t["turns"][1]["text"], "shorter and warmer")
        self.assertEqual(t["turns"][1]["via"]["from"], "inbox")
        self.assertIn("Writing it in the Inbox", t["turns"][-1]["text"])  # still being written: not "Interrupted"
        self.finish(self.reply_jobs, jid, body="Hi Jordan, Friday works. -Milo", revised=True, notes="Cut to one line.")
        t = chat.thread(st["thread"])
        self.assertEqual(len(t["turns"]), 3)
        self.assertIn(f"```email {self.mail}\nHi Jordan, Friday works. -Milo\n```", t["turns"][2]["text"])
        self.assertIn("Cut to one line.", t["turns"][2]["text"])
        self.assertEqual(draft_chat.requests(self.con, self.ref)["items"][0]["state"], "revised")

    def test_his_own_edits_between_requests_are_kept_as_his_version(self):
        jid = self.revise("shorter", "Hi Jordan,\n\nFriday works.\n\n-Milo")
        self.finish(self.reply_jobs, jid, body="Friday works. -Milo", revised=True)
        self.revise("add that Gray joins", "Friday works for us. -Milo")       # he changed "works" to "works for us" by hand
        tid = draft_chat.thread_for(self.con, self.ref)
        self.assertEqual(chat.drafts(tid)["2:0"]["body"], "Friday works for us. -Milo")
        self.assertEqual(draft_chat.last_version(self.con, tid)["body"], "Friday works for us. -Milo")

    def test_write_new_and_a_wordless_first_draft(self):
        with mock.patch.object(replies, "prompt", return_value=("p", {"graph_id": "g1", "conversation_id": "c1", "subject": "Pricing"})):
            replies.start(self.con, self.mail, "", "/tmp")                    # Draft the reply, nothing typed: nothing to keep
            self.assertIsNone(draft_chat.thread_for(self.con, self.ref))
            replies.start(self.con, self.mail, "decline politely", "/tmp", shown="Hi Jordan, yes.")
        items = draft_chat.requests(self.con, self.ref)["items"]
        self.assertEqual([(x["words"], x["how"]) for x in items], [("decline politely", "fresh")])
        tid = draft_chat.thread_for(self.con, self.ref)
        self.assertEqual(chat.thread(tid)["turns"][1]["text"], "Write a new one: decline politely")

    def test_a_failed_run_says_so_and_a_lost_one_stops(self):
        jid = self.revise("shorter", "Hi Jordan, yes. -Milo")
        j = self.reply_jobs.jobs[jid]
        j.update({"ok": False, "error": "No reply came back"})
        draft_chat.answered(j)
        j["running"] = False
        self.assertEqual(draft_chat.requests(self.con, self.ref)["items"][-1]["state"], "error")
        tid = draft_chat.thread_for(self.con, self.ref)
        self.assertEqual(chat.thread(tid)["turns"][-1]["error"], "No reply came back")

    def test_the_chat_gets_what_it_has_not_seen(self):
        jid = self.revise("shorter", "Hi Jordan,\n\nFriday works.\n\n-Milo")
        self.finish(self.reply_jobs, jid, body="Friday works. -Milo", revised=True)
        reply_working.put(self.con, self.mail, "Friday works, Jordan. -Milo", source="edit")   # his edit in the composer since
        tid = draft_chat.thread_for(self.con, self.ref)
        with mock.patch.object(replies, "prompt", return_value=("# The email to reply to\nPricing\n\nWrite it now. …", None)), \
                mock.patch("assist.mail_images.chat_files", return_value=({}, "")):
            note = draft_chat.carry(tid)
        self.assertIn("asked for a change: “shorter”: SleePO revised the draft", note)
        self.assertIn(f"```email {self.mail}\nFriday works, Jordan. -Milo\n```", note)
        ws = Path(chat.thread(tid)["workspace"])
        self.assertEqual((ws / "Reply context.md").read_text(), "# The email to reply to\nPricing")
        # once the chat has answered, only what happened under the draft after that goes with the next question
        self.con.execute("INSERT INTO chat_turns (thread_id, role, text, created_at) VALUES (?, 'user', 'why Friday?', ?)", (tid, db.now()))
        self.con.execute("INSERT INTO chat_turns (thread_id, role, text, created_at) VALUES (?, 'assistant', ?, ?)",
                         (tid, f"```email {self.mail}\nFriday works, Jordan. -Milo\n```", db.now()))
        self.con.commit()
        self.assertEqual(draft_chat.carry(tid), "")
        jid = self.revise("warmer", "Friday works, Jordan. -Milo")
        self.finish(self.reply_jobs, jid, body="Thanks Jordan, Friday works. -Milo", revised=True)
        note = draft_chat.carry(tid)
        self.assertIn("since your last answer", note)
        self.assertIn("“warmer”", note)
        self.assertNotIn("“shorter”", note)
        items = draft_chat.requests(self.con, self.ref)["items"]
        self.assertEqual([(x["words"], x["where"]) for x in items], [("shorter", "inbox"), ("why Friday?", "chat"), ("warmer", "inbox")])

    def test_continue_in_chat_makes_the_conversation_from_the_draft_on_screen(self):
        with self.assertRaises(ValueError):
            draft_chat.open_for(self.con, self.ref, {"body": ""})
        tid = draft_chat.open_for(self.con, self.ref, {"body": "Hi Jordan, yes. -Milo"})
        self.assertEqual(draft_chat.open_for(self.con, self.ref, {"body": "Hi Jordan, yes. -Milo"}), tid)   # one per draft
        self.assertEqual(len(chat.thread(tid)["turns"]), 1)
        with self.assertRaises(ValueError):
            draft_chat.requests(self.con, "reply:abc")


class NewEmail(Base):
    def test_a_new_email_keeps_its_header_lines(self):
        did = new_mail.create(self.con, ["quinn@example.com"], [], "Q4 spend", "Quinn, please send the Q4 numbers. -Milo", "ask for the numbers")
        with mock.patch.object(new_mail, "prompt", return_value=("p", "ctx")):
            jid = new_mail.start(self.con, "/tmp", draft=did, ask="by Thursday")
        ref = f"draft:{did}"
        tid = draft_chat.thread_for(self.con, ref)
        first = chat.thread(tid)["turns"][0]["text"]
        self.assertIn("```email\nTo: quinn@example.com\nCc: \nSubject: Q4 spend\n\nQuinn, please send", first)
        self.con.execute("UPDATE mail_drafts SET body=? WHERE id=?", ("Quinn, please send the Q4 numbers by Thursday. -Milo", did))   # new_mail.save_result
        self.con.commit()
        self.finish(self.mail_jobs, jid, body="Quinn, please send the Q4 numbers by Thursday. -Milo", revised=True)
        last = chat.thread(tid)["turns"][-1]
        self.assertIn("Subject: Q4 spend\n\nQuinn, please send the Q4 numbers by Thursday.", last["text"])
        self.assertEqual(last["via"]["from"], "drafts")
        self.assertEqual(draft_chat.requests(self.con, ref)["items"][0]["words"], "by Thursday")


if __name__ == "__main__":
    unittest.main()
