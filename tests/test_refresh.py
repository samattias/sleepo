"""The refresh starts only when the Mac is really awake, says what failed, stops a step that hangs and is tried once more when
it was cut short or left mail or chat unread (assist/awake.py, scheduler.py, coverage.py, api.py; Sam, 23 Dec 2026)."""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import json
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from assist import api, awake, connections, coverage, db, scheduler, source_status

NOW = datetime(2026, 12, 23, 7, 30, tzinfo=scheduler.LONDON)   # a Wednesday


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.con = db.connect(self.dir / "t.db")
        self.addCleanup(self.con.close)
        db.migrate(self.con)


class Awake(unittest.TestCase):
    def says(self, out):
        with mock.patch.object(awake.subprocess, "run", return_value=mock.Mock(stdout=out)):
            return awake.is_awake()

    def test_dark_wake_is_not_awake(self):
        self.assertTrue(self.says('"System Capabilities" = 15'))
        self.assertFalse(self.says('"System Capabilities" = 9'))   # processor and network, no graphics
        self.assertTrue(self.says(""))   # macOS does not say: run as before

    def test_a_step_that_hangs_is_stopped_with_what_it_started(self):
        pidf = tempfile.mktemp()
        t0 = time.time()
        rc, stopped = awake.stream(["/bin/sh", "-c", f"sleep 60 & echo $! > {pidf}; echo working; wait"], "/", on_line=lambda x: None, limit=1)
        self.assertTrue(stopped)
        self.assertNotEqual(rc, 0)
        self.assertLess(time.time() - t0, 15)
        with self.assertRaises(ProcessLookupError):
            os.kill(int(Path(pidf).read_text()), 0)
        os.unlink(pidf)

    def test_a_step_within_its_limit_is_left_alone(self):
        got = []
        self.assertEqual(awake.stream([sys.executable, "-c", "print('hi')"], "/", on_line=got.append, limit=30), (0, False))
        self.assertEqual(got, ["hi\n"])


class Schedule(Base):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(db, "db_path", return_value=self.dir / "t.db")
        p.start()
        self.addCleanup(p.stop)
        d = mock.patch.object(scheduler, "datetime", wraps=datetime)
        self.clock = d.start()
        self.addCleanup(d.stop)
        self.at(NOW)
        self.started = []

    def at(self, t):
        self.clock.now.side_effect = lambda *a: t

    def history(self, *runs):
        (self.dir / "refresh_history.json").write_text(json.dumps({"full": list(runs)}))

    def tick(self, awake=True, running=False):
        return scheduler.tick(self.con, lambda: self.started.append("full"), lambda: running, log=lambda m: None, awake=lambda: awake)

    def test_nothing_starts_in_a_dark_wake_and_the_day_is_not_used_up(self):
        self.assertIsNone(self.tick(awake=False))
        self.assertEqual(self.tick(), "morning")
        self.assertIsNone(self.tick(running=True))
        self.assertEqual(self.started, ["full"])

    def test_a_run_cut_short_is_tried_once_more(self):
        self.tick()
        self.assertEqual(self.tick(), "retry")   # no finish on record and not running: the server stopped under it
        self.assertIsNone(self.tick())
        self.assertEqual(len(self.started), 2)

    def test_unread_sources_are_tried_once_more_other_failures_are_not(self):
        self.tick()
        self.history({"finished": "2026-12-23T07:35:00", "ok": False, "missing": [], "failures": [{"phase": "Tasks", "why": "x"}]})
        self.at(NOW + timedelta(hours=1))
        self.assertIsNone(self.tick())
        self.history({"finished": "2026-12-23T07:35:00", "ok": False, "missing": ["teams"]})
        self.at(NOW + timedelta(minutes=10))
        self.assertIsNone(self.tick())   # not straight away
        self.at(NOW + timedelta(hours=1))
        self.assertEqual(scheduler.retry_due(self.con), "not read: teams")
        self.at(NOW.replace(hour=14, minute=30))
        self.assertIsNone(self.tick())   # not after the cut-off
        self.at(NOW + timedelta(hours=1))
        self.assertEqual(self.tick(), "retry")

    def test_a_good_run_later_in_the_morning_ends_it(self):
        self.tick()
        self.history({"finished": "2026-12-23T07:35:00", "ok": False, "missing": ["teams"]}, {"finished": "2026-12-23T08:00:00", "ok": True})
        self.at(NOW + timedelta(hours=1))
        self.assertIsNone(self.tick())


class ReadTo(Base):
    def pull(self, start, end, finished, complete=1):
        self.con.execute("INSERT INTO pulls (source_id, window_from, window_to, complete, finished_at) VALUES ('teams',?,?,?,?)", (start, end, complete, finished))

    def to(self):
        t = coverage.read_to(self.con, "teams")
        return t and t.strftime("%d %H:%M")

    def test_a_run_frozen_by_sleep_has_read_only_what_its_window_says(self):
        self.assertIsNone(self.to())
        self.pull("2026-12-17T06:16:00Z", "2026-12-18T06:46:00Z", "2026-12-18T06:46:00Z")
        self.pull("2026-12-18T06:15:00Z", "2026-12-23T06:10:00Z", "2026-12-23T08:34:00Z")
        self.assertEqual(self.to(), "23 06:10")
        self.pull("2026-12-23T06:00:00Z", "2026-12-23T09:00:00Z", "2026-12-23T09:00:00Z", complete=0)
        self.assertEqual(self.to(), "23 06:10")

    def test_a_backfill_of_old_days_does_not_count_as_read_up_to_now(self):
        self.pull("2026-12-01T00:00:00Z", "2026-12-02T00:00:00Z", "2026-12-20T09:00:00Z")   # even as the first one on record
        self.pull("2026-12-19T06:16:00Z", "2026-12-20T10:00:00Z", "2026-12-20T10:00:00Z")
        self.pull("2026-12-10T00:00:00Z", "2026-12-11T00:00:00Z", "2026-12-22T15:00:00Z")
        self.assertEqual(self.to(), "20 10:00")

    def test_a_hole_is_where_the_next_pull_starts(self):
        self.pull("2026-12-19T06:16:00Z", "2026-12-20T10:00:00Z", "2026-12-20T10:00:00Z")
        self.pull("2026-12-22T00:00:00Z", "2026-12-23T00:00:00Z", "2026-12-23T07:00:00Z")
        self.assertEqual(self.to(), "20 10:00")

    def test_a_window_written_down_as_later_than_the_pull_is_capped(self):
        self.pull("2026-12-09T06:16:00Z", "2026-12-10T08:00:00Z", "2026-12-10T06:50:00Z")
        self.assertEqual(self.to(), "10 06:50")


class WhatFailed(unittest.TestCase):
    def setUp(self):
        p = mock.patch.dict(api.STATE, {"mode": "sync", "log": "", "phase_index": 0, "failures": [], "started_ts": time.time(),
                                        "phases": [{"name": n, "status": "pending", "started": None, "secs": None} for n in ("Mail sync", "Tasks", "Meeting prep")]})
        p.start()
        self.addCleanup(p.stop)

    def states(self):
        return [x["status"] for x in api.STATE["phases"]]

    def test_the_phase_that_failed_is_the_one_marked_with_its_last_words(self):
        api.phase("Mail sync")
        api.phase("Tasks")
        self.assertFalse(api.step([sys.executable, "-c", "print('reading'); print('database is locked'); raise SystemExit(1)"], "/"))
        api.phase("Meeting prep")
        self.assertTrue(api.step([sys.executable, "-c", "pass"], "/"))
        api.phase("Meeting prep", "done")
        self.assertEqual(self.states(), ["done", "failed", "done"])
        self.assertEqual(api.STATE["failures"], [{"phase": "Tasks", "why": "database is locked"}])

    def test_a_step_over_its_limit_says_so(self):
        api.phase("Tasks")
        with mock.patch.object(awake, "stream", return_value=(-15, True)):
            self.assertFalse(api.step(["x"], "/", limit=2700))
        self.assertEqual(api.STATE["failures"][0]["why"], "it took over 45 minutes and was stopped")


class Sources(Base):
    def test_a_partial_attempts_note_ends_with_the_pull_that_worked(self):
        self.con.execute("UPDATE sources SET health='partial', note='18-21 Dec not read', last_pull_at=? WHERE id='teams'", (db.now(),))
        self.con.execute("INSERT INTO pulls (source_id, agent, complete, finished_at) VALUES ('teams','a',0,'2026-12-22T08:00:00Z')")
        state = lambda: next((x["state"], x["note"]) for x in source_status.streams(self.con) if x["id"] == "teams")
        self.assertEqual(state(), ("capped", "18-21 Dec not read"))
        self.con.execute("INSERT INTO pulls (source_id, agent, complete, finished_at) VALUES ('teams','a',1,'2026-12-23T08:00:00Z')")
        self.assertEqual(state(), ("fresh", ""))

    def test_a_calendar_by_another_name_is_the_calendar(self):
        from assist import ingest
        self.assertEqual(ingest.SOURCE_ALIASES["outlook.calendar"], "calendar")
        self.con.execute("INSERT INTO sources (id, system, name, health) VALUES ('outlook.calendar','outlook','outlook.calendar','planned')")
        self.con.execute("INSERT INTO pulls (source_id, agent, complete) VALUES ('outlook.calendar','a',1)")
        import importlib
        importlib.import_module("assist.migrations.m040_stray_calendar_source").up(self.con)
        self.assertIsNone(self.con.execute("SELECT 1 FROM sources WHERE id='outlook.calendar'").fetchone())
        self.assertEqual(self.con.execute("SELECT source_id FROM pulls").fetchone()[0], "calendar")

    def test_a_connector_that_cannot_be_used_is_known_before_the_pull(self):
        w = [{"key": "CRM", "name": "CRM", "kind": "connector", "feeds": "", "sources": ["salesforce"]}]
        with mock.patch.object(connections, "watched", return_value=w):
            self.assertIsNone(connections.down(self.con, "salesforce"))
            connections.record(self.con, {"CRM": "failed"}, "t")
            self.assertEqual(connections.down(self.con, "salesforce"), ("CRM", "CRM", "failed"))
            self.assertIsNone(connections.down(self.con, "teams"))
            connections.record(self.con, {"CRM": "connected"}, "t")
            self.assertIsNone(connections.down(self.con, "salesforce"))


if __name__ == "__main__":
    unittest.main()
