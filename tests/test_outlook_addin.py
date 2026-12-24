"""SleePO inside Outlook (assist/outlook_addin.py; Sam, 16 Dec 2026): the email Outlook has open is found by its Message-ID
(with or without angle brackets, the Inbox copy before the Sent one), the reply shown is the one being worked on before the
recommended one, the lookup writes nothing, the manifest is well-formed and points only at the pane's own https files, the
file route serves only those, and the certificate is for localhost alone and is not a certificate authority.
On a throwaway database and folder; nothing is trusted in the keychain and no listener starts.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import os
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

from assist import db, outlook_addin as oa, reply_working


class Lookup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = mock.patch.dict(os.environ, {"ASSIST_DB": str(Path(tmp.name) / "t.db")})
        p.start()
        self.addCleanup(p.stop)
        self.con = db.connect()
        db.migrate(self.con)
        self.addCleanup(self.con.close)
        self.inbox = self.mail("outlook.inbox", "inbox", "mail:in1")
        self.sent = self.mail("outlook.sent", "sent", "mail:se1")

    def mail(self, source, folder, ext):
        iid, _ = db.upsert_item(self.con, source, ext, "mail", "2026-12-16T09:00:00Z", subject="Budget")
        self.con.execute("INSERT INTO mail_messages (item_id, graph_id, folder, internet_message_id, from_name, from_address, subject, "
                         "received_at, body_text, synced_at) VALUES (?, ?, ?, '<ABC.123@example.com>', 'Pat Example', 'pat@example.com', "
                         "'Budget', '2026-12-16T09:00:00Z', 'Can you approve?', '2026-12-16T09:00:00Z')", (iid, ext, folder))
        self.con.commit()
        return iid

    def test_found_by_message_id_inbox_copy_first(self):
        for mid in ("<ABC.123@example.com>", "abc.123@example.com", " <abc.123@EXAMPLE.com> "):
            d = oa.lookup(self.con, mid)
            self.assertTrue(d["found"], mid)
            self.assertEqual(d["item_id"], self.inbox)
        self.assertIn(f"open={self.inbox}", d["href"])
        self.assertFalse(oa.lookup(self.con, "<other@example.com>")["found"])
        self.assertFalse(oa.lookup(self.con, "")["found"])

    def test_working_reply_before_the_recommended_one(self):
        self.con.execute("INSERT INTO reply_predrafts (item_id, status, subject, body, notes, mode, created_at, recipients) "
                         "VALUES (?, 'ok', 'Re: Budget', 'Recommended text', 'a note', 'replyall', '2026-12-16T09:05:00Z', '[]')", (self.inbox,))
        self.con.commit()
        d = oa.lookup(self.con, "<ABC.123@example.com>")
        self.assertEqual((d["draft"]["body"], d["draft"]["source"], d["draft"]["mode"]), ("Recommended text", "recommended", "replyall"))
        reply_working.put(self.con, self.inbox, "My own version", "reply", "edit")
        d = oa.lookup(self.con, "<ABC.123@example.com>")
        self.assertEqual((d["draft"]["body"], d["draft"]["source"]), ("My own version", "edit"))

    def test_a_failed_recommendation_is_no_draft(self):
        self.con.execute("INSERT INTO reply_predrafts (item_id, status, error, tries, created_at) VALUES (?, 'error', 'x', 1, '2026-12-16T09:05:00Z')", (self.inbox,))
        self.con.commit()
        d = oa.lookup(self.con, "<ABC.123@example.com>")
        self.assertIsNone(d["draft"])
        self.assertEqual(d["predraft"], "error")

    def test_the_lookup_writes_nothing(self):
        reply_working.ensure_schema(self.con)
        self.con.commit()
        before = self.con.total_changes
        oa.lookup(self.con, "<ABC.123@example.com>")
        oa.lookup(self.con, "<nothing@example.com>")
        self.assertEqual(self.con.total_changes, before)


class Manifest(unittest.TestCase):
    def test_well_formed_and_only_the_panes_own_https_files(self):
        root = ET.fromstring(oa.manifest().encode())
        self.assertEqual(root.find("{http://schemas.microsoft.com/office/appforoffice/1.1}Id").text, oa.APP_ID)
        urls = [e.get("DefaultValue") for e in root.iter() if (e.get("DefaultValue") or "").startswith("http")]
        self.assertTrue(urls)
        for u in urls:
            self.assertTrue(u.startswith(f"https://localhost:{oa.PORT}/outlook/"), u)
            name = u.rsplit("/", 1)[1]
            self.assertIn(name, oa.FILES)
            self.assertTrue((oa.WEB / name).is_file(), name)
        self.assertEqual(root.find("{http://schemas.microsoft.com/office/appforoffice/1.1}Permissions").text, "ReadItem")

    def test_every_pane_file_exists(self):
        for n in oa.FILES:
            self.assertTrue((oa.WEB / n).is_file(), n)


class Files(unittest.TestCase):
    def test_only_the_panes_files_by_exact_name(self):
        from assist.routes import outlook as r
        self.assertEqual(str(r.outlook_file("taskpane.html").path), str(oa.WEB / "taskpane.html"))
        for bad in ("../outlook_addin.py", "taskpane.html/../../api.py", "TASKPANE.HTML", "manifest.json"):
            with self.assertRaises(HTTPException):
                r.outlook_file(bad)

    def test_the_pane_may_call_the_server(self):
        from assist import api
        self.assertTrue(oa.ORIGINS <= api.TRUSTED_ORIGINS)


class Certificate(unittest.TestCase):
    def test_for_localhost_only_and_not_an_authority(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"ASSIST_DB": str(Path(tmp) / "t.db")}):
            self.assertTrue(oa.make_cert())
            self.assertFalse(oa.make_cert())   # kept
            self.assertEqual(oa.key().stat().st_mode & 0o777, 0o600)
            text = subprocess.run(["/usr/bin/openssl", "x509", "-in", str(oa.cert()), "-noout", "-text"],
                                  capture_output=True, text=True, check=True).stdout
            self.assertIn("CA:FALSE", text)
            self.assertIn("DNS:localhost", text)
            self.assertIn("IP Address:127.0.0.1", text)
            self.assertIn("TLS Web Server Authentication", text)
            self.assertIn(str(oa.cert()), oa.trust_command())
            self.assertIn("-p ssl -s localhost", oa.trust_command())


if __name__ == "__main__":
    unittest.main()
