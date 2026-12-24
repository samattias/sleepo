"""An email's attachments open in Documents with a preview (Sam, 7 Dec 2026: "show the attachments to emails ... I can click
on it, and it would open ... in documents ... where I could preview it"). The original is read from Apple Mail per view
(assist/applemail.py attachment, assist/previews.py): the right file by name and number, a PDF served as it is, an Office
file written to a private temporary folder only while Quick Look renders it, a friendly page when Apple Mail has not
downloaded it, and nothing written to the database. On a throwaway database and preview cache; Apple Mail and Quick Look
are faked.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import os
import tempfile
import unittest
from email.message import EmailMessage
from pathlib import Path
from unittest import mock

from assist import applemail, db, documents, previews

PDF = b"%PDF-1.4 the offer"
DECK_A = b"PK first deck"
DECK_B = b"PK second deck"


def message(with_files=True):
    m = EmailMessage()
    m["Subject"] = "Offer"
    m.set_content("Please find the offer attached.")
    m.add_attachment(PDF if with_files else b"", maintype="application", subtype="pdf", filename="Offer.pdf")
    m.add_attachment(DECK_A, maintype="application", subtype="vnd.openxmlformats-officedocument.presentationml.presentation", filename="Deck.pptx")
    m.add_attachment(DECK_B, maintype="application", subtype="vnd.openxmlformats-officedocument.presentationml.presentation", filename="Deck.pptx")
    if not with_files:   # a .partial.emlx: Apple Mail keeps the headers, not the files
        for part in m.iter_attachments():
            part.set_payload("")
    return m


class AttachmentPreview(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.msg = message()
        self.temps = []
        real_mkdtemp = tempfile.mkdtemp

        def mkdtemp(*a, **k):   # the private folder Quick Look reads from, so the test can check it is gone
            d = real_mkdtemp(*a, dir=str(self.root), **{x: y for x, y in k.items() if x != "dir"})
            self.temps.append(Path(d))
            return d
        for p in (mock.patch.dict(os.environ, {"ASSIST_DB": str(self.root / "t.db")}),
                  mock.patch.object(previews, "CACHE", self.root / "cache"),
                  mock.patch.object(applemail, "_message", lambda imid: (self.msg, {}) if imid == "<offer@example.com>" else (None, {})),
                  mock.patch.object(previews.tempfile, "mkdtemp", mkdtemp),
                  mock.patch.dict(previews._MISSES, clear=True),       # the misses and presence each test sees are its own
                  mock.patch.dict(applemail._PRESENT, clear=True)):
            p.start()
            self.addCleanup(p.stop)
        self.db_file = self.root / "t.db"
        self.con = db.connect()
        db.migrate(self.con)
        self.addCleanup(self.con.close)
        self.mail, _ = db.upsert_item(self.con, "outlook.inbox", "mail:1", "mail", "2026-12-07T09:00:00Z", subject="Offer")
        self.con.execute("INSERT INTO mail_messages (item_id, graph_id, folder, internet_message_id, from_name, from_address, subject, received_at, "
                         "body_text, has_attachments, synced_at) VALUES (?, 'g1', 'inbox', '<offer@example.com>', 'Camille Roux', 'camille@example.fr', "
                         "'Offer', '2026-12-07T09:00:00Z', 'Please find the offer attached.', 1, '2026-12-07T09:00:00Z')", (self.mail,))
        ids = []
        for gid, name in (("am1:Offer.pdf", "Offer.pdf"), ("am2:Deck.pptx", "Deck.pptx"), ("am3:Deck.pptx", "Deck.pptx")):
            ids.append(self.con.execute("INSERT INTO mail_attachments (item_id, graph_id, name, content_type, size, is_inline, kind, text) "
                                        "VALUES (?, ?, ?, 'application/octet-stream', 20, 0, 'file', 'text')", (self.mail, gid, name)).lastrowid)
        self.con.commit()
        self.pdf, self.deck_a, self.deck_b = (f"ma-{i}" for i in ids)

    def test_an_attached_email_shows_its_subject_and_words(self):
        """24 Dec 2026: it had shown as "attachment-1 · not downloaded"."""
        inner = EmailMessage()
        inner["Subject"], inner["From"], inner["To"] = "Contract: renewal 2027", "Ben Roe <ben@example.com>", "Ada <ada@example.com>"
        inner.set_content("We accept the renewal at the same price.")
        outer = EmailMessage()
        outer["Subject"] = "See attached"
        outer.set_content("As discussed.")
        outer.add_attachment(inner)
        a = applemail._attachments(outer, with_text=True)[0]
        self.assertEqual((a["name"], a["downloaded"]), ("Contract renewal 2027.eml", True))
        self.assertIn("We accept the renewal at the same price.", a["text"])
        self.assertIn("From: Ben Roe", a["text"])
        i, name, part = next(applemail._attachment_parts(outer))
        self.assertEqual((i, name), (1, "Contract renewal 2027.eml"))
        self.assertIn(b"We accept the renewal", applemail._part_bytes(part, name, {}))

    def test_the_original_is_read_by_name_and_number(self):
        self.assertEqual(previews.attachment_bytes(self.con, self.pdf)[:2], (PDF, "Offer.pdf"))
        self.assertEqual(previews.attachment_bytes(self.con, self.deck_a)[0], DECK_A)
        self.assertEqual(previews.attachment_bytes(self.con, self.deck_b)[0], DECK_B)   # same name: its own number
        self.assertEqual(applemail.attachments_present("<offer@example.com>"), {"Offer.pdf", "Deck.pptx"})
        self.assertIsNone(previews.attachment_bytes(self.con, "ma-999"))
        self.assertIsNone(previews.attachment_bytes(self.con, "ma-../1"))

    def test_preview_modes_and_the_documents_list(self):
        self.assertEqual(previews.mode(self.con, self.pdf), "pdf")
        self.assertEqual(previews.mode(self.con, self.deck_a), "quicklook")
        views = {d["id"]: d["view"] for d in documents.listing(self.con)}
        self.assertEqual((views[self.pdf], views[self.deck_a]), ("pdf", "quicklook"))
        self.con.execute("UPDATE mail_messages SET internet_message_id=NULL WHERE item_id=?", (self.mail,))   # not from Apple Mail: its text
        self.assertEqual(documents.listing(self.con)[0]["view"], "text")

    def test_quick_look_reads_a_private_copy_that_is_then_deleted(self):
        seen = []

        def qlmanage(cmd, **k):
            src, out = Path(cmd[-1]), Path(cmd[cmd.index("-o") + 1])
            seen.append((src.name, src.read_bytes()))
            if "-p" in cmd:
                (out / f"{src.name}.qlpreview").mkdir(parents=True)
                (out / f"{src.name}.qlpreview" / "Preview.html").write_text("<p>slide 1</p>")
            else:
                (out / f"{src.name}.png").write_bytes(b"png")
            return mock.Mock(returncode=0)
        with mock.patch.object(previews.subprocess, "run", qlmanage):
            ql = previews.quicklook(self.con, self.deck_b)
            th = previews.thumbnail(self.con, self.deck_b, 320)
            again = previews.quicklook(self.con, self.deck_b)   # cached: Apple Mail is not read again
        self.assertEqual((ql / "Preview.html").read_text(), "<p>slide 1</p>")
        self.assertTrue(th and th.exists())
        self.assertEqual(again, ql)
        self.assertEqual(seen, [("attachment.pptx", DECK_B), ("attachment.pptx", DECK_B)])   # a fixed name, its extension
        self.assertTrue(self.temps)
        self.assertFalse([d for d in self.temps if d.exists()])   # the copy Quick Look read is gone

    def test_routes_serve_the_file_or_say_it_is_not_here(self):
        from assist.routes import knowledge, mail
        r = knowledge.api_preview_file(self.pdf)
        self.assertEqual((r.status_code, r.body, r.media_type), (200, PDF, "application/pdf"))
        d = mail.api_mail_attachment(self.mail, int(self.deck_a[3:]), download=1, file=1)
        self.assertEqual(d.body, DECK_A)
        self.assertIn("attachment; filename*=UTF-8''Deck.pptx", d.headers["content-disposition"])
        self.assertEqual(mail.api_mail_attachment(self.mail, int(self.pdf[3:])).body.decode(), "text")   # without file=1: the text, as before
        self.msg = message(with_files=False)   # Apple Mail has not downloaded the files
        self.assertEqual(applemail.attachments_present("<offer@example.com>"), set())
        r = knowledge.api_preview_file(self.pdf)
        self.assertEqual(r.status_code, 404)
        self.assertIn(b"not on this Mac", r.body)
        with mock.patch.object(previews.subprocess, "run") as run:
            r = knowledge.api_preview_quicklook(self.deck_a, "Preview.html")
        run.assert_not_called()
        self.assertEqual(r.status_code, 404)

    def test_the_email_says_which_originals_are_here_and_nothing_is_written(self):
        from assist.routes import mail
        before = self.db_file.stat().st_mtime_ns
        with mock.patch.object(mail, "_rich", lambda imid: {}):
            d = mail.api_mail_one(self.mail)
        import json
        atts = json.loads(d.body)["attachments"]
        self.assertEqual([a["original"] for a in atts], [True, True, True])
        previews.attachment_bytes(self.con, self.pdf)
        self.assertEqual(self.db_file.stat().st_mtime_ns, before)

    def test_a_file_sam_added_is_text_only(self):
        # links.add_file: kept as text, no original; same name as a real attachment, still never previewed or downloaded
        aid = self.con.execute("INSERT INTO mail_attachments (item_id, graph_id, name, size, is_inline, kind, text) "
                               "VALUES (?, 'sam:abc', 'Offer.pdf', 20, 0, 'added', 'his notes')", (self.mail,)).lastrowid
        self.con.commit()
        doc = f"ma-{aid}"
        self.assertIsNone(previews.mode(self.con, doc))
        self.assertIsNone(previews.attachment_bytes(self.con, doc))
        self.assertEqual({d["id"]: d["view"] for d in documents.listing(self.con)}[doc], "text")
        from assist.routes import mail
        with mock.patch.object(mail, "_rich", lambda imid: {}):
            import json
            atts = {a["id"]: a for a in json.loads(mail.api_mail_one(self.mail).body)["attachments"]}
        self.assertFalse(atts[aid]["original"])

    def test_only_what_can_be_served_counts_as_here(self):
        # an attached email decodes to nothing, a file over the limit is refused: neither is offered
        self.msg.add_attachment(message(), filename="Forwarded.eml")
        self.msg.add_attachment(b"x" * 64, maintype="video", subtype="mp4", filename="Demo.mp4")
        with mock.patch.object(applemail, "MAX_ORIGINAL_BYTES", 32):
            self.assertEqual(applemail.attachments_present("<offer@example.com>"), {"Offer.pdf", "Deck.pptx"})
            applemail._PRESENT.clear()
            self.assertIsNone(applemail.attachment("<offer@example.com>", "Demo.mp4"))
            self.assertIsNone(applemail.attachment("<offer@example.com>", "Forwarded.eml"))

    def test_a_miss_is_not_looked_for_again_at_once(self):
        reads = []
        real = applemail._message
        with mock.patch.object(applemail, "_message", lambda imid: reads.append(imid) or real(imid)):
            self.msg = message(with_files=False)
            self.assertIsNone(previews.attachment_bytes(self.con, self.pdf))
            self.assertIsNone(previews.thumbnail(self.con, self.pdf, 160))
            self.assertIsNone(previews.thumbnail(self.con, self.pdf, 160))
            self.assertEqual(len(reads), 1)                      # one read of Apple Mail for the three asks
            from assist.routes import knowledge
            self.assertFalse(knowledge.api_document_card(self.pdf).body.decode().count('"original":true'))
            previews._MISSES.clear()
            self.msg = message()                                 # Apple Mail has it now: found once the miss is forgotten
            self.assertIn(b'"original":true', knowledge.api_document_card(self.pdf).body)
        self.assertIn(b'"original":null', knowledge.api_document_card("lf-1").body)

    def test_a_file_quick_look_never_finishes_with_is_not_asked_for_again(self):
        asked = []

        def hangs(cmd, **k):
            asked.append(k["timeout"])
            raise previews.subprocess.TimeoutExpired(cmd, k["timeout"])
        with mock.patch.object(previews.subprocess, "run", hangs):
            self.assertIsNone(previews.thumbnail(self.con, self.deck_a, 160))   # the list shows the file's icon, not an error
            with mock.patch.object(previews.time, "time", lambda t=previews.time.time(): t + 3600):
                self.assertIsNone(previews.thumbnail(self.con, self.deck_a, 160))
            self.assertEqual(len(asked), 1)                                     # an hour later: still not kept waiting
            self.assertLessEqual(asked[0], 15)
            self.assertIsNone(previews.quicklook(self.con, self.deck_a))        # the preview itself is asked for on its own
            self.assertIsNone(previews.quicklook(self.con, self.deck_a))
        self.assertEqual(len(asked), 2)
        self.assertFalse([d for d in self.temps if d.exists()])

    def test_the_sender_cannot_name_the_temporary_file(self):
        seen = []

        def qlmanage(cmd, **k):
            seen.append(Path(cmd[-1]).name)
            return mock.Mock(returncode=0)
        for name in ("..", "\u65e5\u672c" * 120 + ".pptx", "x.p/ptx"):
            self.con.execute("UPDATE mail_attachments SET name=? WHERE id=?", (name, int(self.deck_a[3:])))
            self.msg = message()
            for part in self.msg.iter_attachments():
                if part.get_filename() == "Deck.pptx":
                    part.replace_header("Content-Disposition", part["Content-Disposition"].replace('"Deck.pptx"', '"%s"' % name))
                    break
            previews._MISSES.clear()
            with mock.patch.object(previews.subprocess, "run", qlmanage):
                self.assertIsNone(previews.thumbnail(self.con, self.deck_a, 160))   # no picture made, and no error
        self.assertEqual(seen, ["attachment", "attachment.pptx", "attachment"])

    def test_text_files_read_as_text(self):
        self.con.execute("UPDATE mail_attachments SET name='Notes.md' WHERE id=?", (int(self.pdf[3:]),))
        self.assertIsNone(previews.mode(self.con, self.pdf))
        self.assertEqual({d["id"]: d["view"] for d in documents.listing(self.con)}[self.pdf], "text")


if __name__ == "__main__":
    unittest.main()
