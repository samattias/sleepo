"""The user's bets, added and changed in the app (assist/bets.py, 24 Dec 2026)."""
import json
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import _home  # noqa: F401  (a made-up person and folders, before assist is imported)
from assist import bets, chat_context, db, entities, initiatives, onboarding, soul, tasks


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="assist-test-bets-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        (self.dir / "memory" / "context").mkdir(parents=True)
        for what, value in ((mock.patch.object(db, "ASSIST", self.dir), None), (mock.patch.dict("os.environ", {"ASSIST_DB": str(self.dir / "t.db")}), None)):
            what.start()
            self.addCleanup(what.stop)
        self.con = db.connect()
        self.addCleanup(self.con.close)
        db.migrate(self.con)

    def seed(self):
        return json.loads((self.dir / "memory/context/initiatives.json").read_text())

    def row(self, slug):
        return dict(self.con.execute("SELECT * FROM initiatives WHERE slug=?", (slug,)).fetchone())


class Save(Base):
    def test_a_new_bet_is_on_the_list_and_in_the_file(self):
        self.assertEqual(bets.save(self.con, [{"name": "  Cut   churn ", "goal": "Under 5% by June", "weight": 9}]), ["cut-churn"])
        r = self.row("cut-churn")
        self.assertEqual((r["name"], r["goal"], r["weight"], r["active"]), ("Cut churn", "Under 5% by June", 5, 1))
        self.assertEqual([(x["slug"], x["weight"]) for x in self.seed()["initiatives"]], [("cut-churn", 5)])

    def test_only_what_is_given_changes(self):
        bets.save(self.con, [{"name": "Cut churn", "goal": "Under 5% by June", "weight": 4}])
        self.con.execute("UPDATE initiatives SET v2mom='Method 2', key_people='[\"Maya Chen\"]', themes='[\"Renewals\"]', match_regex='churn|renewal', profile_md='# Notes'")
        self.con.commit()
        bets.save(self.con, [{"slug": "cut-churn", "weight": 2}])
        bets.save(self.con, [{"slug": "cut-churn", "name": "Keep customers"}])
        r = self.row("cut-churn")
        self.assertEqual((r["name"], r["weight"], r["goal"], r["v2mom"], r["key_people"], r["themes"], r["match_regex"], r["profile_md"]),
                         ("Keep customers", 2, "Under 5% by June", "Method 2", '["Maya Chen"]', '["Renewals"]', "churn|renewal", "# Notes"))
        bets.save(self.con, [{"slug": "cut-churn", "goal": ""}])   # a goal he empties is empty
        self.assertIsNone(self.row("cut-churn")["goal"])

    def test_the_file_keeps_what_only_it_holds(self):
        p = self.dir / "memory/context/initiatives.json"
        p.write_text(json.dumps({"_about": "mine", "initiatives": [{"slug": "cut-churn", "name": "Cut churn", "weight": 3, "files": ["churn.md"], "regex": "churn"}], "folds": [["old", "cut-churn", "Old"]]}))
        bets.save(self.con, [{"name": "Cut churn", "weight": 5}])
        d = self.seed()
        self.assertEqual((d["_about"], d["folds"], d["initiatives"][0]["files"], d["initiatives"][0]["weight"], d["initiatives"][0]["regex"]),
                         ("mine", [["old", "cut-churn", "Old"]], ["churn.md"], 5, "churn"))

    def test_a_file_the_user_broke_is_left_alone(self):
        p = self.dir / "memory/context/initiatives.json"
        p.write_text("{ not json")
        bets.save(self.con, [{"name": "Cut churn"}])
        self.assertEqual(p.read_text(), "{ not json")
        self.assertEqual(self.row("cut-churn")["weight"], 3)

    def test_no_name_and_a_name_that_is_taken_are_refused_in_words(self):
        bets.save(self.con, [{"name": "Cut churn"}, {"name": "Open Japan"}])
        with self.assertRaisesRegex(ValueError, "needs a name"):
            bets.save(self.con, [{"slug": "cut-churn", "name": "  "}])
        with self.assertRaisesRegex(ValueError, "already have a bet called “Open Japan”"):
            bets.save(self.con, [{"slug": "cut-churn", "name": "open japan"}])
        with self.assertRaisesRegex(ValueError, "no longer there"):
            bets.save(self.con, [{"slug": "gone", "weight": 2}])
        self.assertEqual(bets.save(self.con, [{"goal": "no name"}]), [])

    def test_setting_up_again_empties_nothing(self):
        bets.save(self.con, [{"name": "Cut churn", "goal": "Under 5% by June", "weight": 4}])
        self.con.execute("UPDATE initiatives SET v2mom='Method 2', key_people='[\"Maya Chen\"]', match_regex='churn'")
        self.con.commit()
        rows = onboarding.save_initiatives(self.con, [{"name": "Cut churn", "goal": "", "weight": 5}, {"name": "Open Japan", "goal": "Two partners", "weight": 3}])
        r = self.row("cut-churn")
        self.assertEqual((r["weight"], r["goal"], r["v2mom"], r["key_people"], r["match_regex"]), (5, "Under 5% by June", "Method 2", '["Maya Chen"]', "churn"))
        self.assertEqual([x["name"] for x in rows], ["Cut churn", "Open Japan"])


class SetAside(Base):
    def test_a_bet_set_aside_comes_back_whole(self):
        bets.save(self.con, [{"name": "Cut churn", "goal": "Under 5%", "weight": 4}, {"name": "Open Japan"}])
        self.con.execute("UPDATE initiatives SET match_regex='churn' WHERE slug='cut-churn'")
        self.con.commit()
        self.assertTrue(bets.set_aside(self.con, "cut-churn"))
        self.assertEqual([x["slug"] for x in initiatives.portfolio(self.con)], ["open-japan"])
        self.assertEqual(bets.aside(self.con), [{"slug": "cut-churn", "name": "Cut churn"}])
        self.assertEqual(([x["slug"] for x in self.seed()["initiatives"]], [x["slug"] for x in self.seed()["set_aside"]]), (["open-japan"], ["cut-churn"]))
        self.assertFalse(initiatives.detail(self.con, "cut-churn")["active"])
        self.assertTrue(bets.set_aside(self.con, "cut-churn", False))
        r = self.row("cut-churn")
        self.assertEqual((r["active"], r["weight"], r["goal"], r["match_regex"], bets.aside(self.con)), (1, 4, "Under 5%", "churn", []))
        self.assertEqual(self.seed()["set_aside"], [])

    def test_its_tasks_stay_and_no_longer_rank_by_it(self):
        bets.save(self.con, [{"name": "Cut churn", "weight": 5}])
        tid = tasks.create(self.con, {"title": "Call Acme", "initiative": "Cut churn"})
        weight = lambda: next(t["weight"] for t in tasks.listing(self.con)["tasks"] if t["id"] == tid)
        self.assertEqual(weight(), 5)
        bets.set_aside(self.con, "cut-churn")
        self.assertIsNone(weight())

    def test_adding_it_again_by_name_brings_it_back(self):
        bets.save(self.con, [{"name": "Cut churn", "goal": "Under 5%"}])
        bets.set_aside(self.con, "cut-churn")
        self.assertEqual(bets.save(self.con, [{"name": "cut churn", "weight": 5}]), ["cut-churn"])
        self.assertEqual((self.row("cut-churn")["active"], self.row("cut-churn")["goal"], self.seed()["set_aside"]), (1, "Under 5%", []))

    def test_there_is_no_such_bet(self):
        self.assertFalse(bets.set_aside(self.con, "gone"))


class Words(Base):
    """What a bet is found by: the user's own words, or the ones SleePO chose once."""

    def bet(self, slug="cut-churn"):
        return initiatives.by_slug(self.con, slug)

    def test_whole_words_singular_or_plural_and_any_capitals(self):
        rx = entities.words_re("churn|price list|\\bSKUs?\\b")
        for text, found in (("Churn is up", True), ("two PRICE LISTS", True), ("the sku", True), ("churning", False), ("unchurned", False), ("a price", False)):
            self.assertEqual(bool(rx.search(text)), found, text)
        self.assertTrue(entities.words_re("(?i)roadmap").search("Roadmap review"))
        self.assertIsNone(entities.words_re("(broken"))
        self.assertIsNone(entities.words_re(None))

    def test_the_bet_with_most_of_its_words_in_the_text_comes_first(self):
        bets.save(self.con, [{"name": "Open Japan", "weight": 5, "words": "partner, Lisbon"}, {"name": "Cut churn", "weight": 2, "words": "renewal, churn, at-risk"}])
        self.assertEqual(initiatives.regex_names(self.con, "Partner renewals: churn is up"), ["Cut churn", "Open Japan"])
        self.assertEqual(initiatives.regex_names(self.con, "Lunch"), [])

    def test_only_words_that_tell_it_apart_are_kept(self):
        self.con.execute("INSERT INTO people(name) VALUES ('Maya Chen')")
        texts = ["the customer wrote"] * 40 + ["renewal at risk"] * 3
        self.assertEqual(bets.usable(["renewal", "Renewal", "customer", "maya", "maya chen", "call", "a.*b", "x", "health score", 7], texts, {"maya", "maya chen"}),
                         ["renewal", "health score"])

    def test_chosen_once_and_again_only_for_another_name_or_goal(self):
        bets.save(self.con, [{"name": "Cut churn", "goal": "Under 5%"}])
        self.assertTrue(bets.needs_words(self.con, self.bet()))
        with mock.patch("assist.llm.run", return_value='{"words": ["churn", "renewal", "call"]}') as run:
            bets._choose(self.con, self.bet(), ["Renewal risk at Acme"], [])
        self.assertIn("Renewal risk at Acme", run.call_args[0][0])
        self.assertEqual((self.bet()["match_regex"], self.seed()["initiatives"][0]["regex"]), ("churn|renewal", "churn|renewal"))
        self.assertFalse(bets.needs_words(self.con, self.bet()))
        bets.save(self.con, [{"slug": "cut-churn", "weight": 5}])
        self.assertFalse(bets.needs_words(self.con, self.bet()))
        bets.save(self.con, [{"slug": "cut-churn", "goal": "Under 3%"}])
        self.assertTrue(bets.needs_words(self.con, self.bet()))

    def test_none_found_is_not_asked_for_again(self):
        bets.save(self.con, [{"name": "Cut churn"}])
        with mock.patch("assist.llm.run", return_value='{"words": []}'):
            bets._choose(self.con, self.bet(), [], [])
        self.assertIsNone(self.bet()["match_regex"])
        self.assertFalse(bets.needs_words(self.con, self.bet()))

    def test_words_the_user_wrote_are_theirs(self):
        bets.save(self.con, [{"name": "Cut churn"}])
        with mock.patch("assist.llm.run", return_value='{"words": ["churn"]}'):
            bets._choose(self.con, self.bet(), [], [])
        bets.save(self.con, [{"slug": "cut-churn", "words": "churn"}])   # the form sends them back as they were: still SleePO's
        self.assertIn("cut-churn", bets._made(self.con))
        bets.save(self.con, [{"slug": "cut-churn", "words": "churn, Renewal,  health   score, (x"}])
        self.assertEqual((self.bet()["match_regex"], self.seed()["initiatives"][0]["regex"]), ("churn|Renewal|health score", "churn|Renewal|health score"))
        bets.save(self.con, [{"slug": "cut-churn", "name": "Keep customers"}])
        self.assertFalse(bets.needs_words(self.con, self.bet()))
        self.assertEqual(initiatives.detail(self.con, "cut-churn")["words"], ["churn", "Renewal", "health score"])

    def test_a_pattern_that_says_more_than_words_is_not_shown_as_words(self):
        self.assertEqual(bets.plain_words("pricing|\\bcredits?\\b|price list"), ["pricing", "credit", "price list"])
        self.assertIsNone(bets.plain_words("plan ?9|agentic (?:process )?foundation"))
        self.assertEqual(bets.plain_words(None), [])


class Fill(Base):
    def item(self, subject, text="", kind="mail", ts=None):
        self.con.execute("INSERT OR IGNORE INTO sources(id, system, name) VALUES ('mail','mail','Mail')")
        return self.con.execute("INSERT INTO items(source_id, external_id, kind, ts, pulled_at, from_name, subject, text, noise) VALUES ('mail',hex(randomblob(8)),?,?,?,'Maya Chen',?,?,0)",
                                (kind, ts or db.now(), db.now(), subject, text)).lastrowid

    def test_a_new_bet_gets_what_sleepo_already_holds_and_only_what_it_was_shown(self):
        bets.save(self.con, [{"name": "Cut churn", "goal": "Renewals above 95%"}, {"name": "Open Japan"}])
        risk, lunch, near = self.item("Hello", "x" * 900 + " Acme will not take the renewal"), self.item("Lunch"), self.item("Acme is unhappy")
        old = self.item("Renewal", ts="2020-01-01T00:00:00Z")
        self.con.execute("INSERT INTO tagged(ref_type, ref_id, tagged_at) VALUES ('item',?,?)", (risk, db.now()))   # read before this bet existed
        self.con.commit()
        seen = {}

        def batch(_, registry, b):
            seen.update(registry=registry, b=b)
            return [{"ref": f"I{risk}", "tags": [{"slug": "cut-churn", "c": 0.9, "why": "Acme may not renew"}, {"slug": "open-japan", "c": 0.9}]},
                    {"ref": f"I{lunch}", "tags": [{"slug": "cut-churn", "c": 0.9}]}]
        with mock.patch.object(bets, "_sounds_like", return_value={("item", near): "Acme is unhappy", ("item", old): "Renewal"}), \
                mock.patch("assist.llm.run", return_value='{"words": ["churn", "renewal"]}'), mock.patch.object(initiatives, "_tag_batch", side_effect=batch):
            got = bets.fill(self.con, "cut-churn", log=lambda *_: None)
        self.assertEqual(got, {"records": 2, "links": 1})
        self.assertEqual([x[:2] for x in seen["b"]], [("item", risk), ("item", near)])   # the one with its words first; not Lunch, not an old one
        self.assertIn("will not take the renewal", seen["b"][0][2])   # the part that says why, not the start of a long mail
        self.assertNotIn("Open Japan", seen["registry"])   # this bet alone
        self.assertEqual([tuple(r) for r in self.con.execute("SELECT ref_id, reason FROM mentions WHERE entity_type='initiative' AND source='claude'")], [(risk, "Acme may not renew")])

    def test_a_page_opened_twice_follows_the_run_there_is(self):
        go = threading.Event()
        with mock.patch.object(initiatives, "draft_update", side_effect=lambda *_: go.wait(5)) as write:
            one, two = initiatives.start("update", "cut-churn"), initiatives.start("update", "cut-churn")
            other = initiatives.start("update", "open-japan")
            go.set()
            for j in (one, other):
                for _ in range(100):
                    if not j["running"]:
                        break
                    time.sleep(0.02)
        self.assertIs(one, two)
        self.assertIsNot(one, other)
        self.assertEqual((write.call_count, one["ok"], other["ok"]), (2, True, True))

    def test_a_message_relayed_from_slack_is_its_authors(self):
        i = self.item(None, "[slack] <Maya Chen> The renewal is signed", kind="channel")
        r = initiatives.records(self.con, "item", [i])[i]
        self.assertEqual((r["who"], r["title"], r["gist"]), ("Maya Chen", "The renewal is signed", "The renewal is signed"))
        self.assertIn("from Maya Chen", bets._records(self.con, entities.words_re("renewal"), {})[0][2])

    def test_one_long_thread_does_not_fill_it_alone(self):
        for n in range(9):
            self.item("Re: " * (n % 3) + "Acme renewal", "renewal")
        self.assertEqual(len(bets._records(self.con, entities.words_re("renewal"), {})), 4)

    def test_nothing_found_files_nothing(self):
        bets.save(self.con, [{"name": "Cut churn", "words": "churn"}])
        with mock.patch.object(initiatives, "_tag_batch") as run:
            self.assertEqual(bets.fill(self.con, "cut-churn", log=lambda *_: None), {"records": 0, "links": 0})
        run.assert_not_called()

    def test_the_refresh_fills_bets_that_have_no_words_yet(self):
        bets.save(self.con, [{"name": "Cut churn"}, {"name": "Open Japan", "words": "Lisbon"}, {"name": "Old one"}])
        bets.set_aside(self.con, "old-one")
        with mock.patch.object(bets, "fill", side_effect=RuntimeError("no Claude")) as fill:
            initiatives.tag(self.con, log=lambda *_: None)   # one that fails does not stop the rest
        self.assertEqual([c[0][1] for c in fill.call_args_list], ["cut-churn"])


class Writers(Base):
    def test_the_strategy_page_carries_the_bets_as_they_are_now(self):
        self.assertEqual(soul.read(soul.STRATEGY), "")   # nothing set: nothing said
        bets.save(self.con, [{"name": "Cut churn", "goal": "Renewals above 95%", "weight": 5}, {"name": "Open Japan", "weight": 2}])
        self.assertEqual(soul.read(soul.STRATEGY), "## Bets now, by weight (5 matters most)\n- Cut churn: 5. Goal: Renewals above 95%\n- Open Japan: 2\n")
        (self.dir / "memory/context/strategy.md").write_text("# Strategy frame\n\n## Vision in one line\nGrow what we keep.\n\n## Bets\nCut churn first.\n")
        t = soul.read(soul.STRATEGY)
        self.assertLess(t.index("Bets now"), t.index("Vision in one line"))
        self.assertIn("- Cut churn: 5\n", t)   # the page says what it is about: no need to repeat the goal

    def test_the_assistant_gets_them_once(self):
        bets.save(self.con, [{"name": "Cut churn", "goal": "Renewals above 95%", "weight": 5}])
        self.assertNotIn("Bets now", chat_context._page(soul.STRATEGY, skip=("Bets now",)))


if __name__ == "__main__":
    unittest.main()
