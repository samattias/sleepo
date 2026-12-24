"""Ask SleePO's tools (assist/toolbox.py; 24 Dec 2026): the names the guard allows, the secret each answer needs, what one may
write and where, references as the app writes them, and calls that take long. Made-up people and companies only.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests -p test_toolbox.py"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import json
import os
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from assist import claude_open, db, guard, toolbox


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(os.path.realpath(t.name))
        p = mock.patch.dict(os.environ, {"ASSIST_DB": str(self.dir / "t.db")})
        p.start()
        self.addCleanup(p.stop)
        self.con = db.connect(self.dir / "t.db")
        self.addCleanup(self.con.close)
        db.migrate(self.con)
        self.ws = self.dir / "work" / "ws"
        self.ws.mkdir(parents=True)
        w = mock.patch.object(claude_open, "WORKSPACE", self.dir / "work")
        w.start()
        self.addCleanup(w.stop)
        self.run_ = toolbox.open_run(self.ws, "t1", "r1")
        self.addCleanup(self.run_.close)

    def call(self, name, /, **a):
        return toolbox.call(self.run_, name, a)


class Names(unittest.TestCase):
    def test_the_guard_allows_these_and_nothing_else(self):
        self.assertEqual(set(guard.CHAT_TOOLS), set(toolbox.FULL))
        self.assertEqual([t["name"] for t in toolbox.tools()], list(toolbox.NAMES))
        self.assertEqual(set(toolbox.DO), set(toolbox.NAMES))

    def test_only_three_of_them_do_anything(self):
        act = {t["name"] for t in toolbox.tools() if not t["annotations"]["readOnlyHint"]}
        self.assertEqual(act, {"copy_file", "make_file", "do_on_mac"})


class Served(Base):
    def post(self, body, key=None, method="POST"):
        cfg = json.loads(self.run_.config())["mcpServers"]["sleepo"]
        r = urllib.request.Request(cfg["url"], json.dumps(body).encode(), {"Content-Type": "application/json", **({"X-SleePO-Run": key} if key else {})}, method=method)
        try:
            with urllib.request.urlopen(r, timeout=20) as x:
                return x.status, x.headers.get("Content-Type") or "", x.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, "", ""

    def ask(self, name, **a):
        return {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": a}}

    def test_only_with_the_secret_of_a_running_answer(self):
        self.assertTrue(json.loads(self.run_.config())["mcpServers"]["sleepo"]["url"].startswith("http://127.0.0.1:"))
        self.assertEqual(self.post(self.ask("calendar"))[0], 403)
        self.assertEqual(self.post(self.ask("calendar"), "nope")[0], 403)
        self.assertEqual(self.post(self.ask("calendar"), self.run_.key)[0], 200)
        self.run_.close()
        self.assertEqual(self.post(self.ask("calendar"), self.run_.key)[0], 403)   # it ends with the answer

    def test_the_protocol(self):
        code, _, body = self.post({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}, self.run_.key)
        self.assertEqual((code, json.loads(body)["result"]["protocolVersion"]), (200, "2025-06-18"))
        self.assertEqual(self.post({"jsonrpc": "2.0", "method": "notifications/initialized"}, self.run_.key)[0], 202)
        self.assertEqual(len(json.loads(self.post({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, self.run_.key)[2])["result"]["tools"]), len(toolbox.NAMES))
        self.assertEqual(self.post({}, self.run_.key, method="GET")[0], 405)

    def test_a_call_that_takes_long_says_it_is_alive(self):
        def slow(run, desk, a):
            time.sleep(0.5)
            return "Allowed 1 of 1 steps"
        body = {**self.ask("do_on_mac", why="x", steps=[])}
        body["params"]["_meta"] = {"progressToken": "p1"}
        with mock.patch.dict(toolbox.DO, {"do_on_mac": slow}), mock.patch.object(toolbox, "ALIVE", 0.1):
            code, kind, text = self.post(body, self.run_.key)
        self.assertEqual((code, kind), (200, "text/event-stream"))
        self.assertIn('"notifications/progress"', text)
        self.assertIn("Allowed 1 of 1 steps", text.split("notifications/progress")[-1])

    def test_several_at_once(self):
        meet = threading.Barrier(3, timeout=10)   # passes only when the three are being answered at the same time

        def look(run, desk, a):
            meet.wait()
            return "together"
        got = []
        with mock.patch.dict(toolbox.DO, {"search": look}):
            ts = [threading.Thread(target=lambda: got.append(self.post(self.ask("search", q="x"), self.run_.key)[2])) for _ in range(3)]
            [t.start() for t in ts], [t.join(15) for t in ts]
        self.assertEqual([("together" in g) for g in got], [True] * 3)


class Calls(Base):
    def test_a_problem_is_a_sentence(self):
        self.assertIn("There is no tool", self.call("bash", command="ls"))
        with mock.patch.dict(toolbox.DO, {"search": lambda *a: 1 / 0}), mock.patch.object(toolbox.log, "warning"):
            self.assertTrue(self.call("search", q="x").startswith("That did not work (ZeroDivisionError"))

    def test_the_database_is_read_only(self):
        self.con.execute("INSERT INTO settings(key, value) VALUES('k', 'v')")
        self.con.commit()
        self.assertIn("v", self.call("sql", query="SELECT value FROM settings WHERE key='k'"))
        for q in ("DELETE FROM settings", "UPDATE settings SET value='x'", "PRAGMA writable_schema=1"):
            self.call("sql", query=q)
        self.assertEqual(self.con.execute("SELECT value FROM settings WHERE key='k'").fetchone()[0], "v")

    def test_files_are_made_in_the_conversations_folder_only(self):
        out = self.call("make_file", format="docx", name="Plan", content="---\ntitle: Plan\n---\n\n## One\n\nWords.")
        self.assertTrue((self.ws / "Plan.docx").exists(), out)
        self.call("make_file", format="docx", name="../../escape", content="## One\n\nWords.")
        self.assertEqual([p for p in self.dir.rglob("escape*") if self.ws not in p.parents], [])

    def test_a_file_outside_the_allowed_folders_is_not_read(self):
        for path in ("~/.ssh/id_rsa", "/etc/passwd", "~/Library/Keychains/login.keychain-db", str(self.dir / "t.db")):
            self.assertNotIn("SQLite", self.call("read", ref=path))
            self.assertNotIn("root:", self.call("read", ref=path))

    def test_pages_of_memory_and_nothing_beside_them(self):
        self.assertIn("Only pages under", toolbox._page(self.run_.desk(self.con), "memory/../assist/db.py", {}))


class References(Base):
    def test_a_link_of_the_app_is_a_reference(self):
        for link, want in (("#/inbox?open=12", "12"), ("http://localhost:8765/#/messages?open=9", "9"), ("/meetings/m-45?t=90", "m-45"), ("#/people/p-7", "p-7"),
                           ("#/tasks?open=57", "task-57"), ("/loops?open=3", "l-3"), ("/initiatives/platform", "bet:platform"), ("/topics/4", "topic:4"),
                           ("/companies/8", "o-8"), ("/documents?open=ma-5", "ma-5"), ("/roadmap?item=PLT-1", "rm-PLT-1"), ("[e-12]", "e-12"), ("doc:sp-4", "sp-4"),
                           ("/explore/library/pd/docs/a.md", "pd/docs/a.md")):
            self.assertEqual(toolbox._ref(link, self.con), ("ref", want), link)
        self.assertEqual(toolbox._ref("~/Downloads/a.xlsx", self.con), ("file", "~/Downloads/a.xlsx"))
        self.assertEqual(toolbox._ref("memory/glossary.md", self.con), ("memory", "memory/glossary.md"))

    def test_a_step_is_said_in_the_users_words(self):
        say = lambda name, /, **a: toolbox.label(self.run_, name, a)
        self.assertEqual(say("search", q="price list", kinds=["email"]), "Searching in email for “price list”")
        self.assertEqual(say("person", name="Ana Thorne"), "Looking up Ana Thorne")
        self.assertEqual(say("make_file", format="xlsx", name="Budget"), "Making an Excel workbook: Budget")
        self.assertEqual(say("do_on_mac"), "Asking you to allow steps on your Mac")
        self.assertEqual(say("code", do="search", q=r"(?i)[Tt]okens?_?per_?credit|rate card|\bRate\s*Card"), "Searching the code for “tokens per credit, rate card”")
        for n in toolbox.NAMES:   # never a tool's own name
            self.assertNotIn(n if "_" in n else "mcp__", say(n))


if __name__ == "__main__":
    unittest.main()
