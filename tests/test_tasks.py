"""Tasks (assist/tasks.py): initiative → task → sub-task → action. Sub-tasks go one level deep, the list holds only what Sam
accepted, a step's close carries to its open item and back, the register's new items become suggestions that expire after
30 days, the start-clean cutover archives what was open, and the Next view ranks by the scoring frame.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from assist import db, loops, tasks


def ago(days):
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.con = db.connect(Path(self.tmp.name) / "t.db")
        db.migrate(self.con)
        tasks.ensure_schema(self.con)
        c = self.con
        c.executemany("INSERT INTO people(id, name, title) VALUES (?, ?, ?)",
                      [(1, "Rowan Lowell", "Director of Product Management"), (2, "Milo Marsh", "CEO"), (3, "Quinn Irving", "Finance Director")])
        c.executemany("INSERT INTO people_aliases VALUES (?, ?)", [("rowan", 1), ("rowan lowell", 1), ("quinn", 3), ("quinn irving", 3)])
        c.executemany("INSERT INTO initiatives(id, slug, name, weight, active) VALUES (?,?,?,?,1)",
                      [(1, "plt", "PLT / NOVA", 5), (2, "roadmap", "Roadmap & Q4 delivery", 3)])
        c.execute("INSERT INTO initiatives(id, slug, name, weight, active, merged_into) VALUES (3, 'old', 'Budget & finance', 4, 0, 1)")
        c.commit()
        self.n = 0

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def loop(self, kind, title, days=1, person=None, status="open"):
        self.n += 1
        cur = self.con.execute("INSERT INTO loops (kind, title, person_id, origin_at, status, fact_type, fact_id, created_at) VALUES (?,?,?,?,?,?,?,?)",
                               (kind, title, person, ago(days), status, "decision" if kind == "decision" else "commitment", 1000 + self.n, ago(days)))
        self.con.commit()
        return cur.lastrowid

    def get(self, tid):
        return self.con.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()


class RegisterWords(Base):
    """A promise is suggested with what was said and where, not "You said you would (source)" (24 Dec 2026)."""
    def register(self, **kw):
        self.con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('tasks_cutover_at', '2020-01-01T00:00:00Z')")
        lid = self.loop("promise", "Decide where to cut the 2027 budget", person=1)
        if "said_json" not in {r["name"] for r in self.con.execute("PRAGMA table_info(loops)")}:
            self.con.execute("ALTER TABLE loops ADD COLUMN said_json TEXT")
        for k, v in kw.items():
            self.con.execute(f"UPDATE loops SET {k}=? WHERE id=?", (v, lid))
        tasks._from_register(self.con, lambda *_: None)
        return lid, self.con.execute("SELECT * FROM tasks WHERE loop_id=?", (lid,)).fetchone()

    def test_it_says_what_was_said_and_where(self):
        links = json.dumps([{"label": "Budget review with Rowan", "url": "#/meetings/m-7", "item_id": 71}])
        lid, t = self.register(detail="Raised on 23 Dec: a cut of about 400K is likely.", links_json=links)
        self.assertEqual(t["why"], "Raised on 23 Dec: a cut of about 400K is likely.")
        src = json.loads(t["sources_json"])
        self.assertEqual([(s["ref"], s["label"], s["url"], s["closes"]) for s in src],
                         [("E71", "Budget review with Rowan", "#/meetings/m-7", False), (f"L{lid}", "Open item: Decide where to cut the 2027 budget", f"#/loops?open={lid}", True)])
        # the moment is found later: the source then opens there, and a pass with nothing new writes nothing
        self.con.execute("UPDATE loops SET said_json=? WHERE id=?", (json.dumps({"meeting_id": 7, "t": 409, "clock": "15:07", "quote": "we need to cut"}), lid))
        tasks._from_register(self.con, lambda *_: None)
        src = json.loads(self.get(t["id"])["sources_json"])
        self.assertEqual((src[0]["ref"], src[0]["label"], src[0]["url"]), ("G7", "Budget review with Rowan · at 15:07", "#/meetings/m-7?t=409"))
        n = self.con.total_changes
        tasks._from_register(self.con, lambda *_: None)
        self.assertEqual(self.con.total_changes, n)

    def test_without_a_detail_it_says_who_and_where(self):
        _, t = self.register(detail=None, links_json=json.dumps([{"label": "Mail: 2027 budget", "url": "#/mail?open=5", "item_id": 5}]))
        self.assertEqual(t["why"], "You said you would: Mail: 2027 budget.")

    def test_an_older_suggestion_gets_the_words(self):
        lid, t = self.register(detail="Agreed with Rowan on 3 Dec.", links_json="[]")
        self.con.execute("UPDATE tasks SET why='You said you would (source).' WHERE id=?", (t["id"],))
        tasks._from_register(self.con, lambda *_: None)
        self.assertEqual(self.get(t["id"])["why"], "Agreed with Rowan on 3 Dec.")


class RegisterDecisions(Base):
    """"Decide on X" from a meeting is the decision of the task about X, when it has one open (24 Dec 2026)."""
    def go(self, *steps, title="Decide on Flowpilot launch"):
        self.con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('tasks_cutover_at', '2020-01-01T00:00:00Z')")
        t = tasks.create(self.con, {"title": "Decide what ships in Flowpilot launch", "subtasks": list(steps)})
        lid = self.loop("promise", title)
        tasks._from_register(self.con, lambda *_: None)
        return t, lid, [(r["title"], r["status"], r["loop_id"]) for r in self.con.execute("SELECT * FROM tasks WHERE parent_id=? ORDER BY id", (t,))]

    def test_it_joins_the_open_decision(self):
        _, lid, steps = self.go({"title": "Ask Rafael for the cost", "kind": "chase", "owner": "Rafael"}, {"title": "Everyone, or partners first", "kind": "decide"})
        self.assertEqual(steps, [("Ask Rafael for the cost", "open", None), ("Everyone, or partners first", "open", lid)])

    def test_with_no_decision_or_two_it_is_suggested(self):
        _, lid, steps = self.go({"title": "Read the notes"})
        self.assertEqual(steps[-1], ("Decide on Flowpilot launch", "suggested", lid))

    def test_two_decisions(self):
        _, lid, steps = self.go({"title": "Everyone, or partners first", "kind": "decide"}, {"title": "Price or bundle", "kind": "decide"})
        self.assertEqual(steps[-1], ("Decide on Flowpilot launch", "suggested", lid))

    def test_other_work_on_the_subject_is_still_suggested(self):
        _, lid, steps = self.go({"title": "Everyone, or partners first", "kind": "decide"}, title="Send what ships in Flowpilot launch")
        self.assertEqual(steps[-1], ("Send what ships in Flowpilot launch", "suggested", lid))


class UndoDismissal(Base):
    """Every removal can be taken back (24 Dec 2026): a dismissed suggestion too, with its steps, its holder and its open item."""
    def test_a_task_comes_back_with_the_steps_that_went_with_it(self):
        t = tasks.create(self.con, {"title": "Plan the offsite", "subtasks": [{"title": "Pick the dates"}, {"title": "Book the room"}]}, status="suggested")
        a, b = [r["id"] for r in self.con.execute("SELECT id FROM tasks WHERE parent_id=? ORDER BY position", (t,))]
        self.con.execute("UPDATE tasks SET status='dismissed', closed_at='2026-10-01T09:00:00Z', closed_by='sam' WHERE id=?", (a,))   # left out earlier
        tasks.set_status(self.con, t, "dismissed")
        tasks.set_status(self.con, t, "suggested")
        self.assertEqual([self.get(x)["status"] for x in (t, a, b)], ["suggested", "dismissed", "suggested"])
        self.assertIsNone(self.get(t)["closed_at"])

    def test_a_step_brings_back_the_task_that_only_held_it_and_its_open_item(self):
        lid = self.loop("promise", "Send Rowan the scope note", person=1)
        t = tasks.create(self.con, {"title": "Follow up: roadmap review", "subtasks": [{"title": "Send Rowan the scope note"}]}, status="suggested", origin="meeting")
        s = self.con.execute("SELECT id FROM tasks WHERE parent_id=?", (t,)).fetchone()["id"]
        self.con.execute("UPDATE tasks SET loop_id=? WHERE id=?", (lid, s))
        tasks.set_status(self.con, s, "dismissed")
        self.assertEqual((self.get(t)["status"], self.con.execute("SELECT status FROM loops WHERE id=?", (lid,)).fetchone()[0]), ("expired", "dropped"))
        tasks.set_status(self.con, s, "suggested")
        self.assertEqual((self.get(s)["status"], self.get(t)["status"]), ("suggested", "suggested"))
        self.assertEqual(self.con.execute("SELECT status FROM loops WHERE id=?", (lid,)).fetchone()[0], "open")

    def test_only_a_dismissal_goes_back(self):
        t = tasks.create(self.con, {"title": "Ship the release notes"})
        with self.assertRaises(ValueError):
            tasks.set_status(self.con, t, "suggested")
        self.assertEqual(self.get(t)["status"], "open")


class Hierarchy(Base):
    def test_a_task_with_steps_and_one_level_only(self):
        t = tasks.create(self.con, {"title": "2027 budget approved", "done_when": "Milo signs it off", "initiative": "plt / nova",
                                    "subtasks": [{"title": "Fill Quinn's template"}, {"title": "Send the numbers", "owner": "Quinn Irving"}]})
        steps = self.con.execute("SELECT * FROM tasks WHERE parent_id=? ORDER BY position", (t,)).fetchall()
        self.assertEqual([s["title"] for s in steps], ["Fill Quinn's template", "Send the numbers"])
        self.assertIsNone(steps[0]["owner"])
        self.assertEqual((steps[1]["owner"], steps[1]["owner_person_id"], steps[1]["kind"]), ("Quinn Irving", 3, "chase"))
        self.assertEqual(self.get(t)["initiative_id"], 1)
        with self.assertRaises(ValueError):
            tasks.create(self.con, {"title": "deeper"}, parent_id=steps[0]["id"])

    def test_a_merged_initiative_resolves_to_where_it_went(self):
        t = tasks.create(self.con, {"title": "x", "initiative": "Budget & finance"})
        self.assertEqual(self.get(t)["initiative_id"], 1)

    def test_moving_a_step_and_promoting_it(self):
        a = tasks.create(self.con, {"title": "Task A", "initiative": 2, "subtasks": [{"title": "Step"}]})
        b = tasks.create(self.con, {"title": "Task B"})
        step = self.con.execute("SELECT id FROM tasks WHERE parent_id=?", (a,)).fetchone()["id"]
        with self.assertRaises(ValueError):   # a task with steps cannot become a step
            tasks.update(self.con, a, {"parent_id": b})
        tasks.update(self.con, b, {"parent_id": a})
        self.assertEqual(self.get(b)["parent_id"], a)
        tasks.update(self.con, step, {"parent_id": None})
        self.assertIsNone(self.get(step)["parent_id"])
        self.assertEqual(self.get(step)["initiative_id"], 2)


class Areas(Base):
    def test_day_to_day_work_goes_under_an_area_never_both(self):
        t = tasks.create(self.con, {"title": "Check PHP exposure", "area": "Admin & operations"})
        r = self.get(t)
        self.assertEqual((r["area"], r["initiative_id"]), ("admin", None))
        u = tasks.create(self.con, {"title": "PLT scope", "initiative": "PLT / NOVA", "area": "admin"})
        self.assertEqual((self.get(u)["area"], self.get(u)["initiative_id"]), (None, 1))   # an initiative wins
        tasks.update(self.con, u, {"area": "team"})
        self.assertEqual((self.get(u)["area"], self.get(u)["initiative_id"]), ("team", None))
        tasks.update(self.con, u, {"initiative_id": 2})
        self.assertEqual((self.get(u)["area"], self.get(u)["initiative_id"]), (None, 2))

    def test_an_area_named_as_the_initiative_is_read_as_meant(self):
        t = tasks.create(self.con, {"title": "Spend review", "initiative": "Admin & operations"})
        self.assertEqual(self.get(t)["area"], "admin")
        p = tasks.clean_proposal(self.con, {"title": "x", "initiative": None, "area": "team & people"}, {}, [])
        self.assertEqual((p["area"], p["initiative_id"]), ("team", None))

    def test_bets_rank_above_day_to_day_work_and_a_step_keeps_its_area(self):
        admin = tasks.create(self.con, {"title": "Spend review", "area": "admin", "subtasks": [{"title": "Pull the numbers"}]})
        bet = tasks.create(self.con, {"title": "Roadmap intake", "initiative": 2})
        data = tasks.listing(self.con)
        by = {t["id"]: t for t in data["tasks"]}
        self.assertGreater(by[bet]["score"], by[admin]["score"])
        self.assertEqual(by[admin]["area_name"], "Admin & operations")
        self.assertEqual([a["key"] for a in data["areas"]][:2], ["admin", "team"])
        step = self.con.execute("SELECT id FROM tasks WHERE parent_id=?", (admin,)).fetchone()["id"]
        tasks.update(self.con, step, {"parent_id": None})
        self.assertEqual(self.get(step)["area"], "admin")


class DeleteAndDocuments(Base):
    def test_delete_hides_a_step_drops_its_item_and_undo_brings_both_back(self):
        lid = self.loop("promise", "Send the deck")
        t = tasks.create(self.con, {"title": "T", "subtasks": [{"title": "Send the deck", "loop_id": lid}, {"title": "Keep"}]})
        s = self.con.execute("SELECT id FROM tasks WHERE parent_id=? AND title='Send the deck'", (t,)).fetchone()["id"]
        tasks.set_status(self.con, s, "deleted")
        x = next(x for x in tasks.listing(self.con)["tasks"] if x["id"] == t)
        self.assertEqual([y["title"] for y in x["subtasks"]], ["Keep"])
        self.assertEqual(self.con.execute("SELECT status FROM loops WHERE id=?", (lid,)).fetchone()["status"], "dropped")
        tasks.set_status(self.con, s, "open")
        self.assertEqual(self.con.execute("SELECT status FROM loops WHERE id=?", (lid,)).fetchone()["status"], "open")
        tasks.set_status(self.con, t, "deleted")
        self.assertEqual(tasks.listing(self.con)["tasks"], [])
        tasks.set_status(self.con, t, "open")
        x = next(x for x in tasks.listing(self.con)["tasks"] if x["id"] == t)
        self.assertEqual(len(x["subtasks"]), 2)

    def test_versions_of_one_file_are_one_family(self):
        f = tasks.family
        self.assertEqual(f("Team_Plan_2027_v14_MB_review_3.pptx"), f("Team_Plan_2027_v12.pptx"))
        self.assertEqual(f("Support 2027 Plan - Sam Doe v2.xlsx"), f("Support 2027 Plan - Sam Doe v3.xlsx"))
        self.assertNotEqual(f("Support 2027 Rota.pptx"), f("Support 2027 Plan.xlsx"))

    def test_pin_and_hide_documents(self):
        t = tasks.create(self.con, {"title": "Budget", "subtasks": [{"title": "Fill it"}]})
        s = self.con.execute("SELECT id FROM tasks WHERE parent_id=?", (t,)).fetchone()["id"]
        tasks.set_document(self.con, s, "lf-12", "pin")   # a step's call lands on its task
        tasks.set_document(self.con, t, "sp-3", "hide")
        meta = json.loads(self.get(t)["docs_json"])
        self.assertEqual((meta["pinned"], meta["hidden"]), (["lf-12"], ["sp-3"]))
        tasks.set_document(self.con, t, "lf-12", "hide")
        meta = json.loads(self.get(t)["docs_json"])
        self.assertEqual((meta["pinned"], meta["hidden"]), ([], ["lf-12", "sp-3"]))
        row = tasks.task_row(self.con, s)
        self.assertEqual(row["pinned_docs"], [])
        with self.assertRaises(ValueError):
            tasks.set_document(self.con, t, "../etc", "pin")

    def test_a_step_holds_more_than_three_actions(self):
        t = tasks.create(self.con, {"title": "T", "actions": [{"type": "email", "label": f"Email {i}", "to": [], "body": "x"} for i in range(5)]})
        self.assertEqual(len(json.loads(self.get(t)["actions_json"])), 5)


class Preplan(Base):
    def test_a_proposal_is_stored_shown_and_used_once_saved(self):
        from unittest import mock
        p = {"title": "Answer Rowan on the intake form", "done_when": "Rowan has the form", "initiative": "Roadmap & Q4 delivery", "needs_task": False,
             "note": "A short reply does it.", "subtasks": [{"title": "Reply to Rowan", "actions": [{"type": "email", "label": "Reply to Rowan", "body": "x"}]}]}
        src = [{"ref": "E77", "item_id": 77, "label": "Email", "url": "#/inbox?open=77", "closes": True}]
        with mock.patch.object(tasks, "propose_prompt", lambda con, mail=None, meeting=None, ask="", auto=False: ("prompt", {}, src)):
            self.assertTrue(tasks.preplan_one(self.con, 77, run_model=lambda t: json.dumps(p)))
        with mock.patch("assist.replies.inbox", lambda con, **k: []):
            g = tasks.proposal_get(self.con, 77)
        self.assertEqual((g["status"], g["needs_task"], g["note"]), ("ok", False, "A short reply does it."))
        self.assertEqual(g["proposal"]["initiative_id"], 2)
        tid = tasks.save_proposal(self.con, {**g["proposal"], "initiative_id": 2}, "mail")
        with mock.patch("assist.replies.inbox", lambda con, **k: []):
            g = tasks.proposal_get(self.con, 77)
        self.assertEqual((g["status"], g["task_id"], g["task_title"]), ("used", tid, "Answer Rowan on the intake form"))
        tasks.set_status(self.con, tid, "deleted")   # the task is gone: the proposal is offered again
        with mock.patch("assist.replies.inbox", lambda con, **k: []):
            self.assertEqual(tasks.proposal_get(self.con, 77)["status"], "ok")

    def test_mail_a_task_was_made_from_is_not_proposed_again(self):
        from unittest import mock
        tasks.create(self.con, {"title": "From the email", "sources": [{"ref": "E5", "item_id": 5}]})
        inbox = [{"id": 5, "needs_reply": True, "subject": "a"}, {"id": 6, "needs_reply": True, "subject": "b"}, {"id": 7, "needs_reply": False, "subject": "c"}]
        with mock.patch("assist.replies.inbox", lambda con, **k: inbox):
            self.assertEqual([m["id"] for m in tasks.preplan_candidates(self.con)], [6])


class FromMeetings(Base):
    def test_follow_up_actions_become_proposed_steps_once_with_provenance(self):
        from unittest import mock
        lid = self.loop("promise", "Send Oakley the pricing rules")
        md = "# Follow-up · Pricing\n\n**Outcome:** agreed the rules [05:00](#/meetings/m-7?t=300).\n\n```actions\n" + json.dumps([
            {"type": "email", "label": "Send Oakley the pricing rules", "why": "promised", "to": ["k@acme.example"], "body": "x", "meeting": "m-7",
             "said": {"t": 300, "at": "05:00", "me": True, "quote": "I'll send them today"}, "loop": lid},
            {"type": "create", "label": "Draft the MCP credit options", "why": "asked", "format": "docx", "prompt": "x", "meeting": "m-7"}]) + "\n```"
        self.con.execute("INSERT OR IGNORE INTO sources(id, system, name) VALUES ('granola', 'granola', 'g')")
        self.con.execute("INSERT INTO items(id, source_id, external_id, kind, ts, pulled_at) VALUES (900, 'granola', 'n', 'note', '2026-10-22', '2026-10-22')")
        self.con.execute("INSERT INTO meetings(id, title, note_item_id) VALUES (7, 'Pricing review', 900)")
        self.con.commit()
        with mock.patch("assist.followup.latest", lambda con, mid: {"md": md}):
            self.assertEqual(tasks.propose_from_meeting(self.con, 7), 2)
            self.assertEqual(tasks.propose_from_meeting(self.con, 7), 0)   # once
        steps = tasks.steps_from(self.con, "G7")
        self.assertEqual([s["title"] for s in steps], ["Send Oakley the pricing rules", "Draft the MCP credit options"])
        a = steps[0]
        self.assertEqual((a["status"], a["loop_id"], a["parent_title"], a["parent_status"]), ("suggested", lid, "Follow up: Pricing review", "suggested"))
        self.assertEqual(a["sources"][0]["url"], "#/meetings/m-7?t=300")
        self.assertNotIn("said", a["actions"][0])
        self.assertEqual(steps[1]["kind"], "create")
        tasks.set_status(self.con, a["id"], "open")   # accepting a step accepts its new task
        self.assertEqual(self.get(a["parent_id"])["status"], "open")
        md2 = md.replace("Draft the MCP credit options", "Draft the MCP credit tiers")   # a rewritten follow-up
        with mock.patch("assist.followup.latest", lambda con, mid: {"md": md2}):
            tasks.propose_from_meeting(self.con, 7)
        st = {s["title"]: s["status"] for s in tasks.steps_from(self.con, "G7")}
        self.assertEqual(st, {"Send Oakley the pricing rules": "open", "Draft the MCP credit tiers": "suggested"})

    def test_a_meeting_joins_the_task_it_is_about_and_earlier_steps_move(self):
        from unittest import mock
        t = tasks.create(self.con, {"title": "contoso: next steps on PLT for Japan", "initiative": 2, "owner": "Rowan Lowell"}, "suggested", "assistant")
        self.con.execute("INSERT OR IGNORE INTO sources(id, system, name) VALUES ('granola', 'granola', 'g')")
        self.con.execute("INSERT INTO items(id, source_id, external_id, kind, ts, pulled_at) VALUES (901, 'granola', 'n2', 'note', '2026-10-22', '2026-10-22')")
        self.con.execute("INSERT INTO mentions(ref_type, ref_id, entity_type, entity_id, confidence) VALUES ('item', 901, 'person', 1, 1.0), ('item', 901, 'initiative', 2, 0.5)")
        self.con.execute("INSERT INTO meetings(id, title, note_item_id) VALUES (9, 'Contoso partnership and PLT messaging', 901)")
        self.con.commit()
        md = "```actions\n" + json.dumps([{"type": "email", "label": "Draft answers to Indigo", "body": "x"}]) + "\n```"
        own = tasks.create(self.con, {"title": "Follow up: Contoso partnership and PLT messaging", "sources": [{"ref": "G9"}]}, "suggested", "meeting")
        old = tasks.create(self.con, {"title": "Draft answers to Indigo", "sources": [{"ref": "G9"}]}, "suggested", "meeting", parent_id=own)
        with mock.patch("assist.followup.latest", lambda con, mid: {"md": md}):
            tasks.propose_from_meeting(self.con, 9)
        self.assertEqual(self.get(old)["parent_id"], t)              # moved to the task the meeting is about
        self.assertEqual(self.get(own)["status"], "expired")         # its own task, now empty, went
        self.assertIsNone(tasks._meeting_target(self.con, 901, "Quarterly marketing review", "x"))   # no shared words: no target

    def test_a_step_he_already_has_is_not_proposed_again_once_the_notes_are_linked(self):
        """24 Dec 2026: with a meeting's notes linked to a task, opening the meeting again proposed the steps the task had."""
        from unittest import mock
        lid = self.loop("promise", "Name the product to stop")
        t = tasks.create(self.con, {"title": "Board pre-read: the product section", "subtasks": [{"title": "Name what product stops in 2027"}]})
        step = self.con.execute("SELECT id FROM tasks WHERE parent_id=?", (t,)).fetchone()[0]
        self.con.execute("INSERT OR IGNORE INTO sources(id, system, name) VALUES ('granola', 'granola', 'g')")
        self.con.execute("INSERT INTO items(id, source_id, external_id, kind, ts, pulled_at) VALUES (903, 'granola', 'n3', 'note', '2026-10-22', '2026-10-22')")
        self.con.execute("INSERT INTO meetings(id, title, note_item_id) VALUES (11, 'Leadership forum', 903)")
        self.con.commit()
        md = "```actions\n" + json.dumps([{"type": "draft", "label": "Name what product stops", "why": "for the board pre-read", "prompt": "x", "loop": lid}]) + "\n```"
        with mock.patch("assist.followup.latest", lambda con, mid: {"md": md}):
            for linked in ([], [{"task_id": t, "suggested": False}]):
                with mock.patch("assist.task_links.for_item", lambda con, i, linked=linked: linked):
                    self.assertEqual(tasks.propose_from_meeting(self.con, 11), 0)
        self.assertEqual(self.get(step)["loop_id"], lid)   # the promise it finishes is tied to the step he has
        self.assertEqual(tasks._similar_open(self.con, "Name what product stops in 2027"), (t, step))

    def test_a_task_and_its_step_that_read_alike_give_the_step(self):
        t = tasks.create(self.con, {"title": "Draft the board pre-read section", "subtasks": [{"title": "Draft the board pre-read section"}]})
        self.assertEqual(tasks._similar_open(self.con, "Draft the board pre-read section"),
                         (t, self.con.execute("SELECT id FROM tasks WHERE parent_id=?", (t,)).fetchone()[0]))

    def test_a_meeting_on_several_subjects_files_each_step_by_its_own(self):
        """23 Dec 2026: a 1:1 with Gray (Q4, budget, SKUs) had all its follow-ups filed under "Talk to Gray about ... budget"."""
        from unittest import mock
        self.con.execute("UPDATE people SET name='Gray Selby' WHERE id=1")
        room = tasks.create(self.con, {"title": "Talk to Gray about the 2027 budget before it goes further", "initiative": 2}, "suggested", "room")
        cuts = tasks.create(self.con, {"title": "Settle the budget with Gray", "initiative": 2})
        self.con.execute("INSERT OR IGNORE INTO sources(id, system, name) VALUES ('granola', 'granola', 'g')")
        self.con.execute("INSERT INTO items(id, source_id, external_id, kind, ts, pulled_at) VALUES (903, 'granola', 'n3', 'note', '2026-12-23', '2026-12-23')")
        self.con.execute("INSERT OR IGNORE INTO mentions(ref_type, ref_id, entity_type, entity_id, confidence) VALUES ('item', 903, 'person', 1, 1.0), "
                         "('item', 903, 'initiative', 2, 0.9), ('task', ?, 'person', 1, 1.0)", (cuts,))
        self.con.execute("INSERT INTO meetings(id, title, note_item_id) VALUES (12, 'Q4 close, budget cuts and priorities with Gray', 903)")
        self.con.commit()
        md = "```actions\n" + json.dumps([{"type": "create", "label": "Build the budget cut scenarios", "prompt": "x"},
                                          {"type": "draft", "label": "Draft the SKU wording", "why": "Gray wants orders in Salesforce", "prompt": "x"}]) + "\n```"
        with mock.patch("assist.followup.latest", lambda con, mid: {"md": md}):
            tasks.propose_from_meeting(self.con, 12)
        where = {s["title"]: s["parent_title"] for s in tasks.steps_from(self.con, "G12")}
        self.assertEqual(where, {"Build the budget cut scenarios": "Settle the budget with Gray",
                                 "Draft the SKU wording": "Follow up: Q4 close, budget cuts and priorities with Gray"})
        self.assertFalse(self.con.execute("SELECT 1 FROM tasks WHERE parent_id=?", (room,)).fetchone())   # a nudge holds nothing
        sku = next(s["id"] for s in tasks.steps_from(self.con, "G12") if s["title"].startswith("Draft"))
        tasks.update(self.con, sku, {"parent_id": room})   # as filed before that day: it comes back, once
        before = self.con.total_changes
        with mock.patch("assist.followup.latest", lambda con, mid: {"md": md}):
            self.assertEqual(tasks.propose_from_meeting(self.con, 12), 0)
            self.assertEqual({s["title"]: s["parent_title"] for s in tasks.steps_from(self.con, "G12")}, where)
            self.assertGreater(self.con.total_changes, before)
            before = self.con.total_changes
            tasks.propose_from_meeting(self.con, 12)
            self.assertEqual(self.con.total_changes, before)   # nothing changed, nothing written

    def test_a_suggested_email_is_signed_as_he_signs(self):
        from assist import todo
        mail = lambda end: [{"type": "email", "label": "Write to Gray", "to": ["gray.selby@acme.example"], "body": f"Hi Gray,\n\nCan you send it?\n\nThanks,\n{end}"}]
        body = lambda tid: json.loads(self.con.execute("SELECT actions_json FROM tasks WHERE id=?", (tid,)).fetchone()[0])[0]["body"]
        a = tasks.create(self.con, {"title": "Ask Gray for the plan", "actions": mail("Sam")}, "suggested", "assistant")
        self.assertTrue(body(a).endswith("Thanks,\n-Sam"))
        b = tasks.create(self.con, {"title": "Ask Gray for the budget", "actions": mail("Sam")}, "open", "sam")
        self.assertTrue(body(b).endswith("Thanks,\nSam"))            # his own words stay as he wrote them
        self.assertEqual(todo.signed("Sam"), "Sam")
        self.assertEqual(todo.signed("Ask Sam\nabout Sam's plan"), "Ask Sam\nabout Sam's plan")

    def test_a_lapsed_follow_up_stays_in_the_meeting_and_off_the_list(self):
        """24 Dec 2026: opening an old meeting's panel put its expired follow-ups back under Suggested and on Actions."""
        from unittest import mock
        self.con.execute("INSERT INTO meetings(id, title, note_item_id) VALUES (13, 'Data residency for Example Bank', NULL)")
        md = "```actions\n" + json.dumps([{"type": "draft", "label": "Draft the residency answer", "prompt": "x"},
                                          {"type": "draft", "label": "Ask legal about the addendum", "prompt": "x"}]) + "\n```"
        with mock.patch("assist.followup.latest", lambda con, mid: {"md": md}):
            tasks.propose_from_meeting(self.con, 13)
            a, b = [s["id"] for s in tasks.steps_from(self.con, "G13")]
            tasks.set_status(self.con, a, "expired", by="archive:expired")
            tasks.set_status(self.con, b, "expired", by="auto:sent")      # his mail did it
            before = self.con.total_changes
            self.assertEqual(tasks.propose_from_meeting(self.con, 13), 0)
            self.assertEqual(self.con.total_changes, before)
        self.assertEqual([(s["id"], s["status"]) for s in tasks.steps_from(self.con, "G13")], [(a, "expired")])
        self.assertFalse([t for t in tasks.listing(self.con)["suggestions"] if t["title"] == "Draft the residency answer"])
        tasks.set_status(self.con, a, "open")                             # taken up from the meeting after all
        s = tasks.steps_from(self.con, "G13")[0]
        self.assertEqual((s["status"], s["parent_status"]), ("open", "open"))

    def test_a_meeting_task_with_no_steps_left_goes(self):
        p = tasks.create(self.con, {"title": "Follow up: X"}, "suggested", "meeting")
        a = tasks.create(self.con, {"title": "a"}, "suggested", "meeting", parent_id=p)
        b = tasks.create(self.con, {"title": "b"}, "suggested", "meeting", parent_id=p)
        tasks.set_status(self.con, a, "dismissed")
        self.assertEqual(self.get(p)["status"], "suggested")
        tasks.update(self.con, b, {"parent_id": None})   # Own task
        self.assertEqual(self.get(p)["status"], "expired")

    def test_steps_go_to_a_task_with_the_same_words(self):
        from unittest import mock
        t = tasks.create(self.con, {"title": "Finalise the MCP pricing model"})
        md = "```actions\n" + json.dumps([{"type": "draft", "label": "Finalise MCP pricing model credits", "prompt": "x"}]) + "\n```"
        self.con.execute("INSERT INTO meetings(id, title, note_item_id) VALUES (8, 'M', NULL)")
        with mock.patch("assist.followup.latest", lambda con, mid: {"md": md}):
            tasks.propose_from_meeting(self.con, 8)
        self.assertEqual(tasks.steps_from(self.con, "G8")[0]["parent_id"], t)


class Closing(Base):
    def test_a_step_done_closes_its_open_item_and_reopening_undoes_it(self):
        lid = self.loop("promise", "Send Rowan the PLT scope")
        t = tasks.create(self.con, {"title": "PLT scope agreed", "subtasks": [{"title": "Send Rowan the PLT scope", "loop_id": lid}]})
        s = self.con.execute("SELECT id FROM tasks WHERE parent_id=?", (t,)).fetchone()["id"]
        tasks.set_status(self.con, s, "done")
        l = self.con.execute("SELECT status, closed_by, close_ref FROM loops WHERE id=?", (lid,)).fetchone()
        self.assertEqual((l["status"], l["closed_by"]), ("done", "sam"))
        self.assertIn(f"#/tasks?open={s}", l["close_ref"])
        tasks.set_status(self.con, s, "open")
        self.assertEqual(self.con.execute("SELECT status FROM loops WHERE id=?", (lid,)).fetchone()["status"], "open")

    def test_closing_a_task_closes_its_open_steps_and_reopening_brings_them_back(self):
        t = tasks.create(self.con, {"title": "T", "subtasks": [{"title": "a"}, {"title": "b"}]})
        a, b = [r["id"] for r in self.con.execute("SELECT id FROM tasks WHERE parent_id=? ORDER BY position", (t,))]
        tasks.set_status(self.con, a, "done")
        tasks.set_status(self.con, t, "done")
        self.assertEqual((self.get(b)["status"], self.get(b)["closed_by"]), ("done", "task"))
        tasks.set_status(self.con, t, "open")
        self.assertEqual(self.get(b)["status"], "open")
        self.assertEqual(self.get(a)["status"], "done")   # Sam's own tick stays

    def test_reopening_a_task_gives_back_each_step_as_it_was(self):
        """24 Dec 2026: the suggestions under a task closed by mistake came back as the user's own steps."""
        for how in ("done", "dropped", "deleted"):
            t = tasks.create(self.con, {"title": f"Close the renewal ({how})", "subtasks": [{"title": "Agree the ceiling"}, {"title": "Write the terms"}]})
            mine, later = [r[0] for r in self.con.execute("SELECT id FROM tasks WHERE parent_id=? ORDER BY position", (t,))]
            idea = tasks.create(self.con, {"title": "Ask finance for the margin floor"}, status="suggested", origin="assistant", parent_id=t)
            tasks.set_status(self.con, later, "snoozed", "2999-01-01T08:00:00Z")
            was = lambda: {r[0]: (r[1], r[2]) for r in self.con.execute("SELECT id, status, snooze_until FROM tasks WHERE parent_id=?", (t,))}   # noqa: E731
            before = was()
            self.assertEqual({k: v[0] for k, v in before.items()}, {mine: "open", later: "snoozed", idea: "suggested"})
            tasks.set_status(self.con, t, how)
            self.assertFalse({"open", "snoozed", "suggested"} & {v[0] for v in was().values()})
            tasks.set_status(self.con, t, "open")
            self.assertEqual(was(), before)

    def test_evidence_in_the_register_closes_the_step(self):
        lid = self.loop("waiting", "Quinn sends the budget template", person=3)
        t = tasks.create(self.con, {"title": "Budget", "subtasks": [{"title": "Get the template", "owner": "Quinn", "loop_id": lid}]})
        loops._close(self.con, lid, "done", "auto:review", "Quinn sent it.", {"label": "Mail", "url": "#/inbox?open=9"})
        self.con.commit()
        tasks.sync(self.con, log=lambda *a: None)
        s = self.con.execute("SELECT * FROM tasks WHERE parent_id=?", (t,)).fetchone()
        self.assertEqual((s["status"], s["closed_by"]), ("done", "auto:review"))
        self.assertEqual(self.get(t)["status"], "open")   # the task waits for Sam's call

    def test_an_email_step_closes_when_sams_reply_is_in_the_thread(self):
        c = self.con
        c.execute("INSERT OR IGNORE INTO sources(id, system, name) VALUES ('outlook.inbox','outlook','i'), ('outlook.sent','outlook','s')")
        for i, folder, frm, at in ((501, "inbox", "rowan.lowell@acme.example", ago(2)), (502, "sentitems", "sam.doe@acme.example", ago(0))):
            c.execute("INSERT INTO items(id, source_id, external_id, kind, ts, pulled_at) VALUES (?,?,?,?,?,?)",
                      (i, "outlook.sent" if folder == "sentitems" else "outlook.inbox", f"x{i}", "mail", at, at))
            c.execute("INSERT INTO mail_messages(item_id, graph_id, folder, conversation_id, from_name, from_address, to_json, cc_json, subject, "
                      "received_at, sent_at, body_text, synced_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (i, f"G{i}", folder, "conv-1", frm, frm, json.dumps([{"address": "rowan.lowell@acme.example"}]), "[]", "Roadmap intake", at, at, "b", at))
        t = tasks.create(c, {"title": "Answer Rowan on intake", "actions": [{"type": "email", "label": "Reply to Rowan", "reply_to": "G501", "body": "x"}]})
        c.execute("UPDATE tasks SET created_at=? WHERE id=?", (ago(1), t))
        c.commit()
        tasks.sync(c, log=lambda *a: None)
        r = self.get(t)
        self.assertEqual((r["status"], r["closed_by"]), ("done", "auto:sent"))
        self.assertIn("502", r["close_ref"])


class Suggestions(Base):
    def test_cutover_archives_open_items_once_and_keeps_replies(self):
        p = self.loop("promise", "Old promise")
        w = self.loop("waiting", "Old wait")
        r = self.con.execute("INSERT INTO loops (kind, title, status, fact_type, fact_id, created_at) VALUES ('reply','Reply to Rowan','open','mail',77,?)", (ago(1),)).lastrowid
        res = tasks.cutover(self.con, log=lambda *a: None)
        self.assertEqual(res["archived"], 2)
        st = {x["id"]: (x["status"], x["closed_by"]) for x in self.con.execute("SELECT id, status, closed_by FROM loops")}
        self.assertEqual(st[p], ("dropped", "archive"))
        self.assertEqual(st[w], ("dropped", "archive"))
        self.assertEqual(st[r][0], "open")
        self.assertEqual(tasks.cutover(self.con, log=lambda *a: None)["archived"], 0)

    def test_new_register_items_become_suggestions_under_a_matching_task(self):
        tasks.cutover(self.con, log=lambda *a: None)
        t = tasks.create(self.con, {"title": "Finalise the MCP pricing model"})
        new = self.loop("decision", "Finalise MCP pricing model credits", days=0)
        other = self.loop("waiting", "Rowan sends the roadmap intake form", days=0, person=1)
        tasks.sync(self.con, log=lambda *a: None)
        a = self.con.execute("SELECT * FROM tasks WHERE loop_id=?", (new,)).fetchone()
        b = self.con.execute("SELECT * FROM tasks WHERE loop_id=?", (other,)).fetchone()
        self.assertEqual((a["status"], a["parent_id"], a["kind"]), ("suggested", t, "decide"))
        self.assertEqual((b["status"], b["parent_id"], b["owner"]), ("suggested", None, "Rowan Lowell"))
        tasks.sync(self.con, log=lambda *a: None)   # once each
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM tasks WHERE loop_id IN (?,?)", (new, other)).fetchone()[0], 2)
        data = tasks.listing(self.con)
        self.assertEqual({s["id"] for s in data["suggestions"]}, {a["id"], b["id"]})
        self.assertEqual([x["id"] for x in data["tasks"]], [t])

    def test_a_suggestion_reads_without_its_marks(self):
        why = "Scope is still open [0:12](#/meetings/m-3?t=12). Check the PDF (#doc:sp-202) , it answers Theo's mail (L20). See [the deck](https://x.example/d). Q1 (E3) stays."
        t = tasks.create(self.con, {"title": "Give Theo a call (L20)", "why": why}, "suggested", "meeting")
        self.assertEqual((self.get(t)["title"], self.get(t)["why"]),
                         ("Give Theo a call", "Scope is still open. Check the PDF, it answers Theo's mail. See the deck. Q1 (E3) stays."))
        heard = tasks.create(self.con, {"title": "Cut scenarios for the review (15:30)", "why": "Priya accepted [09:27]. Two teams are named [06:49, 1:14:23], Friday at 14:00.",
                                        "actions": [{"type": "draft", "label": "Think it through", "prompt": "Start from what Priya said [09:27].", "why": "Theo asked for it [00:59]."}]}, "suggested", "meeting")
        r = self.get(heard)   # when it was said is on its source; a time of day stays, and so do the marks in what Claude is asked
        act = json.loads(r["actions_json"])[0]
        self.assertEqual((r["title"], r["why"]), ("Cut scenarios for the review (15:30)", "Priya accepted. Two teams are named, Friday at 14:00."))
        self.assertEqual((act["why"], act["prompt"]), ("Theo asked for it.", "Start from what Priya said [09:27]."))
        mine = tasks.create(self.con, {"title": "Ask about (L20)", "why": "As I typed it , (L20)"})   # the user's own words stay
        self.assertEqual((self.get(mine)["title"], self.get(mine)["why"]), ("Ask about (L20)", "As I typed it , (L20)"))

    def test_a_promise_joins_the_suggestion_it_is_part_of(self):
        """24 Dec 2026: "Send the partner the product answers and slide" and the promise "Answer the partner's product questions"
        stood side by side. Three specific words in common make them one; the idea's expiry leaves the promise."""
        quiet = lambda *a: None
        tasks.cutover(self.con, log=quiet)
        idea = tasks.create(self.con, {"title": "Send Kestrel the product answers and slide", "subtasks": [{"title": "Confirm the Enterprise API limits"}]}, "suggested", "assistant")
        part = self.loop("promise", "Answer the Kestrel product questions, including the Enterprise API rate limits", days=0)
        other = self.loop("promise", "Send Rowan the travel policy with the hotel limits", days=0)
        tasks.sync(self.con, log=quiet)
        at = lambda lid: self.con.execute("SELECT * FROM tasks WHERE loop_id=?", (lid,)).fetchone()
        self.assertEqual((at(part)["parent_id"], at(other)["parent_id"]), (idea, None))
        late = tasks.create(self.con, {"title": "Travel policy ready, hotel limits agreed"}, "suggested", "assistant")   # suggested after the promise was
        tasks.sync(self.con, log=quiet)
        self.assertEqual(at(other)["parent_id"], late)
        before = self.con.total_changes
        tasks.sync(self.con, log=quiet)   # nothing new, nothing moves
        self.assertEqual({x["id"]: x["parent_id"] for x in (at(part), at(other))}, {at(part)["id"]: idea, at(other)["id"]: late})
        self.assertEqual(self.con.total_changes, before)
        tasks.set_status(self.con, idea, "expired", by="archive:expired")
        self.assertEqual((at(part)["status"], at(part)["parent_id"]), ("suggested", None))
        self.assertEqual(self.con.execute("SELECT status FROM loops WHERE id=?", (part,)).fetchone()["status"], "open")

    def test_accepting_and_dismissing(self):
        lid = self.loop("promise", "Write the ORC one-pager", days=0)
        t = tasks.create(self.con, {"title": "ORC one-pager", "loop_id": lid, "subtasks": [{"title": "Outline"}, {"title": "Draft"}]}, "suggested", "assistant")
        tasks.set_status(self.con, t, "open")
        self.assertEqual({r["status"] for r in self.con.execute("SELECT status FROM tasks WHERE parent_id=?", (t,))}, {"open"})
        self.assertIsNotNone(self.get(t)["accepted_at"])
        u = tasks.create(self.con, {"title": "Not wanted", "loop_id": lid}, "suggested", "register")
        tasks.set_status(self.con, u, "dismissed")
        self.assertEqual(self.con.execute("SELECT status, closed_by FROM loops WHERE id=?", (lid,)).fetchone()["status"], "dropped")

    def test_suggestions_expire_after_30_days_and_drop_their_item(self):
        lid = self.loop("promise", "Something old", days=31)
        t = tasks.create(self.con, {"title": "Something old", "loop_id": lid}, "suggested", "register")
        self.con.execute("UPDATE tasks SET created_at=? WHERE id=?", (ago(31), t))
        keep = tasks.create(self.con, {"title": "Accepted long ago"})
        self.con.execute("UPDATE tasks SET created_at=? WHERE id=?", (ago(60), keep))
        self.con.commit()
        tasks.sync(self.con, log=lambda *a: None)
        self.assertEqual(self.get(t)["status"], "expired")
        self.assertEqual(self.get(keep)["status"], "open")
        l = self.con.execute("SELECT status, closed_by FROM loops WHERE id=?", (lid,)).fetchone()
        self.assertEqual((l["status"], l["closed_by"]), ("dropped", "archive:expired"))

    def test_model_suggestions_skip_repeats_and_dismissed(self):
        t = tasks.create(self.con, {"title": "Ship the Q4 roadmap"})
        gone = tasks.create(self.con, {"title": "Book the Team B offsite"}, "suggested", "assistant")
        tasks.set_status(self.con, gone, "dismissed")
        refs = {f"T{t}": {"task_id": t}, "E5": {"label": "Email", "url": "#/inbox?open=5", "item_id": 5}}
        n = tasks.store_suggestions(self.con, [
            {"title": "Ship the Q4 roadmap"},                       # already a task
            {"title": "Book the Team B offsite"},                   # dismissed
            {"add_to": f"T{t}", "subtasks": [{"title": "Ask Rowan for the final dates", "owner": "Rowan Lowell", "refs": ["E5"], "closes": ["E5"]}]},
            {"title": "Agree MCP credit packs", "initiative": "PLT / NOVA", "subtasks": [{"title": "Draft options", "kind": "create"}]},
        ], refs, None, set(), set())
        self.assertEqual(n, 2)
        step = self.con.execute("SELECT * FROM tasks WHERE parent_id=? AND status='suggested'", (t,)).fetchone()
        self.assertEqual(step["owner"], "Rowan Lowell")
        self.assertTrue(json.loads(step["sources_json"])[0]["closes"])
        new = self.con.execute("SELECT * FROM tasks WHERE title='Agree MCP credit packs'").fetchone()
        self.assertEqual((new["status"], new["initiative_id"]), ("suggested", 1))


class NextView(Base):
    def test_ranked_by_weight_date_and_ceo_and_waiting_is_separate(self):
        low = tasks.create(self.con, {"title": "Tidy the roadmap wiki", "initiative": 2})
        high = tasks.create(self.con, {"title": "PLT plan for Milo", "initiative": 1,
                                       "due": (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%d")})
        wait = tasks.create(self.con, {"title": "Budget numbers", "subtasks": [{"title": "Quinn sends numbers", "owner": "Quinn Irving"}]})
        data = tasks.listing(self.con)
        by = {t["id"]: t for t in data["tasks"]}
        self.assertEqual(data["tasks"][0]["id"], high)
        self.assertGreater(by[high]["score"], by[low]["score"])
        self.assertTrue(by[wait]["waiting"])
        self.assertIsNone(by[wait]["next_id"])
        self.assertEqual(by[low]["next_id"], low)   # a task with no steps is its own step
        self.assertIn("Milo Marsh", by[high]["people"])

    def test_untouched_or_past_due_shows_decide_or_drop(self):
        fresh = tasks.create(self.con, {"title": "Fresh"})
        old = tasks.create(self.con, {"title": "Old", "subtasks": [{"title": "Pick the vendor", "kind": "decide"}]})
        late = tasks.create(self.con, {"title": "Late", "due": "2026-01-05"})
        self.con.execute("UPDATE tasks SET created_at=?, updated_at=?, accepted_at=? WHERE id=? OR parent_id=?", (ago(9), ago(9), ago(9), old, old))
        self.con.commit()
        by = {t["id"]: t for t in tasks.listing(self.con)["tasks"]}
        self.assertIsNone(by[fresh]["decide_or_drop"])
        self.assertIn("9 days", by[old]["decide_or_drop"])   # a decision step: 7 days
        self.assertIn("has passed", by[late]["decide_or_drop"])

    def test_a_delegation_is_sams_step_until_he_sends_it(self):
        t = tasks.create(self.con, {"title": "PHP exposure checked", "subtasks": [
            {"title": "Ask Gray to check", "owner": "Quinn Irving", "actions": [{"type": "email", "label": "Email Quinn", "to": ["k@acme.example"], "body": "x"}]}]})
        s = self.con.execute("SELECT id FROM tasks WHERE parent_id=?", (t,)).fetchone()["id"]
        x = next(x for x in tasks.listing(self.con)["tasks"] if x["id"] == t)
        self.assertEqual((x["next_id"], x["waiting"], x["subtasks"][0]["handoff"]), (s, False, True))
        tasks.log_action(self.con, s, 0, "email copied")
        x = next(x for x in tasks.listing(self.con)["tasks"] if x["id"] == t)
        self.assertEqual((x["next_id"], x["waiting"]), (None, True))

    def test_all_steps_done_asks_to_close(self):
        t = tasks.create(self.con, {"title": "T", "subtasks": [{"title": "a"}]})
        s = self.con.execute("SELECT id FROM tasks WHERE parent_id=?", (t,)).fetchone()["id"]
        tasks.set_status(self.con, s, "done")
        x = next(x for x in tasks.listing(self.con)["tasks"] if x["id"] == t)
        self.assertTrue(x["all_done"])
        self.assertEqual((x["steps_done"], x["steps_total"]), (1, 1))


if __name__ == "__main__":
    unittest.main()
