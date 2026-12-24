"""The search index rebuild (assist/search.py build). On 14 Dec 2026 emptying the FTS5 tables row by row, with secure_delete
on, held the write lock for 7.7 minutes after every Granola sync and file scan, and every write elsewhere (Ask SleePO's
question, a task link) failed with "database is locked". The rebuild now drops and makes the tables again in one savepoint.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests -p test_search_build.py"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from assist import db, search


class Build(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "t.db"
        self.con = db.connect(self.path)
        db.migrate(self.con)
        self.doc("d1", "Quarterly pricing review", "Seat packs and credits for the zebrafinch launch")
        self.doc("d2", "Team B offsite", "Agenda for the kingfisher workshop")
        self.con.commit()

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def doc(self, did, title, body):
        self.con.execute("INSERT INTO documents (id, section, title, body_md, updated_at) VALUES (?, 'Notes', ?, ?, '2026-12-14T10:00:00Z')",
                         (did, title, body))

    def count(self, con, word):
        return con.execute("SELECT COUNT(*) FROM search_fts WHERE search_fts MATCH ?", (word,)).fetchone()[0]

    def test_rebuild_reflects_the_data_and_commits(self):
        n, _ = search.build(self.con)
        self.assertGreaterEqual(n, 2)
        self.assertFalse(self.con.in_transaction)
        self.assertEqual(self.count(self.con, "zebrafinch"), 1)
        self.con.execute("DELETE FROM documents WHERE id='d1'")
        self.con.commit()
        search.build(self.con)
        self.assertEqual(self.count(self.con, "zebrafinch"), 0)   # a removed record leaves the index
        self.assertEqual(self.count(self.con, "kingfisher"), 1)
        tri = self.con.execute("SELECT COUNT(*) FROM search_tri WHERE text LIKE '%kingfisher%'").fetchone()[0]
        self.assertEqual(tri, 1)

    def test_a_promise_opens_in_the_register_and_merged_bets_stay_out(self):
        """24 Dec 2026: a promise found by search opened the Tasks page, with nothing of it there."""
        c = self.con
        c.execute("DELETE FROM initiatives")
        c.executemany("INSERT INTO initiatives(id, slug, name, active) VALUES (?,?,?,?)", [(1, "a", "Heron budget", 1), (2, "b", "Heron finance", 0)])
        c.execute("INSERT INTO commitments(id, kind, title, status, created_at) VALUES (7, 'owed_by_me', 'Send the heron figures', 'open', '2026-12-14T10:00:00Z')")
        c.execute("INSERT INTO loops(id, kind, title, status, fact_type, fact_id, created_at, updated_at) VALUES (31, 'promise', 'Send the heron figures', 'open', 'commitment', 7, "
                  "'2026-12-14T10:00:00Z', '2026-12-14T10:00:00Z')")
        c.commit()
        rows = {r[1]: r for r in search._rows(c)}
        self.assertEqual(rows["t-7"][7], "/loops?open=31")
        self.assertEqual([k for k in rows if k.startswith("i-")], ["i-1"])

    def test_a_failed_rebuild_keeps_the_old_index(self):
        search.build(self.con)
        rows = search._rows

        def broken(con, body_max=None):
            for i, r in enumerate(rows(con, body_max)):
                if i == 1:
                    raise RuntimeError("cut off")
                yield r
        with mock.patch.object(search, "_rows", broken):
            with self.assertRaises(RuntimeError):
                search.build(self.con)
            self.assertFalse(self.con.in_transaction)   # the write lock is let go
            self.stale()
            with self.assertRaises(RuntimeError):
                search.ensure_fresh(self.con, min_age=-1)
            self.assertFalse(self.con.in_transaction)
        self.assertEqual(self.count(self.con, "zebrafinch"), 1)
        self.assertEqual(self.count(self.con, "kingfisher"), 1)

    def test_inside_a_callers_transaction(self):
        self.con.execute("UPDATE documents SET title='Pricing review v2' WHERE id='d1'")
        self.assertTrue(self.con.in_transaction)
        search.build(self.con)
        self.assertFalse(self.con.in_transaction)   # the caller's change is committed with the index, as before
        other = db.connect(self.path)
        try:
            self.assertEqual(other.execute("SELECT title FROM documents WHERE id='d1'").fetchone()[0], "Pricing review v2")
            self.assertEqual(self.count(other, "zebrafinch"), 1)
        finally:
            other.close()

    def test_other_connections_see_the_old_index_until_it_is_done(self):
        search.build(self.con)
        other = db.connect(self.path)
        try:
            seen = []
            rows = search._rows

            def watched(con, body_max=None):
                for r in rows(con, body_max):
                    seen.append(self.count(other, "zebrafinch"))   # mid-build, from another connection
                    yield r
            with mock.patch.object(search, "_rows", watched):
                search.build(self.con)
            self.assertTrue(seen)
            self.assertEqual(set(seen), {1})
        finally:
            other.close()


    def stale(self):
        self.con.execute("UPDATE settings SET value='changed' WHERE key='search_sig'")
        self.con.commit()

    def test_a_search_during_a_rebuild_uses_the_index_there_is(self):
        search.build(self.con)
        self.stale()
        other = db.connect(self.path)
        rows, tried = search._rows, []

        def meanwhile(con, body_max=None):
            for r in rows(con, body_max):
                if not tried:
                    tried.append(1)
                    search.ensure_fresh(other, min_age=-1)   # had raised "database is locked"
                    tried.append(self.count(other, "zebrafinch"))
                yield r
        try:
            with mock.patch.object(search, "_rows", meanwhile):
                search.ensure_fresh(self.con, min_age=-1)
            self.assertEqual(tried[1], 1)
            self.assertFalse(search._stale(other, -1)[0])
            self.assertEqual(other.execute("PRAGMA busy_timeout").fetchone()[0], 30000)   # its other writes still wait their turn
        finally:
            other.close()

    def test_a_search_while_something_else_writes_leaves_the_rebuild_for_later(self):
        search.build(self.con)
        self.stale()
        other = db.connect(self.path)
        try:
            self.con.execute("UPDATE documents SET title='x' WHERE id='d2'")   # an import, not finished
            search.ensure_fresh(other, min_age=-1)
            self.assertTrue(search._stale(other, -1)[0])
            self.con.commit()
            search.ensure_fresh(other, min_age=-1)
            self.assertFalse(search._stale(other, -1)[0])
            self.assertFalse(other.in_transaction)
        finally:
            other.close()

    def test_rebuilds_that_need_the_newest_rows_take_turns(self):
        search.build(self.con)
        self.stale()
        build, built, errors = search.build, [], []

        def go():
            c = db.connect(self.path)
            try:
                search.ensure_fresh(c, wait=True, min_age=-1)
            except Exception as e:
                errors.append(e)
            finally:
                c.close()

        def counted(con):
            built.append(1)
            return build(con)
        with mock.patch.object(search, "build", counted):
            ts = [threading.Thread(target=go) for _ in range(4)]
            [t.start() for t in ts]
            [t.join() for t in ts]
        self.assertEqual(errors, [])
        self.assertEqual(len(built), 1)   # the others found it done

    def test_with_no_index_yet_a_search_waits_for_it(self):
        search.ensure(self.con)
        self.con.commit()
        got = []

        def go():
            c = db.connect(self.path)
            try:
                search.ensure_fresh(c)
                got.append(self.count(c, "zebrafinch"))
            finally:
                c.close()
        ts = [threading.Thread(target=go) for _ in range(3)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(got, [1, 1, 1])


if __name__ == "__main__":
    unittest.main()
