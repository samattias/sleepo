"""One definition of source freshness (assist/source_status.py), shared by the Today widget, the Sources pages and the brief.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import tempfile
import re
import unittest
from unittest import mock
from datetime import datetime, timedelta, timezone
from pathlib import Path

from assist import db, source_status

NOW = datetime(2026, 10, 13, 8, 0, tzinfo=timezone.utc)


def ago(h):
    return (NOW - timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")


class SourceStatus(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.con = db.connect(Path(self.tmp.name) / "t.db")
        db.migrate(self.con)
        self.con.execute("DELETE FROM sources")   # a new database is seeded with the core sources (m031); these tests set their own
        rows = [("outlook.inbox", "outlook", "ok", ago(1), ""), ("outlook.sent", "outlook", "ok", ago(2), ""),
                ("sharepoint", "sharepoint", "ok", ago(116), ""),       # stored health says ok, but it is five days old
                ("salesforce", "salesforce", "ok", ago(108), ""),       # weekly by design: not stale yet
                ("slack", "slack", "ok", ago(1), "not authenticated"), ("teams", "teams", "capped", ago(1), "")]
        for i, (sid, system, health, last, note) in enumerate(rows):
            self.con.execute("INSERT OR REPLACE INTO sources(id, system, name, health, last_pull_at, note, sort) VALUES (?,?,?,?,?,?,?)",
                             (sid, system, sid, health, last, note, i))
        self.con.execute("INSERT INTO pulls(source_id, agent, finished_at) VALUES ('outlook.inbox', 'assist mail-local', ?)", (ago(1),))
        self.con.commit()

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def test_states_age_and_do_not_trust_stored_health(self):
        s = {x["id"]: x["state"] for x in source_status.streams(self.con, NOW)}
        self.assertEqual(s, {"outlook.inbox": "fresh", "outlook.sent": "fresh", "sharepoint": "stale", "salesforce": "fresh", "slack": "off", "teams": "capped"})

    def test_system_age_is_its_stale_streams_not_a_fresh_one(self):
        # the roadmap workbook never goes stale; an old one must not make SharePoint look 20 days old
        self.con.execute("INSERT INTO sources(id, system, name, health, last_pull_at, sort) VALUES ('roadmap','sharepoint','roadmap','ok',?,9)", (ago(480),))
        self.con.commit()
        self.assertEqual(round(source_status.systems(self.con, NOW)["sharepoint"]["age_hours"]), 116)

    def test_system_takes_worst_stream_and_via(self):
        sysmap = source_status.systems(self.con, NOW)
        self.assertEqual(sysmap["outlook"]["state"], "fresh")
        self.assertEqual(sysmap["outlook"]["via"], "Apple Mail")
        self.assertEqual(sysmap["sharepoint"]["label"], "Stale")


class About(unittest.TestCase):
    """24 Dec 2026: the page said "Mail bodies are never stored" about mail whose text SleePO holds."""

    def test_every_source_says_how_it_is_read_and_what_it_needs(self):
        for s in ("granola", "outlook", "calendar", "teams", "slack", "sharepoint", "salesforce", "local"):
            x = source_status.about(s)
            self.assertTrue(x["how"] and x["auth"], s)
            self.assertNotRegex(x["how"] + x["auth"], r"\.py\b|inbox/|/mcp|never stored", s)   # for a reader, not a developer
        self.assertEqual(source_status.about("something-else"), {})   # its own import describes it

    def test_mail_text_is_said_to_be_kept(self):
        self.assertIn("kept on this Mac", source_status.about("outlook")["how"])

    def test_the_crm_connector_comes_from_the_org_pack(self):
        with mock.patch.object(source_status.org, "section", return_value={"connector": "Acme_CRM"}):
            self.assertIn("Acme CRM", source_status.about("salesforce")["how"])

    def test_no_company_is_named_in_the_code(self):
        src = Path(source_status.__file__).read_text()
        self.assertFalse(re.search(r"acme", src.split("ABOUT = {")[1].split("def _age_hours")[0], re.I))


if __name__ == "__main__":
    unittest.main()
