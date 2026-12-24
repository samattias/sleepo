"""Less noise (Sam, 23 Dec 2026): SleePO's own ideas go after a week without touching the promise they cite, a newsletter never
waits on a response, no suggestion pass runs by itself, and model runs set their own effort and skip the unread cache."""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from subprocess import CompletedProcess
from unittest import mock

from assist import api, db, llm, loops, replies, tasks


def ago(days):
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def database(test):
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    test.addCleanup(con.close)
    db.migrate(con)
    tasks.ensure_schema(con)
    loops.ensure_schema(con)
    return con


class Expiry(unittest.TestCase):
    def test_ideas_go_after_a_week_and_leave_the_promise_open(self):
        con = database(self)
        con.execute("INSERT INTO loops(id, kind, title, status, created_at, updated_at, origin_at, fact_type, fact_id) "
                    "VALUES (1, 'promise', 'Send Quinn the figures', 'open', ?, ?, ?, 'commitment', 1)", (ago(9), ago(9), ago(9)))
        idea = tasks.create(con, {"title": "Send the figures", "loop_id": 1}, "suggested", "assistant")
        promise = tasks.create(con, {"title": "Another promise"}, "suggested", "register")
        fresh = tasks.create(con, {"title": "New idea"}, "suggested", "assistant")
        con.execute("UPDATE tasks SET created_at=? WHERE id IN (?, ?)", (ago(8), idea, promise))
        con.commit()
        tasks.sync(con, log=lambda *a: None)
        st = {r["id"]: r["status"] for r in con.execute("SELECT id, status FROM tasks")}
        self.assertEqual((st[idea], st[promise], st[fresh]), ("expired", "suggested", "suggested"))
        self.assertEqual(con.execute("SELECT status FROM loops WHERE id=1").fetchone()[0], "open")

    def test_the_limit_per_source_leaves_promises_alone(self):
        con = database(self)
        due = tasks.create(con, {"title": "Due tomorrow", "due": (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%d")}, "suggested", "assistant")
        for i in range(8):
            tasks.create(con, {"title": f"Promise number {i}"}, "suggested", "register")
            tasks.create(con, {"title": f"Idea number {i}"}, "suggested", "assistant")
        tasks.trim_backlog(con)
        n = dict(con.execute("SELECT origin, COUNT(*) FROM tasks WHERE status='suggested' GROUP BY origin").fetchall())
        self.assertEqual(n, {"register": 8, "assistant": 6})   # five, and the one with a date tomorrow
        self.assertEqual(con.execute("SELECT status FROM tasks WHERE id=?", (due,)).fetchone()[0], "suggested")


class Mailing(unittest.TestCase):
    def row(self, addr, body):
        return {"from_address": addr, "body_text": body, "conversation_id": "c", "subject": "News", "received_at": ago(1), "sent_at": None,
                "to_json": "[]", "cc_json": "[]"}

    def test_only_an_outside_sender_never_written_to(self):
        none = ({}, {})
        with mock.patch("assist.org.primary_domain", return_value="example.com"):
            self.assertTrue(replies.mailing(self.row("news@vendor.test", "お客様各位 配信停止はこちら"), set(), none))
            self.assertTrue(replies.mailing(self.row("sales@vendor.test", "Hi Sam, a demo? Unsubscribe here"), set(), none))
            self.assertFalse(replies.mailing(self.row("sales@vendor.test", "Unsubscribe here"), {"sales@vendor.test"}, none))
            self.assertFalse(replies.mailing(self.row("gray@example.com", "See below. Unsubscribe"), set(), none))
            self.assertFalse(replies.mailing(self.row("reese@partner.test", "Can you send the dates?"), set(), none))


class Runs(unittest.TestCase):
    def call(self, tools="", settings=()):
        con = database(self)
        con.executemany("INSERT INTO settings(key, value) VALUES (?, ?)", settings)
        con.commit()
        seen = {}

        def fake(cmd, cwd, timeout, purpose, stdin=None, env=None):
            seen.update(cmd=cmd, env=env)
            return CompletedProcess(cmd, 0, json.dumps({"result": "ok"}), "")
        keep = mock.MagicMock(wraps=con)
        keep.close = lambda: None
        with mock.patch.object(db, "connect", return_value=keep), mock.patch.object(llm, "_call", fake), mock.patch.object(llm, "_record"):
            with tempfile.TemporaryDirectory() as d:
                llm.run("hi", d, purpose="prep", tools=tools)
        return seen["cmd"][seen["cmd"].index("--effort") + 1], (seen["env"] or {}).get("DISABLE_PROMPT_CACHING")

    def test_effort_is_set_and_the_cache_is_off_for_a_run_that_asks_once(self):
        self.assertEqual(self.call(), ("medium", "1"))
        self.assertEqual(self.call(tools="Read"), ("medium", None))
        self.assertEqual(self.call(settings=[("llm_effort_prep", "high")]), ("high", "1"))

    def test_no_suggestion_pass_runs_by_itself(self):
        src = Path(api.__file__).read_text()
        for x in ('"drafts-suggest"', '"next-actions"', '"tasks", "all"', "spawn_preplan"):
            self.assertNotIn(x, src)
        self.assertNotIn("Next actions", api.PHASES["full"])


if __name__ == "__main__":
    unittest.main()
