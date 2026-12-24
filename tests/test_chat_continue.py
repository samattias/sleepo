"""A conversation goes on whatever happened to its Claude session (assist/chat.py, 23 Dec 2026): deleted by Claude Code, stopped
before it finished, asked again or changed; a deleted conversation can be put back; History is searched. Claude is a small
fake program; the database, the workspace and the home folder are throwaway ones.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import json
import os
import stat
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from assist import chat, claude_open, db, desktop, llm

FAKE = '''#!/usr/bin/env python3
import json, os, sys, time
a, q = sys.argv[1:], sys.stdin.read()
log = os.environ["FAKE_LOG"]
sid = a[a.index("--resume") + 1] if "--resume" in a else "aaaaaaaa-0000-4000-8000-%012d" % (sum(1 for _ in open(log)) if os.path.exists(log) else 0)
open(log, "a").write(json.dumps({"args": a, "q": q, "resume": "--resume" in a}) + "\\n")
say = lambda e: print(json.dumps(e), flush=True)
f = os.path.join(os.environ["HOME"], ".claude", "projects", "p", sid + ".jsonl")
if "--resume" in a and (not os.path.exists(f) or os.environ.get("FAKE_LOSE")):
    say({"type": "result", "is_error": True, "session_id": sid, "errors": ["No conversation found with session ID: " + sid]})
    sys.exit(1)
os.makedirs(os.path.dirname(f), exist_ok=True)
open(f, "a").write("x")
say({"type": "system", "session_id": sid})
if "BREAK" in q.split("question:")[-1][-40:]:
    say({"type": "result", "is_error": True, "session_id": sid, "result": "API Error: Can't reach the API server (ENOTFOUND)"})
    sys.exit(1)
if os.environ.get("FAKE_ASIDE"):
    say({"type": "assistant", "message": {"content": [{"type": "text", "text": os.environ["FAKE_ASIDE"]}]}})
    say({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "mcp__sleepo__calendar", "input": {}}]}})
say({"type": "assistant", "message": {"content": [{"type": "text", "text": "Answer to: " + q.rstrip().splitlines()[-1][-30:]}]}})
if "HANG" in q[-40:]:
    time.sleep(20)
say({"type": "result", "session_id": sid, "result": "ok", "total_cost_usd": float(os.environ.get("FAKE_TOTAL") or 0.01), "usage": {}})
'''


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.home = Path(os.path.realpath(t.name))
        exe = self.home / "claude"
        exe.write_text(FAKE)
        exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
        self.log = self.home / "log"
        for p in (mock.patch.dict(os.environ, {"ASSIST_DB": str(self.home / "t.db"), "HOME": str(self.home), "FAKE_LOG": str(self.log)}),
                  mock.patch.object(claude_open, "WORKSPACE", self.home / "ws"), mock.patch.object(chat, "summarize_later", lambda tid: None),
                  mock.patch.object(desktop, "HOME", self.home / "h2"), mock.patch.object(desktop, "ids_for_run", lambda r: []),
                  mock.patch.object(desktop, "stop_run", lambda r: None), mock.patch.object(llm, "CLAUDE", str(exe))):
            p.start()
            self.addCleanup(p.stop)
        (self.home / "h2").mkdir()
        (self.home / ".claude" / "projects").mkdir(parents=True)
        c = db.connect()
        db.migrate(c)
        c.close()

    def ask(self, q, tid=None, **kw):
        ev = list(chat.turn(q, tid, **kw))
        return ev[0]["thread"], ev

    def calls(self):
        return [json.loads(x) for x in self.log.read_text().splitlines()]

    def turns(self, tid):
        return [(x["role"], x["text"], x["error"]) for x in chat.thread(tid)["turns"]]

    def row(self, tid):
        c = db.connect()
        try:
            return c.execute("SELECT * FROM chat_threads WHERE id=?", (tid,)).fetchone()
        finally:
            c.close()


class Continue(Base):
    def test_a_follow_up_resumes_its_session(self):
        tid, _ = self.ask("First about pears")
        self.ask("Second", tid)
        a, b = self.calls()
        self.assertFalse(a["resume"])
        self.assertTrue(b["resume"])
        self.assertNotIn("pears", b["q"])   # the session has it

    def test_a_question_that_starts_with_a_dash(self):
        _, ev = self.ask("- what about pears?")
        self.assertFalse([e for e in ev if e["type"] == "error"])
        self.assertTrue(self.calls()[0]["q"].endswith("- what about pears?"))   # on stdin, never an argument
        self.assertNotIn("- what about pears?", self.calls()[0]["args"])

    def test_a_deleted_session_starts_again_from_what_was_said(self):
        tid, _ = self.ask("First about pears")
        for f in (self.home / ".claude" / "projects" / "p").iterdir():
            f.unlink()
        _, ev = self.ask("And apples?", tid)
        self.assertFalse([e for e in ev if e["type"] == "error"])
        last = self.calls()[-1]
        self.assertFalse(last["resume"])
        self.assertIn("<question>\nFirst about pears", last["q"])
        self.assertIn("Answer to: First about pears", last["q"])
        self.assertTrue(last["q"].rstrip().endswith("question: And apples?"))
        self.ask("Third", tid)   # and goes on in the new one
        self.assertTrue(self.calls()[-1]["resume"])

    def test_a_session_claude_refuses_is_asked_again_in_the_same_turn(self):
        tid, _ = self.ask("First about pears")
        with mock.patch.dict(os.environ, {"FAKE_LOSE": "1"}):
            _, ev = self.ask("And apples?", tid)
        self.assertFalse([e for e in ev if e["type"] == "error"])
        self.assertEqual([c["resume"] for c in self.calls()], [False, True, False])
        self.assertIn("First about pears", self.calls()[-1]["q"])
        self.assertEqual(len(self.turns(tid)), 4)

    def test_stopping_the_first_answer_keeps_the_conversation(self):
        gen = chat.turn("HANG about pears")
        tid, run = next(gen)["thread"], None
        for e in gen:
            if e["type"] == "run":
                run = e["run"]
            if e["type"] == "text":
                chat.stop(run)
            self.assertNotEqual(e["type"], "error")   # stopping is not a failure
        self.assertEqual(self.turns(tid)[-1][2], "Stopped.")
        self.assertEqual(list((self.home / ".claude" / "projects").glob("*/*.jsonl")), [])   # its half session is not left behind
        self.ask("Go on", tid)
        self.assertIn("HANG about pears", self.calls()[-1]["q"])

    def test_his_changes_to_a_draft_are_in_what_the_new_session_gets(self):
        tid, _ = self.ask("Write to Dana")
        chat.save_draft(tid, "1:0", {"body": "Hello Dana, my own words"})
        self.ask("Shorter", tid)
        for f in (self.home / ".claude" / "projects" / "p").iterdir():
            f.unlink()
        self.ask("Warmer", tid)
        self.assertIn("my own words", self.calls()[-1]["q"])

    def test_a_new_message_keeps_who_it_is_for(self):
        tid, _ = self.ask("Ask Dana for the date in Teams")
        chat.save_draft(tid, "1:0", {"body": "Hi Dana, which date?", "kind": "teams", "to": "Dana Roy"})
        chat.save_draft(tid, "1:1", {"body": "Fine for me", "kind": "slack", "item": 12})
        note = chat._edits_note(tid)
        self.assertIn("```teams to=Dana Roy\nHi Dana, which date?\n```", note)
        self.assertIn("```slack 12\nFine for me\n```", note)
        self.assertEqual(chat._edits_note(tid), "")   # passed on once

    def test_a_long_conversation_keeps_the_newest(self):
        with mock.patch.object(chat, "RECAP_CHARS", 120):
            tid = None
            for i in range(5):
                tid, _ = self.ask(f"Question number {i} " + "x" * 30, tid)
            c = db.connect()
            t = chat._recap(c, tid, c.execute("SELECT * FROM chat_turns WHERE thread_id=? ORDER BY id", (tid,)).fetchall(), self.home / "ws")
            c.close()
        self.assertIn("number 4", t)
        self.assertNotIn("number 0", t)
        self.assertIn("earlier turns left out", t)


class Setup(Base):
    """24 Dec 2026: other tools and instructions than a conversation started with, what an answer costs, and the line the
    assistant writes before it looks further."""
    def test_an_older_conversation_goes_on_with_todays_tools(self):
        tid, _ = self.ask("Remember the number 42")
        first = self.calls()[-1]
        self.assertFalse(first["resume"])
        c = db.connect()
        c.execute("UPDATE chat_threads SET session_setup=? WHERE id=?", (chat.SETUP - 1, tid))
        c.commit()
        c.close()
        old = self.row(tid)["session"]
        self.ask("Which number?", tid)
        new = self.calls()[-1]
        self.assertFalse(new["resume"])                    # Claude Code keeps a session's first instructions for good
        self.assertIn("Remember the number 42", new["q"])  # what was said goes with the question instead
        self.assertEqual(self.row(tid)["session_setup"], chat.SETUP)
        self.assertNotEqual(self.row(tid)["session"], old)
        self.ask("And again?", tid)
        self.assertTrue(self.calls()[-1]["resume"])

    def test_no_shell_and_no_settings_of_this_folder(self):
        self.ask("Hello there")
        a = self.calls()[-1]["args"]
        tools = a[a.index("--tools") + 1].split(",")
        self.assertEqual(sorted(tools), ["Edit", "Read", "Write"])
        self.assertIn("--strict-mcp-config", a)
        self.assertEqual(a[a.index("--setting-sources") + 1], "user")
        self.assertNotIn("Bash", " ".join(a[a.index("--allowedTools") + 1:a.index("--disallowedTools")]))

    def test_an_answers_cost_is_its_own(self):   # Claude Code reports the session's total
        with mock.patch.dict(os.environ, {"FAKE_TOTAL": "0.40"}):
            tid, _ = self.ask("One")
        with mock.patch.dict(os.environ, {"FAKE_TOTAL": "0.55"}):
            self.ask("Two", tid)
        c = db.connect()
        costs = [r[0] for r in c.execute("SELECT cost_usd FROM chat_turns WHERE thread_id=? AND role='assistant' ORDER BY id", (tid,))]
        c.close()
        self.assertEqual([round(x, 2) for x in costs], [0.40, 0.15])

    def test_a_line_before_a_lookup_is_a_step_not_the_answer(self):
        with mock.patch.dict(os.environ, {"FAKE_ASIDE": "I'm checking your calendar for a second one."}):
            tid, ev = self.ask("When is the review?")
        t = chat.thread(tid)["turns"][-1]
        self.assertTrue(t["text"].startswith("Answer to:"), t["text"])
        self.assertEqual(t["steps"][0], "I'm checking your calendar for a second one.")
        self.assertEqual(len(t["steps"]), 2)
        self.assertEqual([e["units"] for e in ev if e["type"] == "aside"], [44])

    def test_a_draft_already_begun_is_never_an_aside(self):
        for t in ("```email\nHi\n```", "| a | b |", "- one\n- two", "word " * 100):
            self.assertFalse(chat._aside(t), t)
        self.assertFalse(chat._aside("  "))

    def test_old_material_names_the_tools_of_today(self):
        out = chat._tools_now("Read \"Reply context.md\" first. Search with ask-search, open with ask-read, make files with ask-make docx.")
        self.assertNotIn("ask-", out)


class Again(Base):
    def test_a_changed_question_replaces_the_last_one(self):
        tid, _ = self.ask("First about pears")
        self.ask("Second about plums", tid)
        self.ask("Second about figs", tid, replace=True)
        self.assertEqual([x[1] for x in self.turns(tid) if x[0] == "user"], ["First about pears", "Second about figs"])
        q = self.calls()[-1]["q"]
        self.assertIn("First about pears", q)
        self.assertNotIn("plums", q)

    def test_the_old_answer_stays_when_the_new_one_fails(self):
        tid, _ = self.ask("First about pears")
        chat.save_draft(tid, "1:0", {"body": "mine"})
        self.ask("First BREAK", tid, replace=True)
        t = self.turns(tid)
        self.assertEqual([x[1] for x in t if x[0] == "user"], ["First about pears", "First BREAK"])
        self.assertIn("Check the internet connection", t[-1][2])
        self.assertEqual(chat.drafts(tid)["1:0"]["body"], "mine")
        self.ask("First once more", tid, replace=True)   # a failed one is replaced
        self.assertEqual([x[1] for x in self.turns(tid) if x[0] == "user"], ["First about pears", "First once more"])

    def test_asking_again_keeps_what_it_was_about(self):
        chip = {"kind": "email", "ref": "7", "label": "Budget", "sub": "", "detail": "", "who": "", "app": "", "draft": False, "date": ""}
        with mock.patch.object(chat, "_page_chip", lambda c, page, ws: {**chip, "name": "Email", "note": "[about the Budget email]"} if (page or {}).get("context") else None):
            tid, _ = self.ask("What is asked?", page={"path": "/inbox", "context": {"kind": "email", "ref": "7"}})
            self.ask("What is asked, briefly?", tid, page={"path": "/"}, replace=True)
        self.assertIn("[about the Budget email]", self.calls()[-1]["q"])


class Delete(Base):
    def test_gone_at_once_and_put_back(self):
        tid, _ = self.ask("First about pears")
        self.assertTrue(chat.delete(tid))
        self.assertIsNone(chat.thread(tid))
        self.assertEqual(chat.threads(), [])
        self.assertEqual(chat.find("pears"), [])
        self.assertTrue(chat.delete(tid, undo=True))
        self.assertEqual(len(chat.threads()), 1)

    def test_erased_a_day_later_with_its_session_and_folder(self):
        tid, _ = self.ask("First about pears")
        kept, _ = self.ask("Another")
        made, _ = self.ask("Make a file")
        c = db.connect()
        c.execute("UPDATE chat_turns SET made_json='[{\"name\": \"a.docx\", \"size\": 1}]' WHERE thread_id=? AND role='assistant'", (made,))
        c.execute("UPDATE chat_threads SET deleted_at=datetime('now', '-2 days') WHERE id IN (?,?)", (tid, made))
        c.commit()
        c.close()
        gone, stay, trashed = self.row(tid), self.row(kept), self.row(made)
        (Path(trashed["workspace"]) / "a.docx").write_text("x")
        with mock.patch.object(desktop, "_trash", side_effect=lambda p: p.rename(self.home / "trashed")) as tr:
            self.assertEqual([x["id"] for x in chat.threads()], [kept])
        self.assertFalse(Path(gone["workspace"]).exists())
        self.assertTrue(Path(stay["workspace"]).exists())
        self.assertEqual(tr.call_count, 1)   # a file the chat made can still be taken out of the Trash
        self.assertTrue((self.home / "trashed" / "a.docx").exists())
        left = [f.stem for f in (self.home / ".claude" / "projects").glob("*/*.jsonl")]
        self.assertEqual(left, [stay["session"]])

    def test_each_conversation_has_its_own_folder(self):
        a, _ = self.ask("Draft my reply")
        b, _ = self.ask("Draft my reply")
        self.assertNotEqual(self.row(a)["workspace"], self.row(b)["workspace"])


class Find(Base):
    def test_every_word_in_one_turn(self):
        tid, _ = self.ask("What does Dana want on the 100% discount?")
        self.ask("Something else")
        self.assertEqual([x["id"] for x in chat.find("dana discount")], [tid])
        self.assertIn("Dana want", chat.find("dana")[0]["snippet"])
        self.assertEqual([x["id"] for x in chat.find("100%")], [tid])
        self.assertEqual(chat.find("dana banana"), [])
        self.assertEqual(chat.find("a"), [])


class Errors(unittest.TestCase):
    def test_only_what_it_made_counts_as_made(self):
        ws = self.ws if hasattr(self, "ws") else Path(tempfile.mkdtemp())
        t0 = time.time()
        for n in ("Plan.docx", "Page context.md", ".email-drafts.json", "~$Plan.docx", "x.tmp.1"):
            (ws / n).write_text("x")
        old = ws / "Old.docx"
        old.write_text("x"), os.utime(old, (t0 - 60, t0 - 60))
        self.assertEqual([f["name"] for f in chat._made(ws, t0)], ["Plan.docx"])   # not the material it was given, nor a lock file
        self.assertEqual(chat._made(ws / "none", t0), [])

    def test_in_plain_words(self):
        for raw, say in (("Invalid API key · Please run /login", "signed out"), ("You've hit your limit · resets 5pm", "usage limit"),
                         ("API Error: 529 overloaded_error", "busy"), ("prompt is too long: 220000 tokens", "too long"), ("Segfault at 0x0", "failed before it finished")):
            self.assertIn(say, chat._plain_error(raw), raw)


if __name__ == "__main__":
    unittest.main()
