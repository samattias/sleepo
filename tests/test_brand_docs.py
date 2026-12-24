"""Branded Word, PowerPoint and Excel files from Ask SleePO (assist/brand_docs.py; Sam, 22 Dec 2026): the Markdown read
right, numbers and formulas kept as numbers and formulas, formulas from mail that could reach outside refused, values
written so previews show totals, a deck built on a template's own cover, divider and closing slides, and ask-make
routing. No test reads the user's org pack or brand files.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import os
import re
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from assist import brand_docs as bd, chat_tools, claude_open

BRAND = {"colors": {"primary": "#0700C8", "text": "#1C242F"}, "fonts": {"document": "Mulish", "deck": "Tenorite", "sheet": "Mulish"}}


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text):
        p = self.dir / name
        p.write_text(text)
        return p


class Reading(unittest.TestCase):
    def test_front_matter_and_blocks(self):
        meta, body = bd.front("---\ntitle: Budget\nconfidential: Leadership only\n---\n\n## Summary\n\nText.\n")
        self.assertEqual(meta, {"title": "Budget", "confidential": "Leadership only"})
        kinds = [b[0] for b in bd.blocks("## A\n\npara\n\n- one\n  - two\n1. three\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n> quote\n\nNotes: say this\n")]
        self.assertEqual(kinds, ["h", "p", "ul", "table", "quote", "notes"])
        items = bd.blocks("1. first\n  - sub\n2. second\n")[0][1]
        self.assertEqual([(d, n) for d, _, n in items], [(0, True), (1, False), (0, True)])   # each item keeps its own marker

    def test_links_only_to_the_web_or_mail(self):
        self.assertEqual(bd.runs("[x](https://a.com)")[0][1], {"url": "https://a.com"})
        self.assertEqual(bd.runs("[x](file:///etc/passwd)")[0][1], {})

    def test_brand_from_the_pack(self):
        self.assertIsNone(bd.brand({}))
        b = bd.brand({**BRAND, "deck_template": "/nowhere/master.pptx", "logo": "/nowhere/logo.png"})
        self.assertEqual(b["colors"]["primary"], "#0700C8")
        self.assertEqual(b["colors"]["band"], bd.NEUTRAL["colors"]["band"])                    # defaults fill the rest
        self.assertIsNone(b["deck_template"])                                                    # a missing file is not used
        self.assertIsNone(b["logo"])


class Cells(unittest.TestCase):
    def test_numbers_as_a_person_writes_them(self):
        self.assertEqual(bd.cell_value("$1,200"), (1200.0, "usd"))
        self.assertEqual(bd.cell_value("($450)"), (-450.0, "usd"))
        self.assertEqual(bd.cell_value("30.7%")[1], "pct")
        self.assertAlmostEqual(bd.cell_value("30.7%")[0], 0.307)
        self.assertEqual(bd.cell_value("1,200"), (1200, "int"))
        self.assertEqual(bd.cell_value("2027"), (2027, None))                                    # a year, not 2,027
        self.assertEqual(bd.cell_value("007"), ("007", None))                                    # a code keeps its zeros
        self.assertEqual(bd.cell_value("Core"), ("Core", None))

    def test_only_safe_formulas_stay_formulas(self):
        self.assertEqual(bd.cell_value("=SUM(B2:B4)"), ("=SUM(B2:B4)", None))
        self.assertEqual(bd.cell_value("=IF(B2>0,\"Yes\",\"No\")")[1], None)
        for bad in ('=WEBSERVICE("http://x.io/?"&A1)', "=HYPERLINK(\"http://x\")", "='[other.xlsx]S'!A1",
                    "=SUM('C:\\x\\[a.xlsx]S'!A1)", '=IMPORTDATA("x")'):
            v, fmt = bd.cell_value(bad)
            self.assertEqual(fmt, "text", bad)
            self.assertTrue(v.startswith("'="), bad)

    def test_references_move_below_the_title(self):
        self.assertEqual(bd.shift_refs("=C2/D2", "S", {"S": 3}), "=C5/D5")
        self.assertEqual(bd.shift_refs("=SUM($B$2:B3)", "S", {"S": 2}), "=SUM($B$4:B5)")
        self.assertEqual(bd.shift_refs('=IF(A2>0,"B2 is fine",A3)', "S", {"S": 1}), '=IF(A3>0,"B2 is fine",A4)')
        self.assertEqual(bd.shift_refs("='By stream'!C4+Other!A1", "Check", {"By stream": 3, "Check": 0}), "='By stream'!C7+Other!A1")
        self.assertEqual(bd.shift_refs("=ROUND(A2,0)+LOG10(4)", "S", {"S": 2}), "=ROUND(A4,0)+LOG10(4)")


class Workbook(Tmp):
    def test_branded_workbook_with_values(self):
        src = self.write("b.json", '{"title": "Budget", "sheets": [{"name": "By stream", "title": "Cost", "note": "USD",'
                         ' "rows": [["Stream", "2026", "Share"], ["Core", "$2,100,000", "=B2/B4"], ["PLT", "$900,000", "=B3/B4"],'
                         ' ["Total", "=SUM(B2:B3)", "=SUM(C2:C3)"], ["Odd", "=1/0", "=IFERROR(1/0,\\"n/a\\")"]]},'
                         ' {"name": "Check", "rows": [["Item", "Value"], ["Total", "=\'By stream\'!B4"], ["OK", "=IF(B2>0,\\"Yes\\",\\"No\\")"]]}]}')
        out = bd.make_xlsx(src, self.dir / "b.xlsx", bd.brand(BRAND))
        from openpyxl import load_workbook
        ws = load_workbook(out)["By stream"]
        self.assertEqual(ws["A1"].value, "Cost")
        self.assertEqual(ws["B5"].value, 2100000)                                                # heading row 4, data from 5
        self.assertEqual(ws["B7"].value, "=SUM(B5:B6)")                                          # moved below the title
        self.assertEqual(ws["B5"].number_format, bd.NUMBER_FORMATS["usd"])
        self.assertEqual(ws["B7"].number_format, bd.NUMBER_FORMATS["usd"])                       # a total of dollars is dollars
        self.assertEqual(ws["A4"].fill.fgColor.rgb[-6:], "0700C8")
        self.assertEqual(ws.freeze_panes, "A5")
        values = load_workbook(out, data_only=True)
        self.assertEqual(values["By stream"]["B7"].value, 3000000)                              # previews show the total
        self.assertAlmostEqual(values["By stream"]["C5"].value, 0.7)
        self.assertEqual(values["By stream"]["B8"].value, "#DIV/0!")
        self.assertEqual(values["By stream"]["C8"].value, "n/a")
        self.assertEqual(values["Check"]["B2"].value, 3000000)
        self.assertEqual(values["Check"]["B3"].value, "Yes")
        self.assertIn(b"fullCalcOnLoad", zipfile.ZipFile(out).read("xl/workbook.xml"))           # Excel works it out again

    def test_a_refused_formula_is_text(self):
        src = self.write("r.csv", 'Name,Value\nx,"=WEBSERVICE(""http://e.com"")"\n')
        out = bd.make_xlsx(src, self.dir / "r.xlsx", None)
        from openpyxl import load_workbook
        c = load_workbook(out).active["B2"]
        self.assertEqual(c.data_type, "s")
        self.assertTrue(c.value.startswith("=WEBSERVICE"))
        self.assertNotIn(b"<f>", zipfile.ZipFile(out).read("xl/worksheets/sheet1.xml"))


class Word(Tmp):
    MD = ("---\ntitle: 2027 R&D budget\nsubtitle: Response\nconfidential: Leadership only\n---\n\n## Summary\n\n"
          "Total is **$3.95M**, [FILL: headroom] left.\n\n| Stream | Cost |\n|---|---|\n| Core | $1,700,000 |\n| Total | $1,700,000 |\n\n"
          "1. Stop\n  - fixes only\n2. Keep\n\n> A call-out\n")

    def test_branded_document(self):
        from docx import Document
        out = bd.make_docx(self.write("m.md", self.MD), self.dir / "m.docx", bd.brand(BRAND))
        d = Document(out)
        texts = [p.text for p in d.paragraphs]
        self.assertEqual(texts[0], "2027 R&D budget")
        self.assertIn("Confidential: Leadership only", texts[1])
        h = next(p for p in d.paragraphs if p.text == "Summary")
        self.assertEqual(str(d.styles[h.style.name].font.color.rgb), "0700C8")
        fill = next(r for p in d.paragraphs for r in p.runs if r.text.startswith("[FILL"))
        self.assertIsNotNone(fill.font.highlight_color)                                          # a gap stands out
        t = d.tables[0]
        self.assertEqual(t.cell(2, 0).text, "Total")
        self.assertIn("PAGE", d.sections[0].footer._element.xml)
        styles = [p.style.name for p in d.paragraphs if p.text in ("Stop", "fixes only", "Keep")]
        self.assertEqual(styles, ["List Number", "List Bullet 2", "List Number"])
        xml = zipfile.ZipFile(out).read("word/document.xml").decode()
        for ppr in re.findall(r"<w:pPr>(.*?)</w:pPr>", xml, re.S):                               # Word's order, or it ignores them
            tags = re.findall(r"<w:(\w+)", ppr)
            known = [t for t in tags if t in bd.ORDER["pPr"]]
            self.assertEqual(known, sorted(known, key=bd.ORDER["pPr"].index), ppr[:200])
        self.assertIn(b'w:name="Mulish"', zipfile.ZipFile(out).read("word/fontTable.xml"))       # falls back to a sans serif

    def test_without_a_brand_it_is_neutral(self):
        from docx import Document
        out = bd.make_docx(self.write("n.md", "# Plain\n\ntext\n"), self.dir / "n.docx", None)
        d = Document(out)
        self.assertEqual(d.paragraphs[0].text, "Plain")
        self.assertFalse(d.sections[0].header._element.xpath(".//w:drawing"))                   # no logo


class Deck(Tmp):
    MD = ("---\ntitle: 2027 budget\nsubtitle: For the CEO\n---\n\n# Where it goes\n\n## Cost by stream\n\n"
          "| Stream | Cost |\n|---|---|\n| Core | $1.7M |\n\nNotes: walk through it\n\n## What we keep\n\n- Stop mining\n  - fixes only\n- Hire two\n")

    def template(self):
        from pptx import Presentation
        prs = Presentation()
        for i, words in ((0, ("Cover title", "Cover subtitle")), (2, ("Divider title", "Divider sub")), (0, ("Thank you", ""))):
            s = prs.slides.add_slide(prs.slide_layouts[i])
            for ph, w in zip(s.placeholders, words):
                ph.text_frame.text = w
        path = self.dir / "master.pptx"
        prs.save(path)
        return path

    def test_plan(self):
        meta, plan = bd.deck_plan(self.MD)
        self.assertEqual([s["kind"] for s in plan], ["cover", "divider", "content", "content", "closing"])
        self.assertEqual(plan[2]["notes"], ["walk through it"])

    def test_one_slide_for_someone_elses_deck(self):
        """24 Dec 2026: "the slide for Milo's deck" came back as three, a cover and a thank-you around it."""
        plan = bd.deck_plan("---\ntitle: T\ncover: none\n---\n\n## Only this\n\n- a\n")[1]
        self.assertEqual([s["kind"] for s in plan], ["content"])
        self.assertEqual([s["kind"] for s in bd.deck_plan("---\ntitle: T\nclosing: none\n---\n\n## One\n\n- a\n")[1]], ["cover", "content"])

    def test_deck_on_a_template(self):
        from pptx import Presentation
        b = bd.brand({**BRAND, "deck_template": str(self.template()), "deck_slides": {"cover": 1, "divider": 2, "closing": 3}})
        out = bd.make_pptx(self.write("d.md", self.MD), self.dir / "d.pptx", b)
        prs = Presentation(out)
        texts = [" | ".join(sh.text_frame.text for sh in s.shapes if sh.has_text_frame) for s in prs.slides]
        self.assertEqual(len(prs.slides), 5)                                                     # the samples are gone
        self.assertIn("2027 budget", texts[0])
        self.assertIn("For the CEO", texts[0])
        self.assertIn("Where it goes", texts[1])
        self.assertIn("What we keep", texts[3])
        self.assertIn("Thank you", texts[4])
        self.assertFalse(any("Cover title" in t or "Divider title" in t for t in texts))
        table = next(sh for sh in prs.slides[2].shapes if sh.has_table).table
        self.assertEqual(table.cell(1, 1).text, "$1.7M")
        self.assertEqual(prs.slides[2].notes_slide.notes_text_frame.text, "walk through it")
        z = zipfile.ZipFile(out)
        self.assertIn(b"<p:notesMasterIdLst>", z.read("ppt/presentation.xml"))                  # or Quick Look never finishes
        listed = len(re.findall(rb"<p:sldId ", z.read("ppt/presentation.xml")))
        parts = [n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
        self.assertEqual(listed, len(parts))                                                     # no orphan slides

    def test_without_a_template(self):
        from pptx import Presentation
        out = bd.make_pptx(self.write("d.md", self.MD), self.dir / "d.pptx", None)
        prs = Presentation(out)
        self.assertEqual(len(prs.slides), 4)                                                     # no closing slide to copy
        self.assertAlmostEqual(prs.slide_width / 914400, 13.333, places=2)


class AskMake(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        space = Path(self.tmp.name).resolve() / "SleePO Workspace"
        self.ws = space / "2026-12-22 chat budget"
        self.ws.mkdir(parents=True)
        self.saved = claude_open.WORKSPACE, os.environ.get("ASSIST_CHAT_WORKSPACE")
        claude_open.WORKSPACE = space
        os.environ["ASSIST_CHAT_WORKSPACE"] = str(self.ws)
        self.p = mock.patch("assist.brand_docs.brand", return_value=bd.brand(BRAND))
        self.brand = self.p.start()

    def tearDown(self):
        self.p.stop()
        claude_open.WORKSPACE, env = self.saved
        if env is None:
            os.environ.pop("ASSIST_CHAT_WORKSPACE", None)
        else:
            os.environ["ASSIST_CHAT_WORKSPACE"] = env
        self.tmp.cleanup()

    def test_each_format(self):
        (self.ws / "m.md").write_text("---\ntitle: T\n---\n\n## A\n\n- b\n")
        (self.ws / "b.json").write_text('{"sheets": [{"name": "S", "rows": [["a", "b"], ["x", "$1"]]}]}')
        for src, fmt in (("m.md", "docx"), ("m.md", "pptx"), ("b.json", "xlsx")):
            out = chat_tools.ask_make(src, fmt)
            self.assertIn("Made", out)
            self.assertIn("in the brand", out)
            self.assertTrue((self.ws / Path(src).with_suffix("." + fmt).name).exists())
        self.assertIn("plain", chat_tools.ask_make("m.md", "docx", plain=True))
        self.assertIn(".md file", chat_tools.ask_make("b.json", "pptx"))

    def test_a_broken_source_says_why(self):
        (self.ws / "bad.json").write_text("{not json")
        self.assertIn("Could not make bad.xlsx", chat_tools.ask_make("bad.json", "xlsx"))


if __name__ == "__main__":
    unittest.main()
