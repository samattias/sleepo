"""The next best action on an initiative or a topic (assist/next_action.py; Sam, 30 Nov 2026): one action from the subject's
own pack, kept only with references the pack holds and people it names; a message needs the conversation it answers; what is
in progress and what Sam turned down go to the run; a newer status makes it stale; taking it starts an Ask SleePO conversation
whose first message is the action; reading writes nothing.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from assist import chat, claude_open, next_action as na
from tests.test_initiative_work import InitiativeWork, ago


class NextAction(InitiativeWork):
    def setUp(self):
        super().setUp()
        self.jobs = tempfile.TemporaryDirectory()
        self.dirs = mock.patch.object(na, "JOB_DIR", Path(self.jobs.name))
        self.dirs.start()
        self.prompts = []

    def tearDown(self):
        self.dirs.stop()
        self.jobs.cleanup()
        super().tearDown()

    def model(self, answer):
        def run(prompt):
            self.prompts.append(prompt)
            return json.dumps(answer)
        return run

    def email(self, **kw):
        a = {"kind": "email", "title": "Email Finley to lock the NWT proposal scope before Monday",
             "why": "Finley says the proposal is due Monday 2 Nov [S1] [S99].", "to": ["Finley Kirby", "Someone Invented"],
             "brief": "Ask Finley to confirm the scope and the POC price [S1].", "refs": ["S1", "X5"]}
        return {**a, **kw}

    def test_an_action_keeps_only_what_the_pack_holds(self):
        rec = na.write_now(self.con, "plt-nova", run_model=self.model(self.email()))
        self.assertEqual(rec["kind"], "email")
        self.assertEqual(list(rec["refs"]), ["S1"])                                  # an unknown reference is removed
        self.assertNotIn("[S99]", rec["why"])
        self.assertIn("[S1]", rec["why"])
        self.assertEqual(rec["to"], ["Finley Kirby"])                               # a name the pack does not hold is dropped
        self.assertNotIn("[S1]", rec["brief"])
        self.assertIn("# Initiative: PLT / NOVA", self.prompts[0])                  # the page's own pack, as untrusted context
        self.assertIn("<context>", self.prompts[0])
        with self.assertRaises(ValueError):                                          # nothing the material supports: not kept
            na.write_now(self.con, "plt-nova", run_model=self.model(self.email(refs=["X1"], why="Because.")))
        linked = na.write_now(self.con, "plt-nova", run_model=self.model(self.email(
            why="Finley asked for dates [0:07:10](#/meetings/m-7?t=430). The [offer](#/mail?open=5) is out [S1].")))
        self.assertEqual(linked["why"], "Finley asked for dates. The offer is out [S1].")   # an address copied from the material is not for reading
        none = na.write_now(self.con, "plt-nova", run_model=self.model({"kind": "none", "why": "It waits on Finley until Monday [S1]."}))
        self.assertEqual((none["kind"], none["title"], none["why"]), ("none", "", "It waits on Finley until Monday."))

    def test_a_message_needs_its_conversation(self):
        rec = na.write_now(self.con, "plt-nova", run_model=self.model(self.email(kind="message")))
        self.assertEqual(rec["kind"], "email")                                       # S1 is an email: the same ask as an email
        self.con.execute("INSERT OR IGNORE INTO sources(id, system, name) VALUES ('teams', 'teams', 'Teams')")
        chat_item = self.item("teams", "chat", "Finley in DM", "Finley Kirby", "Can you confirm the NWT scope?")
        self.con.execute("INSERT INTO chat_messages(item_id, source_id, external_id, conversation_id, conversation_name, conversation_kind, author, sent_at, body_text) "
                         "VALUES (?, 'teams', 'x1', 'c1', 'Finley Kirby', 'oneOnOne', 'Finley Kirby', ?, 'Can you confirm the NWT scope?')", (chat_item, ago(0)))
        self.con.execute("INSERT INTO mentions(ref_type, ref_id, entity_type, entity_id, confidence, source, verdict) VALUES ('item',?,'initiative',?,1.0,'claude','confirmed')",
                         (chat_item, self.ini))
        self.con.commit()
        md, refs, _ = __import__("assist.initiative_work", fromlist=["x"]).pack(self.con, "plt-nova", n=40)
        k = next(k for k, v in refs.items() if v.get("ref_id") == chat_item)
        rec = na.write_now(self.con, "plt-nova", run_model=self.model(self.email(kind="message", refs=[k], why=f"Finley asked in Teams [{k}].")))
        self.assertEqual((rec["kind"], rec["item_id"], rec["app"]), ("message", chat_item, "teams"))

    def test_turned_down_and_in_progress_go_to_the_run_and_newer_material_makes_it_stale(self):
        rec = na.write_now(self.con, "plt-nova", run_model=self.model(self.email()))
        na._keep(self.con, "plt-nova", rec)
        self.assertEqual(na.stale(self.con, "plt-nova", na.latest("plt-nova")), "")
        na._mark("plt-nova", "dismissed")                                           # Something else: not this one again
        na.write_now(self.con, "plt-nova", run_model=self.model(self.email(title="Draft the NWT co-design one-pager", kind="document")))
        self.assertIn("Not this", self.prompts[-1])
        self.assertIn("Email Finley to lock the NWT proposal scope", self.prompts[-1])
        # a status written after the action, once the action is old enough, makes it stale
        old = dict(na.latest("plt-nova"), created_at=ago(1), basis=ago(2))
        na._save("plt-nova", old)
        self.con.execute("INSERT INTO initiative_updates(initiative_id, health, status_line, drafted_at, approved_at) VALUES (?, 'at risk', 'NWT slipped', ?, ?)",
                         (self.ini, ago(0), ago(0)))
        self.con.commit()
        self.assertEqual(na.stale(self.con, "plt-nova", na.latest("plt-nova")), "new material")
        self.assertEqual(na.stale(self.con, "plt-nova", None), "none yet")

    def test_state_reads_only(self):
        na._keep(self.con, "plt-nova", na.write_now(self.con, "plt-nova", run_model=self.model(self.email())))
        db_file = Path(self.tmp.name) / "t.db"
        before = db_file.stat().st_mtime_ns
        s = na.state(self.con, "plt-nova")
        self.assertEqual(s["action"]["title"], "Email Finley to lock the NWT proposal scope before Monday")
        self.assertNotIn("history", s["action"])
        self.assertFalse(s["running"])
        self.assertEqual(db_file.stat().st_mtime_ns, before)
        with self.assertRaises(ValueError):
            na.file_key("../../etc")

    def test_taking_it_starts_the_conversation_with_the_action(self):
        tid = self.topic()
        self.con.commit()
        slug = f"topic:{tid}"
        na._keep(self.con, slug, na.write_now(self.con, slug, run_model=self.model(self.email())))
        ws, saved = tempfile.TemporaryDirectory(), claude_open.WORKSPACE
        claude_open.WORKSPACE = Path(ws.name)
        try:
            with mock.patch.dict(os.environ, {"ASSIST_DB": str(Path(self.tmp.name) / "t.db")}), mock.patch.object(chat, "summarize_later", lambda t: None):
                out = na.take(self.con, slug)
                self.assertEqual(out["prompt"], "Write the email: Email Finley to lock the NWT proposal scope before Monday")
                t = chat.thread(out["thread"])
                self.assertIn("**Next best action:** Email Finley to lock the NWT proposal scope", t["turns"][1]["text"])
                self.assertNotIn("Who is it for", t["turns"][1]["text"])               # it does not wait: the action is the request
                self.assertNotIn("followups", t["turns"][1]["text"])
                seed = self.con.execute("SELECT seed FROM chat_threads WHERE id=?", (out["thread"],)).fetchone()[0]
                self.assertIn("Ask Finley to confirm the scope and the POC price", seed)
                self.assertIn("Finley Kirby", seed)
                rec = na.latest(slug)
                self.assertEqual(rec["thread"], out["thread"])
                self.assertTrue(rec["taken_at"])
                self.assertEqual(rec["history"][-1]["outcome"], "taken")
        finally:
            claude_open.WORKSPACE = saved
            ws.cleanup()


def load_tests(loader, tests, pattern):
    """Only this module's own tests: the fixture's class runs its tests in its own module."""
    return unittest.TestSuite(NextAction(n) for n in sorted(vars(NextAction)) if n.startswith("test_"))
