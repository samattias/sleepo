"""What the assistant knows before it looks anything up (assist/chat_context.py; 24 Dec 2026): the background from the
user's own pages, nothing for the ones they have not filled in, the context files inside the question, the first look, and
what was said before about the thing on screen. Made-up people and companies only.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests -p test_chat_context.py"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import re
import shutil
import unittest
from pathlib import Path
from unittest import mock

from assist import chat_context, chat_prompt, db, lookup, profile, soul
from tests.test_lookup import Base, ago

ROOT = Path(__file__).resolve().parent.parent


class Pages(Base):
    """The user's folder is a temporary one: with the templates a new user gets, or with nothing."""
    def setUp(self):
        super().setUp()
        self.home = self.dir / "home"
        (self.home / "memory/context").mkdir(parents=True)
        for m in (db, soul):
            p = mock.patch.object(m, "ASSIST", self.home)
            if hasattr(m, "ASSIST"):
                p.start()
                self.addCleanup(p.stop)

    def write(self, rel, text):
        (self.home / rel).write_text(text)

    def test_a_new_users_unfilled_pages_say_nothing(self):
        for f in (ROOT / "templates/data/memory").rglob("*.md"):
            to = self.home / "memory" / f.relative_to(ROOT / "templates/data/memory")
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(f, to)
        out = chat_context.background(self.con)
        self.assertNotRegex(out, r"(?m)^\s*_[^_\n]+_\s*$")      # no "fill this in" line reaches the model
        self.assertEqual(re.findall(r"(?m)^# .+\n(?=\s*(?:# |\Z))", out), [])   # and no heading without words

    def test_with_nothing_set_up_it_still_says_who_the_user_is(self):
        out = chat_context.background(self.con)
        self.assertTrue(out.startswith("# Who "), out[:80])

    def test_the_users_own_pages_are_there(self):
        self.write("memory/context/strategy.md", "# Strategy\n\n## Where we are going\nOne product that people open every day.\n\n| Weight | Bet |\n|---|---|\n| 5 | Platform |\n")
        self.write("memory/glossary.md", "# Glossary\n\n## Terms\n| Term | Meaning |\n|---|---|\n| **PLG** | Growth led by the product, see [the note](x.md) |\n\n## People\n| Name | Role |\n|---|---|\n| Ana | Sales |\n")
        self.write("memory/context/preferences.md", "# How I write\n\n## Email\nShort. Purpose first.\n\n## Meeting prep\nBriefs of one page.\n")
        out = chat_context.background(self.con)
        self.assertIn("One product that people open every day.", out)
        self.assertNotIn("| 5 | Platform |", out)              # the initiatives come from the database, not from the page's table
        self.assertIn("PLG", out)
        self.assertIn("Growth led by the product, see the note", out)
        self.assertNotIn("Ana: Sales", out)
        self.assertIn("Short. Purpose first.", out)
        self.assertNotIn("Briefs of one page.", out)           # the brief writer's

    def test_the_same_text_for_every_question(self):   # or it is never read from the cache
        with mock.patch("assist.promptkit.USER", chat_context.USER):
            self.assertEqual(chat_prompt.system(self.con), chat_prompt.system(self.con))


class WithTheQuestion(Base):
    def test_the_context_files_ride_with_the_question(self):
        ws = self.dir / "ws"
        ws.mkdir()
        (ws / "Page context.md").write_text("The price is 40.")
        (ws / "notes.md").write_text("not this one")
        out = chat_context.given(ws)
        self.assertIn("The price is 40.", out)
        self.assertIn('file="Page context.md"', out)
        self.assertNotIn("not this one", out)
        with mock.patch.object(chat_context, "GIVEN", 3000):
            (ws / "Page context.md").write_text("word " * 2000)
            out = chat_context.given(ws)
        self.assertIn("the rest is in", out)
        self.assertLess(len(out), 3600)
        self.assertEqual(chat_context.given(None), "")

    def test_the_first_look_names_the_person_and_the_first_hits(self):
        self.con.execute("INSERT INTO people(id, name, title, active) VALUES (7, 'Ana Thorne', 'Head of Sales', 1)")
        self.con.execute("INSERT INTO people_aliases(person_id, alias) VALUES (7, 'ana thorne'), (7, 'ana')")
        desk = lookup.Desk(self.con, private=True, own=True)
        with mock.patch.object(desk, "search", return_value="[e-1] email · Price list\n  The price is 40"):
            out = chat_context.start(self.con, desk, "What did Ana say about the price?")
        self.assertIn("Head of Sales", out)
        self.assertIn("The price is 40", out)
        self.assertIn("a start, not the answer", out)
        self.assertEqual(desk.trail, [])   # nothing the assistant did

    def test_with_something_on_screen_only_what_was_said_about_it(self):
        self.mail(1, "Can we agree the discount?", thread="t1")
        self.con.execute("INSERT INTO chat_threads(id, title, created_at, updated_at, draft_of) VALUES ('a', 'Renewal', ?, ?, 'reply:1')", (ago(2), ago(2)))
        self.con.execute("INSERT INTO chat_turns(thread_id, role, text, created_at) VALUES ('a', 'user', 'Leave the training out', ?)", (ago(2),))
        self.con.commit()
        desk = lookup.Desk(self.con, private=True, own=True)
        with mock.patch.object(desk, "search", side_effect=AssertionError("no search when the thing is on screen")):
            out = chat_context.start(self.con, desk, "Draft the reply", {"kind": "email", "ref": "1"})
            self.assertIn("Leave the training out", out)
            desk.here = "a"
            self.assertEqual(chat_context.start(self.con, desk, "Draft the reply", {"kind": "email", "ref": "1"}), "")

    def test_the_time_is_said_where_the_user_is(self):
        self.assertRegex(chat_context.now(self.con, meetings=False), r"^It is \w+day \d+ \w+ \d{4}, \d\d:\d\d\.$")


if __name__ == "__main__":
    unittest.main()
