"""The soul pages reach the agents whole (assist/soul.py): headed sections, not the first N characters; a renamed section falls
back to the whole page; every section an agent is meant to carry exists in the live pages.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import re
import unittest
from pathlib import Path
from unittest import mock

from assist import db, soul

PAGE = """---
title: Test
owner: Sam
---
# Test page

Intro line.

## Beliefs
- one

## How the assistant must apply this
**1. Rule one.**
- detail

## Still to add (Sam)
- later
"""


class Parse(unittest.TestCase):
    def test_sections_drop_frontmatter_and_title(self):
        s = soul.sections(PAGE)
        self.assertEqual([h for h, _ in s], ["", "Beliefs", "How the assistant must apply this", "Still to add (Sam)"])
        self.assertEqual(s[0][1], "Intro line.")
        self.assertNotIn("owner:", "".join(b for _, b in s))

    def test_page_skips_notes_to_sam(self):
        with mock.patch.object(soul, "_raw", return_value=PAGE):
            p = soul.page("company")
        self.assertIn("### Beliefs", p)
        self.assertIn("Rule one", p)
        self.assertNotIn("later", p)

    def test_missing_section_falls_back_to_whole_page(self):
        with mock.patch.object(soul, "_raw", return_value=PAGE):
            t, missing = soul.text("company", ["Renamed heading"])
        self.assertEqual(missing, ["Renamed heading"])
        self.assertIn("Rule one", t)
        self.assertIn("Beliefs", t)


class Filled(unittest.TestCase):
    """A new user's pages still hold the questions they were set up with: no agent reads those as rules (24 Dec 2026)."""
    def test_no_page_of_a_new_user_asks_the_model_to_fill_it_in(self):
        root = Path(__file__).resolve().parent.parent / "templates/data/memory"
        pages = [f for f in root.rglob("*.md") if f.name != "README.md"]
        self.assertGreater(len(pages), 6)
        for f in pages:
            out = soul.filled(f.read_text())
            self.assertNotRegex(out, r"(?m)^\s*(?:- )?_[^_\n]+", f.name)
            self.assertNotRegex(out, r"(?m)^## .+\n+(?=## |\Z)", f.name)   # no heading without words

    def test_what_the_user_wrote_stays(self):
        mine = "# Voice\n\n## Email\n_Never more than five lines._\nGreeting: Hi.\n\n## Slack\n_How you write in Slack, if you use it._\n\n## Teams\n- _Anything else: mornings kept free, meetings clustered, buffers._\n- One line.\n"
        out = soul.filled(mine)
        self.assertIn("_Never more than five lines._", out)
        self.assertIn("Greeting: Hi.", out)
        self.assertNotIn("Slack", out)
        self.assertIn("## Teams\n- One line.", out)


class Starter(unittest.TestCase):
    """Against the pages a new user starts with: every section an agent is meant to carry is there, with the rules that make
    drafts and briefs good (24 Dec 2026: a new user had half of them)."""

    def test_every_section_an_agent_carries_exists(self):
        for key, label, name, wanted, how in soul.USES:
            if how == "carried" and wanted:
                for w in wanted:
                    self.assertIsNotNone(soul.section(name, w), f"{label}: '{w}' not found in {soul.FILES[name]}")

    def test_actions_and_brief_get_every_rule(self):
        # The old prompts took the first 1,400-1,500 characters of soul.md and lost all eight rules.
        for agent in ("todo", "brief", "initiatives", "strategy"):
            b = soul.block(agent)
            for rule in ("Treat statements as claims", "Weigh the source", "Say how confident you are", "keep judgements private"):
                self.assertIn(rule, b, f"{agent} is missing '{rule}'")
            self.assertIn(soul.titles()["cpo"], b)
            self.assertNotIn("owner: Sam", b)
            self.assertNotIn("Still to add", b)

    def test_replies_and_cowork_carry_the_drafting_rules(self):
        self.assertIn(soul.titles()["cpo"], soul.block("replies"))
        self.assertTrue(soul.block("cowork").strip())
        self.assertNotIn("How SleePO applies this", soul.block("replies"))

    def test_nesting(self):
        b = soul.block("prep", level=1)
        self.assertTrue(b.startswith("# " + soul.TITLES["company"]))
        self.assertRegex(b, r"(?m)^## How the assistant must apply this")

    def test_agents_without_carried_text(self):
        self.assertEqual(soul.block("speakers"), "")
        self.assertEqual(soul.block("no-such-agent"), "")

    def test_uses_report(self):
        u = soul.uses()
        self.assertEqual(set(u), {"company", "cpo", "sleepo"})
        self.assertTrue(all(x["exists"] for x in u.values()))
        self.assertFalse([x for v in u.values() for x in v["used_by"] if x["missing"]])


@unittest.skipUnless(_home.REAL == _home.ROOT and (_home.REAL / soul.FILES["company"]).exists(), "a copy of the code without the user's own pages")
class Live(Starter):
    """The same against the user's own pages, read only: if they rename a heading an agent relies on, this says which. Only
    where the code and the pages share a folder; elsewhere `assist.cli doctor` and the Soul tab say it."""
    def setUp(self):
        from assist import profile
        p = mock.patch.object(db, "ASSIST", _home.REAL)
        p.start()
        self.addCleanup(p.stop)
        profile.use(_home.REAL_PROFILE or _home.PROFILE)
        self.addCleanup(profile.use, None)


class OneWayIn(unittest.TestCase):
    def test_prompts_read_the_souls_through_this_module(self):
        # One way in, so a prompt cannot go back to clipping the page. (The importer only files the pages in the library.)
        for p in sorted((db.APP / "assist").glob("*.py")):
            if p.name not in ("soul.py", "importer.py"):
                self.assertIsNone(re.search(r"context/(cpo-)?soul\.md|\"soul\.md\"", p.read_text()), f"{p.name} reads a soul page directly")


if __name__ == "__main__":
    unittest.main()
