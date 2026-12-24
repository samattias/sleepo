"""The chat's file tools (assist/chat_tools.py) and its workspace guard: Office files read with their numbers, files made only
inside the conversation's folder, originals never edited, paths outside the allowed places refused.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import os
import tempfile
import time
import unittest
import urllib.parse
from unittest import mock
from pathlib import Path

from assist import chat, chat_tools, claude_open


class ChatTools(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name).resolve()
        self.docs, self.space = root / "Documents", root / "SleePO Workspace"
        self.ws = self.space / "2026-10-14 chat test"
        for d in (self.docs, self.ws):
            d.mkdir(parents=True)
        self.saved = chat_tools.FILE_ROOTS, claude_open.WORKSPACE, os.environ.get("ASSIST_CHAT_WORKSPACE")
        chat_tools.FILE_ROOTS = [self.docs, self.space]
        claude_open.WORKSPACE = self.space
        os.environ["ASSIST_CHAT_WORKSPACE"] = str(self.ws)
        self.no_brand = mock.patch("assist.brand_docs.brand", return_value=None)   # never the user's org pack
        self.no_brand.start()

    def tearDown(self):
        self.no_brand.stop()
        chat_tools.FILE_ROOTS, claude_open.WORKSPACE, env = self.saved
        if env is None:
            os.environ.pop("ASSIST_CHAT_WORKSPACE", None)
        else:
            os.environ["ASSIST_CHAT_WORKSPACE"] = env
        self.tmp.cleanup()

    def test_hidden_key_and_private_files_are_not_read(self):
        for n in (".env", ".ssh/id_rsa", "server.pem", "Internal Investigation/a.txt", "Enque\u0302te/a.txt"):
            f = self.docs / n
            f.parent.mkdir(exist_ok=True)
            f.write_text("private")
            self.assertIsNone(chat_tools.allowed_path(str(f)), n)
        (self.ws / ".plan.json").write_text("{}")   # its own working files are
        self.assertIsNotNone(chat_tools.allowed_path(str(self.ws / ".plan.json")))

    def test_a_personal_meeting_is_not_read_as_a_file(self):
        d = self.docs / "Granola Export" / "transcripts"
        d.mkdir(parents=True)
        for n in ("a [abc123].md", "b [def456].md"):
            (d / n).write_text("words")
        with mock.patch.object(chat_tools, "personal_notes", lambda: ["abc123"]):
            self.assertIsNone(chat_tools.allowed_path(str(d / "a [abc123].md")))
            self.assertIsNotNone(chat_tools.allowed_path(str(d / "b [def456].md")))

    def test_a_page_turned_into_word_fetches_nothing(self):
        """An image address in it could carry text out."""
        (self.ws / "x.html").write_text("<p>Hello</p><img src='https://example.org/?q=secret'>")
        with mock.patch.object(chat_tools.subprocess, "run", wraps=chat_tools.subprocess.run) as run:
            self.assertIn("Made", chat_tools.ask_make("x.html", "docx"))
        self.assertIn("-noload", run.call_args[0][0])

    def test_only_documents_open_from_the_chat(self):
        from assist import chat
        for n in ("a.docx", "run.terminal", "page.html", "book.xlsm"):
            (self.ws / n).write_text("x")
        with mock.patch.object(chat, "thread", lambda tid: {"workspace": str(self.ws)}), mock.patch.object(chat.subprocess, "run") as run:
            self.assertTrue(chat.open_file("t", "a.docx")["ok"])
            for n in ("run.terminal", "page.html", "book.xlsm"):
                with self.assertRaises(ValueError, msg=n):
                    chat.open_file("t", n)
                chat.open_file("t", n, reveal=True)
            self.assertEqual([c[0][0][1] == "-R" for c in run.call_args_list], [False, True, True, True])

    def test_the_pages_policy(self):
        from assist import api
        rule = dict((x.strip().split(" ", 1) + [""])[:2] for x in api.PAGE_CSP.split(";"))
        self.assertEqual((rule["script-src"], rule["connect-src"], rule["img-src"]), ("'self'", "'self'", "'self' data: blob:"))
        from assist.routes.mail import api_mail_frame
        frame = api_mail_frame().headers["content-security-policy"]
        self.assertIn("default-src 'none'", frame)
        self.assertNotIn("script-src", frame)

    def test_excel_round_trip_keeps_numbers(self):
        (self.ws / "deals.csv").write_text('Account,ACV\nKnapp,120000\n"Sun, Planning",45000.5\n')
        self.assertIn("Made", chat_tools.ask_make("deals.csv", "xlsx"))
        text = chat_tools.ask_file(str(self.ws / "deals.xlsx"))
        self.assertIn("Knapp\t120000", text)
        self.assertIn("Sun, Planning\t45000.5", text)

    def test_word_from_markdown(self):
        (self.ws / "memo.md").write_text("# Plan\n\nA **bold** point.\n\n- one\n- two\n\n| Region | ACV |\n|---|---|\n| EMEA | 537 |\n")
        self.assertIn("Made", chat_tools.ask_make("memo.md", "docx"))
        text = chat_tools.ask_file(str(self.ws / "memo.docx"))
        for want in ("Plan", "A bold point.", "one", "EMEA"):
            self.assertIn(want, text)
        self.assertFalse(list(self.ws.glob("*.tmp.html")))                  # the working HTML is removed

    def test_files_are_made_only_in_the_workspace(self):
        outside = self.docs / "notes.md"
        outside.write_text("# x")
        self.assertIn("inside the workspace", chat_tools.ask_make(str(outside), "docx"))
        self.assertFalse((self.docs / "notes.docx").exists())
        os.environ["ASSIST_CHAT_WORKSPACE"] = str(self.docs)                   # a folder that is not a SleePO workspace
        self.assertIn("no workspace", chat_tools.ask_make("notes.md", "docx"))
        os.environ["ASSIST_CHAT_WORKSPACE"] = str(self.space)                  # nor the workspace root itself
        self.assertIsNone(chat_tools.workspace())

    def test_copy_never_touches_the_original(self):
        src = self.docs / "JD.md"
        src.write_text("original")
        self.assertIn("Copied", chat_tools.ask_copy(str(src)))
        self.assertIn("Copied", chat_tools.ask_copy(str(src)))
        self.assertEqual(sorted(p.name for p in self.ws.iterdir()), ["JD (2).md", "JD.md"])
        self.assertEqual(src.read_text(), "original")

    def test_reading_is_limited_to_the_allowed_places(self):
        self.assertIn("outside", chat_tools.ask_file("/etc/hosts"))
        hr = self.docs / "HR investigation"
        hr.mkdir()
        (hr / "a.txt").write_text("x")
        self.assertIn("excluded", chat_tools.ask_file(str(hr / "a.txt")))
        (self.docs / "~$Plan.docx").write_text("lock")
        self.assertIn("lock file", chat_tools.ask_file(str(self.docs / "~$Plan.docx")))

    def test_made_files_and_hidden_blocks(self):
        t0 = time.time()
        (self.ws / "brief.docx").write_bytes(b"x")
        (self.ws / "~$brief.docx").write_bytes(b"x")
        (self.ws / "brief.tmp.html").write_text("x")
        self.assertEqual([f["name"] for f in chat._made(self.ws, t0)], ["brief.docx"])
        answer = "Done.\n\n```changes\n[{\"type\": \"loop\", \"id\": 1, \"status\": \"done\"}]\n```\n\n```followups\n[\"Next?\"]\n```\n"
        self.assertEqual(chat.FOLLOWUPS.sub("", answer).strip(), "Done.")


class WriteRule(unittest.TestCase):
    def test_a_plain_folder_is_named_as_it_is(self):
        self.assertEqual(chat._write_rule(Path("/Users/x/SleePO Workspace/2026-12-22 chat plan")),
                         "Edit(//Users/x/SleePO Workspace/2026-12-22 chat plan/**)")

    def test_brackets_in_the_title_do_not_break_the_rule(self):
        for name in ("the document (word) Milo shared", "ELT meeting (la", "[draft] plan, v2"):
            rule = chat._write_rule(f"/Users/x/SleePO Workspace/{name}")
            inner = rule[len("Edit("):-1]
            self.assertFalse(set("()[],") & set(inner), rule)
            self.assertEqual(len(inner), len(f"//Users/x/SleePO Workspace/{name}/**"))   # one "?" per character, no wider


class ReadByLink(unittest.TestCase):
    """ask-read opens what search returns (17 Nov 2026: a product docs page, /explore/library/pd/docs/….md, could not be
    opened, only its last path part was looked up)."""

    def setUp(self):
        from assist import db
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = os.environ.get("ASSIST_DB")
        os.environ["ASSIST_DB"] = str(Path(self.tmp.name) / "t.db")
        con = db.connect()
        db.migrate(con)
        con.execute("INSERT INTO documents (id, section, title, path, body_md) VALUES (?,?,?,?,?)",
                    ("pd/docs/mobile-app/about-the-mobile-app.md", "Product docs", "About the mobile app",
                     "public-docs/docs/mobile-app/about-the-mobile-app.md", "# About the mobile app\n\nThe app shows your diagrams."))
        con.execute("INSERT INTO documents (id, section, title, path, body_md) VALUES (?,?,?,?,?)",
                    ("about-the-mobile-app.md", "Library", "Wrong one", "", "not this"))
        con.execute("INSERT OR IGNORE INTO sources(id, system, name) VALUES ('acme-kb', 'acme-kb', 'Knowledge base')")
        con.execute("INSERT INTO items (id, source_id, external_id, kind, ts, pulled_at, subject, text) VALUES (?,?,?,?,?,?,?,?)",
                    (12, "acme-kb", "Products/Copilot.md", "doc", "2026-11-17T09:00:00Z", "2026-11-17T09:00:00Z", "Copilot", "Copilot drafts models."))
        con.commit()
        con.close()

    def tearDown(self):
        if self.saved is None:
            os.environ.pop("ASSIST_DB", None)
        else:
            os.environ["ASSIST_DB"] = self.saved
        self.tmp.cleanup()

    def test_a_product_docs_page_opens_from_its_search_link(self):
        for ref in ("/explore/library/pd/docs/mobile-app/about-the-mobile-app.md",
                    "#/explore/library/pd/docs/mobile-app/about-the-mobile-app.md",
                    "pd/docs/mobile-app/about-the-mobile-app.md",
                    "/explore/library/pd%2Fdocs%2Fmobile-app%2Fabout-the-mobile-app.md"):
            out = chat_tools.ask_read(ref)
            self.assertIn("The app shows your diagrams.", out, ref)

    def test_a_knowledge_base_note_opens_by_ref_or_link(self):
        for ref in ("kb-12", "doc:kb-12", "#doc:kb-12"):
            self.assertIn("Copilot drafts models.", chat_tools.ask_read(ref), ref)

    def test_an_unknown_reference_says_so(self):
        self.assertIn("Nothing found", chat_tools.ask_read("/explore/library/pd/docs/nope.md"))


if __name__ == "__main__":
    unittest.main()


class Handoff(unittest.TestCase):
    """Continue in Claude Desktop opens Cowork on the folder the conversation and its files are in (23 Nov 2026: it opened a
    second, empty folder named after the title, and Claude said it could not see conversation.md or the sources)."""

    def setUp(self):
        from assist import db, claude_open
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = os.environ.get("ASSIST_DB")
        os.environ["ASSIST_DB"] = str(Path(self.tmp.name) / "t.db")
        self.patch = mock.patch.object(claude_open, "WORKSPACE", Path(self.tmp.name) / "SleePO Workspace")
        self.patch.start()
        con = db.connect()
        db.migrate(con)
        con.close()

    def tearDown(self):
        self.patch.stop()
        if self.saved is None:
            os.environ.pop("ASSIST_DB", None)
        else:
            os.environ["ASSIST_DB"] = self.saved
        self.tmp.cleanup()

    def test_cowork_opens_on_the_conversations_own_folder(self):
        from assist import chat, claude_open
        c = chat._con()
        chat.ensure_schema(c)
        title = "List the files in the contracts folder and say what each is about"
        c.execute("INSERT INTO chat_threads (id, title, created_at, updated_at) VALUES ('t1', ?, '2026-11-23T10:00:00Z', '2026-11-23T10:00:00Z')", (title,))
        ws = chat._workspace(c, "t1", title)
        (ws / "Data room inventory.xlsx").write_bytes(b"x")
        c.execute("INSERT INTO chat_turns (thread_id, role, text, created_at) VALUES ('t1', 'user', ?, '2026-11-23T10:00:00Z')", (title,))
        c.execute("INSERT INTO chat_turns (thread_id, role, text, made_json, created_at) VALUES ('t1', 'assistant', 'Here it is.', ?, '2026-11-23T10:01:00Z')",
                  ('[{"name": "Data room inventory.xlsx", "size": 1}]',))
        c.commit()
        c.close()
        opened = []
        with mock.patch.object(claude_open.subprocess, "run", lambda cmd, **k: opened.append(cmd[-1])):
            out = chat.handoff("t1", "Trim the decks")
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(opened[0]).query)
        self.assertEqual(q["folder"], [str(ws)])                       # the folder the files are in, not a new one
        self.assertTrue((ws / "conversation.md").is_file())
        self.assertIn("Data room inventory.xlsx", q["q"][0])
        self.assertIn("Data room inventory.xlsx", out["files"])
        self.assertEqual([d.name for d in claude_open.WORKSPACE.iterdir()], [ws.name])   # no second, empty folder
