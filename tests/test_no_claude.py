"""A Mac without Claude Code or Apple Mail, as a new install may be (24 Dec 2026): said in words, never as a raw error."""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from assist import applemail, chat, db, llm, topics


class NoClaude(unittest.TestCase):
    def setUp(self):
        for p in (mock.patch.object(llm, "CLAUDE", "/nowhere/claude"), mock.patch.dict(os.environ, {"PATH": "/nowhere"})):
            p.start()
            self.addCleanup(p.stop)

    def test_a_run_says_what_to_do(self):
        kept = []
        with mock.patch.object(llm, "_record", side_effect=kept.append), self.assertRaisesRegex(RuntimeError, "isn't on this Mac yet"):
            llm.run("hello", "/tmp", purpose="test")
        self.assertEqual((kept[0]["ok"], kept[0]["error"]), (0, llm.NO_CLAUDE))
        with self.assertRaisesRegex(RuntimeError, "Run setup again"):
            llm.Session(purpose="test")
        self.assertEqual(chat._plain_error(llm.NO_CLAUDE), llm.NO_CLAUDE)

    def test_another_missing_folder_is_not_blamed_on_claude(self):
        with self.assertRaises(FileNotFoundError):
            llm.popen(["/bin/echo"], cwd="/nowhere/at/all")


class NoMail(unittest.TestCase):
    def test_mail_never_opened_is_no_mail_not_an_error(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"HOME": home}):
            with self.assertRaisesRegex(applemail.NoAccess, "no mail store"):
                applemail.index_path()
            self.assertEqual(applemail.drafts(None), [])


class NothingRead(unittest.TestCase):
    def test_an_empty_install_starts_no_topics_run(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"ASSIST_DB": str(Path(d) / "t.db")}):
            con = db.connect()
            db.migrate(con)
            self.assertIsNone(topics.stale(con, {}))
            con.close()


if __name__ == "__main__":
    unittest.main()
