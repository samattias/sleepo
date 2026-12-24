"""Lookups a writer may ask for while it drafts (assist/lookup.py, assist/filetext.py; 24 Dec 2026). What must never be
shown: people and HR matters, personal meetings, SleePO's own briefs, anything after `until`. What a claim cites must have
been shown, with those words. Made-up people, companies and figures only.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests -p test_lookup.py"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import json
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import openpyxl

from assist import db, filetext, localfiles, lookup


def ago(days):
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.con = db.connect(self.dir / "t.db")
        db.migrate(self.con)
        self.con.execute("INSERT OR IGNORE INTO sources(id, system, name) VALUES ('outlook.inbox','outlook','i'), ('outlook.sent','outlook','s'), "
                         "('teams','teams','t'), ('local','local','l'), ('sharepoint','sp','sp'), ('granola','granola','g')")
        self.con.execute("PRAGMA foreign_keys=OFF")

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def item(self, iid, kind="mail", source="outlook.inbox", days=2, subject="Price list", text="t", retention="general", thread=None, ext=None, who="Ana Thorne"):
        self.con.execute("INSERT INTO items(id, source_id, external_id, kind, ts, pulled_at, subject, text, retention, thread, from_name) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                         (iid, source, ext or f"x{iid}", kind, ago(days), ago(0), subject, text, retention, thread, who))

    def mail(self, iid, body, subject="Price list", days=2, **kw):
        self.item(iid, subject=subject, days=days, text=body[:50], **kw)
        self.con.execute("INSERT INTO mail_messages(item_id, graph_id, folder, from_name, from_address, to_json, cc_json, subject, received_at, body_text, synced_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                         (iid, f"g{iid}", "inbox", kw.get("who", "Ana Thorne"), "ana@example.com", "[]", "[]", subject, ago(days), body, ago(0)))


class Search(Base):
    """search() filters what the index returns: the index itself is replaced here."""
    def hits(self, *refs):
        return [{"kind": k, "ref": r, "title": t, "ts": ts, "url": "/x", "sub": "", "snippet": s, "score": 1, "passages": [s], "people": p} for k, r, t, ts, s, p in refs]

    def search(self, desk, rows, **kw):
        with mock.patch("assist.retrieve.records", return_value=rows):
            return desk.search("price", **kw)

    def test_people_matters_and_personal_meetings_are_never_shown(self):
        self.item(1), self.item(2, retention="people"), self.item(3, retention="hr_legal"), self.item(4, kind="note", source="granola")
        self.con.execute("INSERT INTO meetings(id, title, starts_at, status, note_item_id) VALUES (9, 'Private', ?, 'personal', 4)", (ago(1),))
        rows = self.hits(("email", "e-1", "Price list", ago(2), "The price is 40", ""), ("email", "e-2", "About Leo", ago(2), "secret one", ""),
                         ("email", "e-3", "Case", ago(2), "secret two", ""), ("meeting", "m-9", "Private", ago(1), "secret three", ""))
        out = self.search(lookup.Desk(self.con), rows)
        self.assertIn("The price is 40", out)
        self.assertNotIn("secret", out)

    def test_nothing_later_than_until(self):
        self.item(1, days=9), self.item(2, days=1)
        rows = self.hits(("email", "e-1", "Old", ago(9), "early words", ""), ("email", "e-2", "New", ago(1), "late words", ""))
        out = self.search(lookup.Desk(self.con, until=ago(5)), rows)
        self.assertIn("early words", out)
        self.assertNotIn("late words", out)

    def test_an_excluded_email_stays_out(self):
        self.item(1), self.item(2)
        rows = self.hits(("email", "e-1", "A", ago(2), "answer sent", ""), ("email", "e-2", "B", ago(2), "other words", ""))
        out = self.search(lookup.Desk(self.con, exclude=[1]), rows)
        self.assertNotIn("answer sent", out)

    def test_with_a_person(self):
        self.item(1), self.item(2)
        rows = self.hits(("email", "e-1", "A", ago(2), "from ana", "Ana Thorne"), ("email", "e-2", "B", ago(2), "from ben", "Ben Okoye"))
        out = self.search(lookup.Desk(self.con), rows, who="Ben Okoye")
        self.assertIn("from ben", out)
        self.assertNotIn("from ana", out)

    def test_own_briefs_are_not_evidence(self):
        self.con.execute("INSERT INTO documents(id, section, title, body_md, updated_at) VALUES ('prep/x', 'Prep', 'Brief', 'it says so', ?)", (ago(0),))
        self.assertFalse(lookup.Desk(self.con).allowed("prep/x", "", "Brief"))

    def test_the_trail_says_what_was_looked_at(self):
        d = lookup.Desk(self.con)
        self.search(d, [])
        self.assertEqual(d.trail, [{"do": "search", "text": "Searched for “price”", "n": 0}])


class Read(Base):
    def test_an_email_with_find(self):
        self.mail(1, "Hello,\n\n" + "Nothing here. " * 60 + "The add-on costs 90 a year.\n" + "More of nothing. " * 60)
        out = lookup.Desk(self.con).read("e-1", find="add-on")
        self.assertIn("The add-on costs 90 a year", out)
        self.assertLess(len(out), 1600)

    def test_a_private_email_cannot_be_opened(self):
        self.mail(1, "secret", retention="people")
        self.assertIn("nothing to read", lookup.Desk(self.con).read("e-1"))

    def test_unknown_lookup_and_reference(self):
        d = lookup.Desk(self.con)
        self.assertIn("There is no lookup", d.run({"do": "delete", "ref": "e-1"}))
        self.assertIn("nothing to read", d.run({"do": "read", "ref": "e-99"}))
        self.assertEqual(d.run("rm -rf"), "Not a lookup.")


class Cite(Base):
    def test_only_what_was_shown_and_only_its_words(self):
        self.mail(1, "We agreed on a price of 40 for each site."), self.mail(2, "Lunch on Friday?")
        d = lookup.Desk(self.con)
        self.assertIsNone(d.cite("e-1", "a price of 40"))          # not read in this run
        d.read("e-1"), d.read("e-2")
        got = d.cite("[e-1]", "“a price of 40 for each site”")
        self.assertEqual((got["ref"], got["kind"]), ("e-1", "email"))
        self.assertTrue(got["quote"])
        self.assertIn("open=1", got["url"])
        self.assertEqual(d.cite("e-1", "a price of 55 for each site")["quote"], "")   # words it does not say
        self.assertEqual(d.cite("e-2", "a price of 40 for each site")["ref"], "e-1")  # the source that does say them


class Tables(unittest.TestCase):
    SHEET = "## Sheet: Usage (4 rows)\nCustomer\tRegion\tUsers\nAcorn Foods\tEMEA\t810\nBirch Bank\tNA\t45\nCedar Rail\tEMEA\t12\nElm Post\tNA\t7"

    def test_a_row_comes_with_its_headings(self):
        out = lookup.table_rows(self.SHEET, "Birch")
        self.assertIn("Customer: Birch Bank; Region: NA; Users: 45", out)
        self.assertNotIn("Acorn", out)

    def test_not_a_table(self):
        self.assertIsNone(lookup.table_rows("One line.\nTwo lines, with a comma.\nThree.\nFour.\nFive.", "comma"))

    def test_quoted_commas_in_csv(self):
        out = lookup.table_rows('name,place,users\n"Acorn, Inc",Leeds,810\nBirch,York,4\nCedar,Hull,2', "Acorn")
        self.assertIn("name: Acorn, Inc; place: Leeds; users: 810", out)


class Workbooks(Base):
    """24 Dec 2026: a workbook was kept as its words alone, every number dropped, so no draft could quote a figure."""
    def workbook(self, name="usage.xlsx"):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Usage"
        for row in (["Customer", "Users", "Share", "From"], ["Acorn Foods", 810, 0.255, datetime(2026, 10, 1)], ["Birch Bank", 45.5, 0.01, None]):
            ws.append(row)
        ws["C2"].number_format = ws["C3"].number_format = "0.0%"
        p = self.dir / name
        wb.save(p)
        return p

    def test_numbers_dates_and_percentages_are_kept(self):
        text = localfiles.extract(self.workbook(), "xlsx")
        self.assertIn("Acorn Foods\t810\t25.5%\t2026-10-01", text)
        self.assertIn("Birch Bank\t45.5\t1%", text)

    def test_a_lookup_reads_the_original(self):
        p = self.workbook()
        self.item(5, kind="doc", source="local", subject=p.name, text="Customer Users Share From Acorn Foods Birch Bank", ext=f"file:{p}")
        with mock.patch("assist.chat_tools.allowed_path", side_effect=lambda x, *a: Path(x)):
            out = lookup.Desk(self.con).read("lf-5", find="Birch")
        self.assertIn("Users: 45.5", out)

    def test_an_excluded_folder_is_not_opened(self):
        p = self.workbook()
        self.item(5, kind="doc", source="local", subject=p.name, text="Customer", ext=f"file:{p}")
        with mock.patch("assist.chat_tools.allowed_path", return_value=None):
            self.assertIsNone(filetext.whole(self.con, "lf-5", p.name, "Customer"))

    def test_stored_ones_are_read_again_once(self):
        p = self.workbook()
        self.item(5, kind="doc", source="local", subject=p.name, text="Customer Users Acorn Foods", ext=f"file:{p}")
        self.con.commit()
        with mock.patch("assist.chat_tools.allowed_path", side_effect=lambda x, *a: Path(x)):
            self.assertEqual(filetext.repair(self.con, log=lambda *a: None), 1)
            self.assertEqual(filetext.repair(self.con, log=lambda *a: None), 0)
        self.assertIn("\t810\t", self.con.execute("SELECT text FROM items WHERE id=5").fetchone()[0])

    def test_a_word_file_keeps_its_lines_tables_fields_and_comments(self):
        """24 Dec 2026: Word files were stored as one line, "R&amp;D Head count", without form fields and comments."""
        w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        t = lambda *runs: "".join(f"<w:r><w:t>{x}</w:t></w:r>" for x in runs)
        body = (f'<w:p><w:pPr><w:pStyle w:val="berschrift1"/></w:pPr>{t("R&amp;D Head", "count")}</w:p>'
                f'<w:p><w:pPr><w:tabs><w:tab w:val="left"/></w:tabs></w:pPr><w:r><w:t>Term</w:t><w:tab/><w:t>12 months</w:t><w:br/><w:t>then yearly</w:t></w:r></w:p>'
                f'<w:sdt><w:sdtContent><w:p><w:pPr><w:numPr/></w:pPr>{t("Supplier: Acorn")}</w:p></w:sdtContent></w:sdt>'
                f'<w:p>{t("Kept")}<w:del><w:r><w:delText>gone</w:delText></w:r></w:del></w:p>'
                f'<w:tbl><w:tr><w:tc><w:p>{t("Users")}</w:p></w:tc><w:tc><w:p>{t("810")}</w:p><w:p>{t("named")}</w:p></w:tc></w:tr></w:tbl>')
        path = self.dir / "terms.docx"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("word/document.xml", f"<w:document {w}><w:body>{body}</w:body></w:document>")
            z.writestr("word/comments.xml", f'<w:comments {w}><w:comment w:author="Ana Thorne"><w:p>{t("Is this final?")}</w:p></w:comment></w:comments>')
        self.assertEqual(localfiles.extract(path, "docx"),
                         "# R&D Headcount\nTerm\t12 months\nthen yearly\n- Supplier: Acorn\nKept\n| Users | 810 named |\n\nComments in the file:\n- Ana Thorne: Is this final?")

    def test_a_deck_keeps_its_tables_charts_and_notes(self):
        """The figures of a chart and what the speaker notes say were not read at all."""
        from pptx import Presentation
        from pptx.chart.data import CategoryChartData
        from pptx.enum.chart import XL_CHART_TYPE
        from pptx.util import Inches
        prs = Presentation()
        s = prs.slides.add_slide(prs.slide_layouts[5])
        s.shapes.title.text = "Growth & margin"
        s.notes_slide.notes_text_frame.text = "Say why Q3 dipped"
        tb = s.shapes.add_table(1, 2, Inches(1), Inches(2), Inches(4), Inches(1)).table
        tb.cell(0, 0).text, tb.cell(0, 1).text = "ARR", "$15M"
        d = CategoryChartData()
        d.categories = ["Q1", "Q2"]
        d.add_series("Users", (810, 0.30700000000000005))
        s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(3), Inches(4), Inches(3), d)
        prs.slides.add_slide(prs.slide_layouts[5]).shapes.title.text = "Next"
        path = self.dir / "deck.pptx"
        prs.save(path)
        text = localfiles.extract(path, "pptx")
        self.assertTrue(text.startswith("--- slide 1 ---\nGrowth & margin\n| ARR | $15M |\n"), text)
        self.assertIn("|  | Q1 | Q2 |\n| Users | 810 | 0.307 |", text)
        self.assertIn("Notes: Say why Q3 dipped", text)
        self.assertTrue(text.endswith("--- slide 2 ---\nNext"), text)

    def test_word_and_powerpoint_files_stored_as_one_line_are_read_again(self):
        path = self.dir / "gone.docx"
        self.item(5, kind="doc", source="local", subject=path.name, text="R&amp;D plan", ext=f"file:{path}")   # the original is gone
        self.item(6, kind="doc", source="local", subject="new.docx", text="# R&D\nplan", ext="file:/x/new.docx")   # read as it is now
        self.con.commit()
        self.assertEqual(filetext.repair(self.con, log=lambda *a: None), 1)
        self.assertEqual([r[0] for r in self.con.execute("SELECT text FROM items WHERE id IN (5, 6) ORDER BY id")], ["R&D plan", "# R&D\nplan"])
        self.assertEqual(filetext.repair(self.con, log=lambda *a: None), 0)

    def test_a_file_that_says_no_more_than_before_keeps_its_card(self):
        """24 Dec 2026: reading 248 files again set off 31 model runs, for files that had only got their line breaks back."""
        from assist import doccards
        book = self.workbook()
        self.item(5, kind="doc", source="local", subject=book.name, text="Customer Users Acorn Foods", ext=f"file:{book}")
        self.item(6, kind="doc", source="local", subject="plan.docx", text="R&amp;D plan for the year", ext="file:/x/plan.docx")
        old = {r["id"]: doccards._hash(r["text"]) for r in self.con.execute("SELECT id, text FROM items WHERE id IN (5, 6)")}
        self.con.executemany("INSERT INTO doc_cards (doc_id, title, summary, text_hash, created_at) VALUES (?, 'x', 'x', ?, '2026-12-01')", [(f"lf-{i}", h) for i, h in old.items()])
        self.con.commit()
        with mock.patch("assist.chat_tools.allowed_path", side_effect=lambda x, *a: Path(x)):
            self.assertEqual(filetext.repair(self.con, log=lambda *a: None), 2)
        now = {r["id"]: doccards._hash(r["text"]) for r in self.con.execute("SELECT id, text FROM items WHERE id IN (5, 6)")}
        card = {r["doc_id"]: r["text_hash"] for r in self.con.execute("SELECT doc_id, text_hash FROM doc_cards")}
        self.assertEqual(card["lf-6"], now[6])       # the same words: the card stands
        self.assertNotEqual(card["lf-5"], now[5])    # figures it never had: a new card

    def test_short_text_is_left_as_it_is(self):
        self.assertIsNone(filetext.whole(self.con, "lf-5", "note.md", "a short note"))

    def test_a_damaged_file_reads_as_nothing(self):
        self.assertIsNone(filetext.of_bytes(b"not a workbook", "xlsx"))


class Files(Base):
    def test_the_newest_with_all_the_words_first(self):
        self.item(1, kind="doc", source="local", subject="Usage report October.xlsx", days=30, thread="Downloads")
        self.item(2, kind="doc", source="local", subject="Usage report December.xlsx", days=2, thread="Downloads")
        self.item(3, kind="doc", source="local", subject="Report.docx", days=1, thread="Downloads")
        out = lookup.Desk(self.con).files("usage report").splitlines()
        self.assertIn("December", out[0])
        self.assertIn("October", out[1])


class Transcript(Base):
    def test_words_said_open_the_meeting_at_that_moment(self):
        self.con.execute("INSERT INTO meetings(id, title, starts_at) VALUES (7, 'Pricing', ?)", (ago(3),))
        t = {"turns": [{"t": 65, "me": False, "speaker": "Ana Thorne", "lines": ["We could go to forty", "if they sign this month."]}], "other_label": "Others"}
        with mock.patch("assist.transcripts.load", return_value=t):
            d = lookup.Desk(self.con)
            d.read("m-7")
            got = d.cite("m-7", "go to forty if they sign")
        self.assertEqual((got["who"], got["at"], got["url"]), ("Ana Thorne", "1:05", "/meetings/m-7?t=65"))


class Passages(unittest.TestCase):
    def test_a_list_of_addresses_is_no_answer_and_links_lose_their_targets(self):
        self.assertEqual(lookup._passage("To: Ana Thorne <ana@example.com>; Leo Ash <leo@example.com>; Mia Berg <mia@example.com>; Tom <tom@example.com>\nSubject: Price list"), "")
        self.assertEqual(lookup._passage("The price is 40, see the list<https://example.sharepoint.com/:x:/s/T/Eabc?e=1> for the rest."), "The price is 40, see the list for the rest.")
        kept = lookup._passage("Ana <ana@example.com>, Leo <leo@example.com> and Mia <mia@example.com> agreed on Tuesday that the pilot stays free until the end of "
                               "June and that Leo sends the order form to the customer before the first of the month")
        self.assertIn("stays free until the end of June", kept)       # names beside words that say something


class Behind(Base):
    def test_an_open_item_opens_where_it_was_said(self):
        self.mail(1, "Can you send it?")
        self.item(2, kind="note", source="granola", subject="Weekly"), self.item(3, kind="chat", source="teams")
        self.con.execute("INSERT INTO meetings(id, title, starts_at, note_item_id) VALUES (9, 'Weekly', ?, 2)", (ago(1),))
        self.con.execute("INSERT INTO fact_sources(fact_type, fact_id, item_id, label) VALUES ('commitment', 5, 2, 'x')")
        d = lookup.Desk(self.con)
        self.assertEqual(d._source("mail", 1), "/inbox?open=1")
        self.assertEqual(d._source("chat", 3), "/messages?open=3")
        self.assertEqual(d._source("commitment", 5), "/meetings/m-9")
        self.assertEqual((d._source("commitment", 6), d._source("mail", 99)), ("", ""))   # nothing behind it: no address

    def test_what_others_say_about_someone(self):
        self.con.execute("INSERT INTO people(id, name, is_me) VALUES (4, 'Leo Ash', 0)")
        self.mail(1, "Leo Ash has moved to the Lyon office, please use the new number."), self.mail(2, "Leo is a lion's name.")
        self.mail(3, "I am Leo Ash and this is my own email."), self.mail(4, "Leo Ash again", retention="people")
        self.con.execute("INSERT INTO mentions(ref_type, ref_id, entity_type, entity_id, confidence, role) VALUES ('item', 3, 'person', 4, 1.0, 'from')")
        out = lookup.Desk(self.con)._mentions({"id": 4, "name": "Leo Ash"}, "")
        self.assertEqual(len(out), 1)                       # not the lion, not his own mail, not the private one
        self.assertIn("Lyon office", out[0])


if __name__ == "__main__":
    unittest.main()
