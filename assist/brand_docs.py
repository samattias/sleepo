"""Branded Word, PowerPoint and Excel files from Ask SleePO (Sam, 22 Dec 2026: "I want the chat/assistant to create branded
documents as I do in Claude desktop ... for example for the attachment in my budget response").

The chat writes the content in its workspace (Markdown for a document or a deck, CSV or JSON for a workbook) and runs
`ask-make`; this code applies the organisation's brand from the org pack's `brand` section (assist/org.py): colours, fonts,
the slide master and the logo. The chat never runs code of its own, so a document can be as branded as one made in Claude
Desktop without giving a conversation that reads untrusted mail a way to run programs.

Markdown understood (documents and decks):
  a front matter block at the top:  ---  title: …  subtitle: …  from: …  to: …  date: …  confidential: …  ---
  # / ## / ### headings, paragraphs, - and 1. lists (two spaces per level), | tables |, > callouts, ---, **bold**,
  *italic*, `code`, [links](https://…), a line "\\pagebreak" (documents).
Decks: the front matter makes the cover; "# Part" a divider; "## Slide title" a slide with its text, list or table;
  "Notes: …" lines become speaker notes; the template's closing slide ends the deck (front matter `closing: none` drops it, `cover: none` the cover and it).
Workbooks: a .csv/.tsv (first row = headings) or a .json {"title", "sheets": [{"name", "title", "note", "rows", "formats"}]}.
  Cells like "$1,200", "1,200", "30.7%" become numbers with their format; "=SUM(B2:B4)" stays a formula, but only with
  functions from FORMULAS and references inside the workbook (a formula written from mail could otherwise send data out
  when the file is opened: =WEBSERVICE, external links). Rows whose first cell starts with "Total" are totals.
Without a brand in the org pack, files come out clean and neutral.
"""
import copy
import csv
import io
import json
import os
import re
from pathlib import Path

NEUTRAL = {"colors": {"primary": "#1F3A93", "text": "#1C1C1C", "muted": "#5F6670", "accents": ["#2BB3C0", "#7AC74F", "#8E5BC9"],
                      "rule": "#D0D4DA", "band": "#F5F6F8", "callout": "#EEF0F3", "dark": "#1C1C1C", "on_primary": "#FFFFFF"},
           "fonts": {"document": "Calibri", "deck": "Calibri", "sheet": "Calibri"}, "page": "A4"}
FORMULAS = {"SUM", "SUMIF", "SUMIFS", "SUMPRODUCT", "AVERAGE", "AVERAGEIF", "AVERAGEIFS", "MIN", "MAX", "MEDIAN", "COUNT", "COUNTA",
            "COUNTIF", "COUNTIFS", "ROUND", "ROUNDUP", "ROUNDDOWN", "ABS", "IF", "IFERROR", "IFS", "AND", "OR", "NOT", "PRODUCT",
            "INDEX", "MATCH", "VLOOKUP", "HLOOKUP", "XLOOKUP", "MOD", "INT", "CEILING", "FLOOR", "TEXT", "YEAR", "MONTH", "DATE",
            "EOMONTH", "EDATE", "NETWORKDAYS", "TODAY", "LEN", "LEFT", "RIGHT", "MID", "CONCAT", "CONCATENATE", "TEXTJOIN",
            "UPPER", "LOWER", "TRIM", "MAXIFS", "MINIFS", "PERCENTILE", "STDEV", "LARGE", "SMALL", "RANK", "SIGN", "SQRT", "POWER"}
NUMBER_FORMATS = {"usd": '"$"#,##0;-"$"#,##0', "eur": '"€"#,##0;-"€"#,##0', "gbp": '"£"#,##0;-"£"#,##0', "int": "#,##0",
                  "dec": "#,##0.00", "pct": "0.0%", "text": "@", "date": "d mmm yyyy"}


# ------------------------------------------------------------------------------------------------ the brand
def brand(pack=None):
    """The org pack's brand with defaults filled in and paths expanded; template and logo are None when their file is
    missing. None when the org pack sets no brand (files are then neutral)."""
    if pack is None:
        from . import org
        pack = org.section("brand") or {}
    if not pack:
        return None
    b = {"colors": {**NEUTRAL["colors"], **(pack.get("colors") or {})}, "fonts": {**NEUTRAL["fonts"], **(pack.get("fonts") or {})},
         "page": pack.get("page") or "A4", "deck_slides": pack.get("deck_slides") or {}, "footer": pack.get("footer") or ""}
    for k in ("deck_template", "logo", "logo_dark"):
        p = Path(os.path.expanduser(pack.get(k) or "")) if pack.get(k) else None
        b[k] = p if p and p.is_file() else None
    return b


def _neutral():
    return {**NEUTRAL, "deck_slides": {}, "footer": "", "deck_template": None, "logo": None, "logo_dark": None}


def _rgb(hexcode):
    h = (hexcode or "#000000").lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


# ------------------------------------------------------------------------------------------------ reading the Markdown
def front(md):
    """(meta, body): the front matter block at the top, as lower-case keys."""
    md = md.lstrip("﻿")
    m = re.match(r"\s*---\s*\n(.*?)\n---\s*\n", md, re.S)
    if not m:
        return {}, md
    meta = {}
    for line in m.group(1).splitlines():
        k, sep, v = line.partition(":")
        if sep and re.fullmatch(r"[A-Za-z_ -]{1,30}", k.strip()):
            meta[k.strip().lower().replace(" ", "_")] = v.strip().strip('"').strip("'")
    return meta, md[m.end():]


LIST = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")


def blocks(md):
    """The body as blocks: (h, level, text) · (p, text) · (ul|ol, [(depth, text, numbered)]) · (table, rows) · (quote, text) · (hr,) ·
    (pagebreak,) · (notes, text)."""
    out, lines, i = [], md.splitlines(), 0
    while i < len(lines):
        raw = lines[i].rstrip()
        line = raw.strip()
        if not line:
            i += 1
            continue
        h = re.match(r"(#{1,6})\s+(.*)", line)
        if h:
            out.append(("h", len(h.group(1)), h.group(2).strip().rstrip("#").strip()))
            i += 1
        elif line in ("\\pagebreak", "<!-- pagebreak -->", "\\newpage"):
            out.append(("pagebreak",))
            i += 1
        elif re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", line):
            out.append(("hr",))
            i += 1
        elif re.match(r"(?i)notes?:\s*", line):
            text = [re.sub(r"(?i)^notes?:\s*", "", line)]
            i += 1
            while i < len(lines) and lines[i].strip() and not re.match(r"(#{1,6}\s|\||>|[-*+]\s|\d+[.)]\s)", lines[i].strip()):
                text.append(lines[i].strip())
                i += 1
            out.append(("notes", " ".join(text)))
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                    rows.append(cells)
                i += 1
            if rows:
                n = max(len(r) for r in rows)
                out.append(("table", [r + [""] * (n - len(r)) for r in rows]))
        elif line.startswith(">"):
            text = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                text.append(lines[i].strip().lstrip(">").strip())
                i += 1
            out.append(("quote", " ".join(t for t in text if t)))
        elif LIST.match(raw):
            kind = "ol" if re.match(r"\s*\d", raw) else "ul"
            items = []
            while i < len(lines) and LIST.match(lines[i].rstrip()):
                m = LIST.match(lines[i].rstrip())
                items.append((min(len(m.group(1).expandtabs(2)) // 2, 3), m.group(3).strip(), m.group(2)[0].isdigit()))
                i += 1
            out.append((kind, items))
        else:
            para = []
            while i < len(lines) and lines[i].strip() and not re.match(r"(#{1,6}\s|\||>|---+$|(?i:notes?:))", lines[i].strip()) \
                    and not LIST.match(lines[i].rstrip()):
                para.append(lines[i].strip())
                i += 1
            out.append(("p", " ".join(para)))
    return out


INLINE = re.compile(r"(\*\*(?P<b>.+?)\*\*|(?<![*\w])\*(?!\s)(?P<i>.+?)(?<!\s)\*(?![*\w])|`(?P<c>[^`]+)`|\[(?P<lt>[^\]]+)\]\((?P<lu>[^)\s]+)\))")


def runs(text):
    """[(text, {b, i, code, url})] for **bold**, *italic*, `code` and [links](url); only http, https and mailto links."""
    out, pos = [], 0
    for m in INLINE.finditer(text or ""):
        if m.start() > pos:
            out.append((text[pos:m.start()], {}))
        if m.group("b") is not None:
            out.append((m.group("b"), {"b": True}))
        elif m.group("i") is not None:
            out.append((m.group("i"), {"i": True}))
        elif m.group("c") is not None:
            out.append((m.group("c"), {"code": True}))
        else:
            url = m.group("lu")
            out.append((m.group("lt"), {"url": url} if re.match(r"(?i)(https?://|mailto:)", url) else {}))
        pos = m.end()
    if pos < len(text or ""):
        out.append((text[pos:], {}))
    return out


def plain(text):
    return "".join(t for t, _ in runs(text))


NUMERIC = re.compile(r"^[−\-+(]?\s?[$€£]?\s?[−\-]?[\d][\d,.\s]*[KkMmBb%x×]?\)?$|^[−\-–]$|^n/?a$", re.I)


def _numeric_cols(rows):
    """Columns whose body cells are mostly numbers (right-aligned)."""
    body = rows[1:]
    cols = []
    for c in range(len(rows[0]) if rows else 0):
        vals = [plain(r[c]) for r in body if c < len(r) and plain(r[c]).strip()]
        cols.append(bool(vals) and sum(bool(NUMERIC.match(v.strip())) for v in vals) >= max(1, len(vals) * 0.6))
    return cols


def _is_total(row):
    return bool(row) and plain(row[0]).strip().lower().startswith(("total", "grand total", "net "))


# ------------------------------------------------------------------------------------------------ Word
def make_docx(src, out, b=None):
    """A Word document from Markdown in the brand: the logo and title in the header, the company and page numbers in the
    footer, a title block from the front matter, headings in the brand colour, tables with a brand header row."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
    from docx.shared import Cm, Mm, Pt, RGBColor
    b = b or _neutral()
    col, font = b["colors"], b["fonts"]["document"]
    meta, body = front(Path(src).read_text(errors="ignore"))
    doc = Document()
    sec = doc.sections[0]
    if str(b.get("page", "A4")).lower() == "letter":
        sec.page_width, sec.page_height = Mm(215.9), Mm(279.4)
    else:
        sec.page_width, sec.page_height = Mm(210), Mm(297)
    sec.left_margin = sec.right_margin = Cm(2.2)
    sec.top_margin, sec.bottom_margin = Cm(2.4), Cm(2.2)
    sec.header_distance = sec.footer_distance = Cm(1.0)

    def style(name, size, color, bold=False, before=0, after=6, italic=False):
        s = doc.styles[name]
        s.font.name, s.font.size, s.font.bold, s.font.italic = font, Pt(size), bold, italic
        s.font.color.rgb = RGBColor(*_rgb(color))
        _font_all(s.element, font)
        pf = s.paragraph_format
        pf.space_before, pf.space_after = Pt(before), Pt(after)
        return s
    normal = style("Normal", 10.5, col["text"])
    normal.paragraph_format.line_spacing = 1.15
    style("Title", 24, col["primary"], bold=True, after=4)
    _no_border(doc.styles["Title"].element)
    style("Subtitle", 10.5, col["muted"], after=2)
    style("Heading 1", 15, col["primary"], bold=True, before=16, after=6)
    style("Heading 2", 12.5, col["primary"], bold=True, before=12, after=4)
    style("Heading 3", 11, col["text"], bold=True, before=10, after=3)
    for n in ("List Bullet", "List Bullet 2", "List Bullet 3", "List Number", "List Number 2", "List Number 3"):
        style(n, 10.5, col["text"], after=3)

    title = meta.get("title") or next((plain(x[2]) for x in blocks(body) if x[0] == "h" and x[1] == 1), "") or Path(src).stem
    conf = meta.get("confidential") or meta.get("classification") or ""
    _font_fallback(doc, font)
    # header: the logo on the right; footer: company, confidentiality and page x of y on the right. One aligned line each
    # (no tab stops: previews such as Quick Look ignore them)
    hp = sec.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    if b.get("logo"):
        hp.add_run().add_picture(str(b["logo"]), height=Cm(0.55))
    else:
        _fmt(hp.add_run(plain(title)[:90]), font, 8, col["muted"])
    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    left = " · ".join(x for x in (b.get("footer") or _company(), ("Confidential: " + conf) if conf and not conf.lower().startswith("confidential") else conf) if x)
    _fmt(fp.add_run((left + "  ·  " if left else "") + "Page "), font, 8, col["muted"])
    _field(fp, "PAGE", font, col["muted"])
    _fmt(fp.add_run(" of "), font, 8, col["muted"])
    _field(fp, "NUMPAGES", font, col["muted"])

    # the title block
    first = blocks(body)
    if meta.get("title") or not (first and first[0][0] == "h" and first[0][1] == 1):
        doc.add_paragraph(plain(title), style="Title")
    else:
        doc.add_paragraph(plain(first.pop(0)[2]), style="Title")
    line = " | ".join(x for x in (meta.get("subtitle"), " to ".join(y for y in (("From " + meta["from"]) if meta.get("from") else "", meta.get("to", "")) if y),
                                   meta.get("date"), ("Confidential: " + conf) if conf and not conf.lower().startswith("confidential") else conf) if x)
    if line:
        doc.add_paragraph(line, style="Subtitle")
    rule = doc.add_paragraph()
    rule.paragraph_format.space_after = Pt(10)
    _border(rule, "bottom", (col.get("accents") or [col["primary"]])[0], 12)

    for blk in first:
        k = blk[0]
        if k == "h":
            p = doc.add_paragraph(style=f"Heading {min(blk[1], 3)}")
            _add_runs(p, blk[2], font, None)
        elif k == "p":
            _add_runs(doc.add_paragraph(), blk[1], font, col["primary"])
        elif k in ("ul", "ol"):
            num = None
            for depth, text, numbered in blk[1]:
                name = ("List Number" if numbered else "List Bullet") + ("" if depth == 0 else f" {min(depth + 1, 3)}")
                p = doc.add_paragraph(style=name)
                p.paragraph_format.left_indent = Cm(0.63 * (depth + 1))
                p.paragraph_format.first_line_indent = Cm(-0.63)
                if numbered and depth == 0:
                    num = _restart(doc, p, num)
                _add_runs(p, text, font, col["primary"])
        elif k == "table":
            _docx_table(doc, blk[1], b)
        elif k == "quote":
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.3)
            p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(6), Pt(8)
            _shade(p._p.get_or_add_pPr(), col["callout"])
            _border(p, "left", col["primary"], 18)
            _add_runs(p, blk[1], font, col["primary"])
        elif k == "hr":
            _border(doc.add_paragraph(), "bottom", col["rule"], 6)
        elif k == "pagebreak":
            doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        elif k == "notes":
            _add_runs(doc.add_paragraph(), blk[1], font, col["primary"])
    doc.core_properties.title = plain(title)[:250]
    doc.core_properties.author = _author()
    doc.save(str(out))
    return out


def _company():
    try:
        from . import org
        return org.name() or ""
    except Exception:
        return ""


def _author():
    try:
        from .promptkit import USER
        n = USER.name
        return "" if n == "the user" else n
    except Exception:
        return ""


def _font_all(el, font):
    """Every script of a style or run in the font, so Word's theme fonts do not take over."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    rpr = el.find(qn("w:rPr"))
    if rpr is None:
        rpr = OxmlElement("w:rPr")
        el.append(rpr)
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.insert(0, rf)
    for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if rf.get(qn(a)) is not None:
            del rf.attrib[qn(a)]
    for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rf.set(qn(a), font)


def _font_fallback(doc, font):
    """Tell Word the font is a sans serif, so a machine without it substitutes a sans serif rather than Times."""
    from lxml import etree
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    try:
        part = doc.part.part_related_by(RT.FONT_TABLE)
        root = etree.fromstring(part.blob)
    except Exception:
        return
    w = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    if any(f.get(f"{{{w}}}name") == font for f in root.findall(f"{{{w}}}font")):
        return
    f = etree.SubElement(root, f"{{{w}}}font")
    f.set(f"{{{w}}}name", font)
    for tag, val in (("altName", "Arial"), ("family", "swiss"), ("pitch", "variable")):
        etree.SubElement(f, f"{{{w}}}{tag}").set(f"{{{w}}}val", val)
    part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def _no_border(style_el):
    from docx.oxml.ns import qn
    ppr = style_el.find(qn("w:pPr"))
    if ppr is not None:
        for bdr in ppr.findall(qn("w:pBdr")):
            ppr.remove(bdr)


def _fmt(run, font, size, color, bold=None, italic=None):
    from docx.shared import Pt, RGBColor
    run.font.name, run.font.size = font, Pt(size)
    run.font.color.rgb = RGBColor(*_rgb(color))
    if bold is not None:
        run.font.bold = bold
    if italic is not None:
        run.font.italic = italic
    _font_all(run._r, font)
    return run


FILL = re.compile(r"(\[FILL:[^\]]*\])")


def _add_runs(p, text, font, link_color, size=None, color=None, bold=None):
    from docx.enum.text import WD_COLOR_INDEX
    from docx.shared import Pt, RGBColor
    pieces = [(t2, f) for t, f in runs(text) for t2 in (FILL.split(t) if not f.get("url") else [t]) if t2]
    for t, f in pieces:
        if f.get("url"):
            _hyperlink(p, t, f["url"], font, link_color or "#0563C1", size)
            continue
        r = p.add_run(t)
        if FILL.fullmatch(t):   # a gap still to fill stands out until someone fills it
            r.font.highlight_color = WD_COLOR_INDEX.YELLOW
        if f.get("b") or bold:
            r.bold = True
        if f.get("i"):
            r.italic = True
        if f.get("code"):
            r.font.name = "Consolas"
        else:
            _font_all(r._r, font)
        if size:
            r.font.size = Pt(size)
        if color:
            r.font.color.rgb = RGBColor(*_rgb(color))


def _hyperlink(p, text, url, font, color, size=None):
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    rid = p.part.relate_to(url, RT.HYPERLINK, is_external=True)
    h = OxmlElement("w:hyperlink")
    h.set(qn("r:id"), rid)
    r = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    for tag, val in (("w:color", color.lstrip("#")), ("w:u", "single")):
        e = OxmlElement(tag)
        e.set(qn("w:val"), val)
        rpr.append(e)
    if size:
        e = OxmlElement("w:sz")
        e.set(qn("w:val"), str(int(size * 2)))
        rpr.append(e)
    r.append(rpr)
    t = OxmlElement("w:t")
    t.text = text
    t.set(qn("xml:space"), "preserve")
    r.append(t)
    h.append(r)
    p._p.append(h)
    _font_all(r, font)


def _field(p, code, font, color):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    for kind, text in (("begin", None), ("instr", f" {code} "), ("separate", None), ("text", "1"), ("end", None)):
        r = p.add_run()
        _fmt(r, font, 8, color)
        if kind == "instr":
            e = OxmlElement("w:instrText")
            e.set(qn("xml:space"), "preserve")
            e.text = text
        elif kind == "text":
            r.text = text
            continue
        else:
            e = OxmlElement("w:fldChar")
            e.set(qn("w:fldCharType"), kind)
        r._r.append(e)


# Word reads a property element only in the schema's order (an out-of-place one is ignored, or the file is "unreadable").
ORDER = {
    "pPr": ["pStyle", "keepNext", "keepLines", "pageBreakBefore", "framePr", "widowControl", "numPr", "suppressLineNumbers",
            "pBdr", "shd", "tabs", "suppressAutoHyphens", "kinsoku", "wordWrap", "overflowPunct", "topLinePunct", "autoSpaceDE",
            "autoSpaceDN", "bidi", "adjustRightInd", "snapToGrid", "spacing", "ind", "contextualSpacing", "mirrorIndents",
            "suppressOverlap", "jc", "textDirection", "textAlignment", "textboxTightWrap", "outlineLvl", "divId", "cnfStyle",
            "rPr", "sectPr", "pPrChange"],
    "tcPr": ["cnfStyle", "tcW", "gridSpan", "hMerge", "vMerge", "tcBorders", "shd", "noWrap", "tcMar", "textDirection",
             "tcFitText", "vAlign", "hideMark"],
    "tblPr": ["tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize", "tblStyleColBandSize", "tblW", "jc",
              "tblCellSpacing", "tblInd", "tblBorders", "shd", "tblLayout", "tblCellMar", "tblLook"],
    "trPr": ["cnfStyle", "divId", "gridBefore", "gridAfter", "wBefore", "wAfter", "cantSplit", "trHeight", "tblHeader",
             "tblCellSpacing", "jc", "hidden"],
}


def _put(pr, el):
    """Put `el` into a properties element in the schema's place, replacing one of the same name."""
    from docx.oxml.ns import qn
    kind = pr.tag.split("}")[-1]
    name = el.tag.split("}")[-1]
    order = ORDER[kind]
    old = pr.find(qn("w:" + name))
    if old is not None:
        old.addprevious(el)
        pr.remove(old)
        return el
    later = set(order[order.index(name) + 1:])
    for child in pr:
        if child.tag.split("}")[-1] in later:
            child.addprevious(el)
            return el
    pr.append(el)
    return el


def _border(p, side, color, size_eighths):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    ppr = p._p.get_or_add_pPr()
    bdr = ppr.find(qn("w:pBdr"))
    if bdr is None:
        bdr = _put(ppr, OxmlElement("w:pBdr"))
    e = OxmlElement(f"w:{side}")
    for k, v in (("w:val", "single"), ("w:sz", str(size_eighths)), ("w:space", "4"), ("w:color", color.lstrip("#"))):
        e.set(qn(k), v)
    sides = ["top", "left", "bottom", "right", "between", "bar"]
    later = [x for x in bdr if x.tag.split("}")[-1] in sides[sides.index(side) + 1:]]
    if later:
        later[0].addprevious(e)
    else:
        bdr.append(e)


def _shade(pr, color):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    shd = OxmlElement("w:shd")
    for k, v in (("w:val", "clear"), ("w:color", "auto"), ("w:fill", color.lstrip("#"))):
        shd.set(qn(k), v)
    _put(pr, shd)


def _restart(doc, p, num):
    """Numbered lists start again at 1 (python-docx's List Number continues across lists): a new numbering instance per
    list, on the style's own list definition."""
    from docx.oxml.ns import qn
    try:
        if num is None:
            numbering = doc.part.numbering_part.element
            style = doc.styles["List Number"].element
            sid = style.find(qn("w:pPr")).find(qn("w:numPr")).find(qn("w:numId")).get(qn("w:val"))
            abstract = next(n.find(qn("w:abstractNumId")).get(qn("w:val")) for n in numbering.findall(qn("w:num")) if n.get(qn("w:numId")) == sid)
            new = numbering.add_num(int(abstract))
            new.add_lvlOverride(ilvl=0).add_startOverride(1)
            num = new.numId
        numpr = p._p.get_or_add_pPr().get_or_add_numPr()
        numpr.get_or_add_ilvl().val = 0
        numpr.get_or_add_numId().val = num
    except Exception:
        return num   # numbering continues: cosmetic only
    return num


def _docx_table(doc, rows, b):
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt
    col, font = b["colors"], b["fonts"]["document"]
    nums = _numeric_cols(rows)
    t = doc.add_table(rows=len(rows), cols=len(rows[0]))
    t.alignment = WD_TABLE_ALIGNMENT.LEFT
    tblpr = t._tbl.tblPr
    w = OxmlElement("w:tblW")
    w.set(qn("w:w"), "5000")
    w.set(qn("w:type"), "pct")
    _put(tblpr, w)
    borders = OxmlElement("w:tblBorders")
    for side in ("top", "bottom", "insideH"):
        e = OxmlElement(f"w:{side}")
        for k, v in (("w:val", "single"), ("w:sz", "4"), ("w:space", "0"), ("w:color", col["rule"].lstrip("#"))):
            e.set(qn(k), v)
        borders.append(e)
    _put(tblpr, borders)
    mar = OxmlElement("w:tblCellMar")
    for side, v in (("left", "100"), ("right", "100")):
        e = OxmlElement(f"w:{side}")
        e.set(qn("w:w"), v)
        e.set(qn("w:type"), "dxa")
        mar.append(e)
    _put(tblpr, mar)
    for ri, row in enumerate(rows):
        total = ri > 0 and _is_total(row)
        tr = t.rows[ri]
        trpr = tr._tr.get_or_add_trPr()
        if ri == 0:
            _put(trpr, OxmlElement("w:tblHeader"))
        cant = OxmlElement("w:cantSplit")
        _put(trpr, cant)
        for ci, text in enumerate(row):
            cell = tr.cells[ci]
            tcpr = cell._tc.get_or_add_tcPr()
            fill = col["primary"] if ri == 0 else (col["callout"] if total else (col["band"] if ri % 2 == 0 else None))
            if fill:
                _shade(tcpr, fill)
            if total:
                tb = OxmlElement("w:tcBorders")
                e = OxmlElement("w:top")
                for k, v in (("w:val", "single"), ("w:sz", "8"), ("w:space", "0"), ("w:color", col["text"].lstrip("#"))):
                    e.set(qn(k), v)
                tb.append(e)
                _put(tcpr, tb)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(2), Pt(2)
            if nums[ci]:
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            _add_runs(p, text, font, col["primary"] if ri else col["on_primary"], size=9.5,
                      color=col["on_primary"] if ri == 0 else col["text"], bold=ri == 0 or total)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


# ------------------------------------------------------------------------------------------------ PowerPoint
def deck_plan(md):
    """(meta, slides): slides as dicts {kind: cover|divider|content|closing, title, blocks, notes}."""
    meta, body = front(md)
    slides, cur = [], None
    bl = blocks(body)
    slides.append({"kind": "cover", "title": meta.get("title") or "", "subtitle": meta.get("subtitle") or " · ".join(
        x for x in (meta.get("from"), meta.get("date")) if x)})
    for blk in bl:
        if blk[0] == "h" and blk[1] == 1:
            if not slides[0]["title"]:
                slides[0]["title"] = plain(blk[2])
                cur = None
                continue
            cur = {"kind": "divider", "title": plain(blk[2]), "blocks": [], "notes": []}
            slides.append(cur)
        elif blk[0] == "h" and blk[1] >= 2:
            cur = {"kind": "content", "title": plain(blk[2]), "blocks": [], "notes": []}
            slides.append(cur)
        elif blk[0] == "notes":
            (cur or slides[0]).setdefault("notes", []).append(blk[1])
        elif blk[0] in ("hr", "pagebreak"):
            continue
        else:
            if cur is None or cur["kind"] != "content":
                cur = {"kind": "content", "title": "", "blocks": [], "notes": []}
                slides.append(cur)
            cur["blocks"].append(blk)
    off = lambda k: (meta.get(k) or "").lower() in ("none", "no", "false")
    if off("cover") and len(slides) > 1:   # one slide for someone else's deck (24 Dec 2026)
        slides[1].setdefault("notes", []).extend(slides[0].get("notes") or [])
        slides = slides[1:]
    if not off("closing") and not off("cover"):
        slides.append({"kind": "closing"})
    return meta, slides


def make_pptx(src, out, b=None):
    """A deck from Markdown on the org's master template: the template's cover, divider and closing slides copied with
    the new words, and content slides on its title-and-content layout, in the deck font and colours. Without a template,
    a clean 16:9 deck in the brand's colours."""
    from pptx import Presentation
    from pptx.util import Inches
    b = b or _neutral()
    meta, plan = deck_plan(Path(src).read_text(errors="ignore"))
    prs = Presentation(str(b["deck_template"])) if b.get("deck_template") else Presentation()
    if not b.get("deck_template"):
        prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    samples = list(prs.slides)
    roles = _sample_roles(samples, b.get("deck_slides") or {})
    content_layout = _content_layout(prs)
    for s in plan:
        if s["kind"] == "closing":
            if roles.get("closing") is not None:
                _dup(prs, roles["closing"])
            continue
        if s["kind"] in ("cover", "divider") and roles.get(s["kind"]) is not None:
            slide = _dup(prs, roles[s["kind"]])
            big, small = _text_shapes(slide)
            if big is not None:
                _replace(big, s["title"] or plain(meta.get("title", "")))
            if small is not None:
                _replace(small, s.get("subtitle") if s["kind"] == "cover" else (meta.get("title") or ""))
        elif s["kind"] in ("cover", "divider"):
            slide = _plain_title_slide(prs, s, meta, b)
        else:
            slide = prs.slides.add_slide(content_layout)
            _fill_content(prs, slide, s, b)
        if s.get("notes"):
            slide.notes_slide.notes_text_frame.text = "\n".join(s["notes"])
    _drop(prs, samples)
    _list_notes_master(prs)
    prs.core_properties.title = plain(meta.get("title") or plan[0].get("title") or Path(src).stem)[:250]
    prs.core_properties.author = _author()
    prs.save(str(out))
    return out


def _sample_roles(samples, conf):
    """Which template slides are the cover, the divider and the closing slide: the org pack's numbers (deck_slides, from 1),
    else by layout name."""
    roles = {}
    for k in ("cover", "divider", "closing"):
        n = conf.get(k)
        if isinstance(n, int) and 1 <= n <= len(samples):
            roles[k] = samples[n - 1]
    for s in samples:
        name = (s.slide_layout.name or "").lower()
        texts = [sh for sh in s.shapes if sh.has_text_frame and sh.text_frame.text.strip()]
        if "back" in name or "closing" in name or "end" == name:
            roles.setdefault("closing", s)
        elif ("divider" in name or "section" in name or "intercalaire" in name) and texts:
            roles.setdefault("divider", s)
        elif "cover" in name and len(texts) >= 1:
            roles.setdefault("cover", s)
    return roles


def _content_layout(prs):
    """The layout with a title and the largest body placeholder: where content slides go."""
    best, area = None, -1
    for m in prs.slide_masters:
        for lay in m.slide_layouts:
            types = {str(p.placeholder_format.type).split(" ")[0].split(".")[-1]: p for p in lay.placeholders}
            if "TITLE" in types:
                bodies = [p for p in lay.placeholders if str(p.placeholder_format.type).split(" ")[0].split(".")[-1] in ("BODY", "OBJECT")]
                if len(bodies) == 1 and bodies[0].width * bodies[0].height > area:
                    best, area = lay, bodies[0].width * bodies[0].height
    return best or prs.slide_layouts[1 if len(prs.slide_layouts) > 1 else 0]


def _dup(prs, src):
    """A copy of a template slide: same layout, its shapes, its pictures' links and its own background."""
    new = prs.slides.add_slide(src.slide_layout)
    tree = new.shapes._spTree
    for sh in list(new.shapes):
        tree.remove(sh._element)
    rid_map = {}
    for rid, rel in src.part.rels.items():
        if rel.is_external or rel.reltype.endswith("/notesSlide") or rel.reltype.endswith("/slideLayout"):
            continue
        rid_map[rid] = new.part.relate_to(rel.target_part, rel.reltype)
    rel_ns = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    for el in src.shapes._spTree.iterchildren():
        if el.tag.split("}")[-1] in ("sp", "grpSp", "cxnSp", "pic", "graphicFrame"):
            c = copy.deepcopy(el)
            for node in c.iter():   # pictures and links point at the new slide's own relationships
                for attr, val in list(node.attrib.items()):
                    if attr.startswith(rel_ns) and val in rid_map:
                        node.attrib[attr] = rid_map[val]
            tree.append(c)
    bg = src._element.cSld.find("{http://schemas.openxmlformats.org/presentationml/2006/main}bg")
    if bg is not None:
        new._element.cSld.insert(0, copy.deepcopy(bg))
    return new


def _text_shapes(slide):
    """(the largest text, the next): a cover's or divider's title and its smaller line."""
    found = []
    for sh in slide.shapes:
        if sh.has_text_frame:
            size = max([r.font.size.pt for p in sh.text_frame.paragraphs for r in p.runs if r.font.size] or [0])
            found.append((size, sh))
    found.sort(key=lambda x: -x[0])
    return (found[0][1] if found else None), (found[1][1] if len(found) > 1 else None)


def _replace(shape, text):
    """New words in a template text box, keeping the first run's look; empty text clears it."""
    tf = shape.text_frame
    paras = tf.paragraphs
    first = paras[0]
    keep = first.runs[0] if first.runs else first.add_run()
    for r in first.runs[1:]:
        r._r.getparent().remove(r._r)
    for p in paras[1:]:
        p._p.getparent().remove(p._p)
    keep.text = text or ""


def _list_notes_master(prs):
    """python-pptx adds a notes master to a template without one but does not list it in the presentation; Quick Look
    (Finder, Outlook and SleePO's previews) then never finishes drawing a slide with notes."""
    from lxml import etree
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    from pptx.oxml.ns import qn
    root = prs.part._element
    if root.find(qn("p:notesMasterIdLst")) is not None:
        return
    rid = next((r for r, rel in prs.part.rels.items() if rel.reltype == RT.NOTES_MASTER), None)
    if not rid:
        return
    lst = etree.Element(qn("p:notesMasterIdLst"))
    etree.SubElement(lst, qn("p:notesMasterId")).set(qn("r:id"), rid)
    root.find(qn("p:sldMasterIdLst")).addnext(lst)


def _drop(prs, slides):
    """The template's sample slides leave the deck."""
    ids = prs.slides._sldIdLst
    parts = [s.part for s in slides]
    for sid in list(ids):
        if any(prs.part.related_part(sid.rId) is p for p in parts):
            prs.part.drop_rel(sid.rId)
            ids.remove(sid)


def _plain_title_slide(prs, s, meta, b):
    """A cover or divider without a template: the default title layout on a dark background."""
    from pptx.dml.color import RGBColor
    lay = prs.slide_layouts[0] if s["kind"] == "cover" else prs.slide_layouts[2 if len(prs.slide_layouts) > 2 else 0]
    slide = prs.slides.add_slide(lay)
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = RGBColor(*_rgb(b["colors"]["dark"]))
    phs = list(slide.placeholders)
    texts = [s["title"], s.get("subtitle") if s["kind"] == "cover" else meta.get("title", "")]
    for ph, text in zip(phs, texts):
        ph.text_frame.text = text or ""
        for p in ph.text_frame.paragraphs:
            for r in p.runs:
                r.font.name = b["fonts"]["deck"]
                r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    for ph in phs[len(texts):]:
        ph._element.getparent().remove(ph._element)
    return slide


def _fill_content(prs, slide, s, b):
    from pptx.util import Emu
    col, font = b["colors"], b["fonts"]["deck"]
    phs = {str(p.placeholder_format.type).split(" ")[0].split(".")[-1]: p for p in slide.placeholders}
    title = phs.get("TITLE")
    body = phs.get("BODY") or phs.get("OBJECT")
    if title is not None:
        title.text_frame.text = s["title"] or ""
        for p in title.text_frame.paragraphs:
            for r in p.runs:
                _deck_run(r, font, None, col["primary"])
    tables = [x for x in s["blocks"] if x[0] == "table"]
    text_blocks = [x for x in s["blocks"] if x[0] != "table"]
    if body is None:
        return
    left, top, width, height = body.left, body.top, body.width, body.height
    if tables:
        tb_top = top
        if text_blocks:
            box = slide.shapes.add_textbox(left, top, width, Emu(int(height * 0.28)))
            _deck_text(box.text_frame, text_blocks, b, small=True)
            tb_top = top + int(height * 0.3)
        _pptx_table(slide, tables[0][1], b, left, tb_top, width, top + height - tb_top)
        body._element.getparent().remove(body._element)
    else:
        _deck_text(body.text_frame, text_blocks, b)


def _deck_run(r, font, size, color, bold=None, italic=None):
    from pptx.dml.color import RGBColor
    from pptx.util import Pt
    r.font.name = font
    if size:
        r.font.size = Pt(size)
    if color:
        r.font.color.rgb = RGBColor(*_rgb(color))
    if bold is not None:
        r.font.bold = bold
    if italic is not None:
        r.font.italic = italic


def _deck_text(tf, blks, b, small=False):
    """Paragraphs and lists into a text frame, bullets set explicitly so they look the same on any master."""
    from pptx.util import Pt
    col, font = b["colors"], b["fonts"]["deck"]
    lines = []
    for blk in blks:
        if blk[0] in ("p", "quote"):
            lines.append((0, blk[1], None))
        elif blk[0] in ("ul", "ol"):
            for depth, text, numbered in blk[1]:
                lines.append((depth, text, "1." if numbered else "•"))
        elif blk[0] == "h":
            lines.append((0, f"**{plain(blk[2])}**", None))
    n = len(lines)
    size = 12 if small else (18 if n <= 6 else 16 if n <= 9 else 14)
    tf.word_wrap = True
    first = True
    for depth, text, bullet in lines:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        for r in list(p.runs):
            r._r.getparent().remove(r._r)
        _bullet(p, bullet, depth, size)
        p.space_after = Pt(6)
        for t, f in runs(text):
            r = p.add_run()
            r.text = t
            _deck_run(r, font, size - 2 * depth, col["text"], bold=bool(f.get("b")) or None, italic=bool(f.get("i")) or None)
            if f.get("url"):
                r.hyperlink.address = f["url"]


def _bullet(p, bullet, depth, size):
    from pptx.oxml.ns import qn
    from lxml import etree
    ppr = p._p.get_or_add_pPr()
    for tag in ("a:buNone", "a:buChar", "a:buAutoNum", "a:buFont"):
        for e in ppr.findall(qn(tag)):
            ppr.remove(e)
    emu = 228600   # 0.25 inch per level
    if bullet:
        ppr.set("marL", str(emu * (depth + 1)))
        ppr.set("indent", str(-emu))
        e = etree.Element(qn("a:buChar" if bullet == "•" else "a:buAutoNum"))
        e.set(*(("char", "•") if bullet == "•" else ("type", "arabicPeriod")))
    else:
        ppr.set("marL", "0")
        ppr.set("indent", "0")
        e = etree.Element(qn("a:buNone"))
    after = next((x for x in ppr if x.tag in (qn("a:tabLst"), qn("a:defRPr"), qn("a:extLst"))), None)   # the schema's order
    if after is not None:
        after.addprevious(e)
    else:
        ppr.append(e)
    ppr.set("lvl", str(min(depth, 4)))


def _pptx_table(slide, rows, b, left, top, width, max_h):
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Emu, Pt
    col, font = b["colors"], b["fonts"]["deck"]
    nums = _numeric_cols(rows)
    size = 12 if len(rows) <= 8 else 10 if len(rows) <= 14 else 9
    row_h = Emu(int(Pt(size).emu * 2.1))
    shape = slide.shapes.add_table(len(rows), len(rows[0]), left, top, width, Emu(min(row_h * len(rows), max_h)))
    tbl = shape.table
    tbl.first_row = True
    tbl.horz_banding = False
    for ri, row in enumerate(rows):
        total = ri > 0 and _is_total(row)
        for ci, text in enumerate(row):
            cell = tbl.cell(ri, ci)
            cell.fill.solid()
            fill = col["primary"] if ri == 0 else (col["callout"] if total else (col["band"] if ri % 2 == 0 else "#FFFFFF"))
            cell.fill.fore_color.rgb = RGBColor(*_rgb(fill))
            cell.margin_top = cell.margin_bottom = Pt(3)
            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            if nums[ci]:
                p.alignment = PP_ALIGN.RIGHT
            for t, f in runs(text):
                r = p.add_run()
                r.text = t
                _deck_run(r, font, size, col["on_primary"] if ri == 0 else col["text"], bold=(ri == 0 or total or bool(f.get("b"))) or None)


# ------------------------------------------------------------------------------------------------ Excel
def _formula_ok(f):
    """Only functions from FORMULAS and references inside this workbook: no other functions, no links to other files or
    the web."""
    body = re.sub(r'"(?:[^"]|"")*"', '""', f[1:])
    if re.search(r"[\[\]]|https?:|\\\\|//|\.xls|'[^']*[/\\]", body, re.I):
        return False
    names = {m.upper() for m in re.findall(r"([A-Za-z][A-Za-z0-9_.]*)\s*\(", body)}
    return names <= FORMULAS


def cell_value(text):
    """(value, number format name or None) for one cell written as text."""
    if not isinstance(text, str):
        return text, None
    s = text.strip()
    if s.startswith("="):
        return (s, None) if _formula_ok(s) else ("'" + s, "text")
    m = re.fullmatch(r"(\(?)([−\-]?)\s?([$€£])\s?([\d,]+(?:\.\d+)?)(\)?)", s)
    if m:
        v = float(m.group(4).replace(",", ""))
        neg = m.group(2) or (m.group(1) and m.group(5))
        return (-v if neg else v), {"$": "usd", "€": "eur", "£": "gbp"}[m.group(3)]
    m = re.fullmatch(r"([−\-]?[\d,]*\.?\d+)\s?%", s)
    if m:
        return float(m.group(1).replace(",", "").replace("−", "-")) / 100, "pct"
    m = re.fullmatch(r"[−\-]?\d{1,3}(,\d{3})+(\.\d+)?|[−\-]?\d+(\.\d+)?", s)
    if m and not (len(s) > 1 and s.lstrip("-−").startswith("0") and "." not in s):
        v = float(s.replace(",", "").replace("−", "-"))
        if "." in s:
            return v, "dec"
        v = int(v)
        return v, (None if "," not in s and 1900 <= v <= 2100 else "int")   # a year stays 2027, not 2,027
    return s, None


def workbook_spec(src):
    """{title, sheets: [{name, title, note, rows, formats}]} from a .json spec or a .csv/.tsv."""
    p = Path(src)
    if p.suffix.lower() == ".json":
        spec = json.loads(p.read_text(errors="ignore"))
        if isinstance(spec, list):
            spec = {"sheets": [{"name": p.stem, "rows": spec}]}
        sheets = spec.get("sheets") or [{"name": spec.get("name") or p.stem, "rows": spec.get("rows") or []}]
        return {"title": spec.get("title") or "", "sheets": sheets}
    rows = list(csv.reader(io.StringIO(p.read_text(errors="ignore")), delimiter="\t" if p.suffix.lower() == ".tsv" else ","))
    return {"title": "", "sheets": [{"name": p.stem, "rows": rows}]}


REF = re.compile(r"(?<![A-Za-z0-9_.$])((?:'(?:[^']|'')+'|[A-Za-z_][A-Za-z0-9_.]*)!)?(\$?)([A-Z]{1,3})(\$?)(\d+)(?![A-Za-z0-9_(])")


def _sheet_of(prefix):
    if not prefix:
        return None
    name = prefix[:-1]
    return name[1:-1].replace("''", "'") if name.startswith("'") else name


def shift_refs(formula, here, offsets):
    """Formulas are written against the table as given (row 1 = its heading row); move each reference down by the rows a
    title and note put above that sheet's table. Text in quotes is left alone."""
    def move(m):
        sheet = _sheet_of(m.group(1)) or here
        return f"{m.group(1) or ''}{m.group(2)}{m.group(3)}{m.group(4)}{int(m.group(5)) + offsets.get(sheet, 0)}"
    parts = re.split(r'("(?:[^"]|"")*")', formula)
    return "".join(p if p.startswith('"') else REF.sub(move, p) for p in parts)


def _sheet_name(raw, n, used):
    name = re.sub(r"[\[\]:*?/\\]", " ", str(raw or f"Sheet{n + 1}")).strip()[:31] or f"Sheet{n + 1}"
    while name in used:
        name = (name[:28] + f" {n + 1}")[:31]
    used.add(name)
    return name


def make_xlsx(src, out, b=None):
    """An Excel workbook: a heading row in the brand colour, numbers as numbers with their format, formulas kept (safe
    functions only) with their values worked out so previews show them, totals rows marked, banded rows, widths to fit,
    the heading row frozen."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.workbook.properties import CalcProperties
    b = b or _neutral()
    col, font = b["colors"], b["fonts"]["sheet"]
    hexc = lambda c: c.lstrip("#").upper()
    spec = workbook_spec(src)
    # where each sheet's table starts: a title and a note sit above it
    used, layout, given = set(), [], {}
    for n, sh in enumerate(spec["sheets"]):
        name = _sheet_name(sh.get("name"), n, used)
        given[str(sh.get("name") or name)] = name
        title = sh.get("title") or (spec.get("title") if n == 0 else "")
        r0 = (3 + bool(sh.get("note"))) if title else 1
        layout.append((name, sh, title, r0))
    offsets = {name: r0 - 1 for name, _, _, r0 in layout}
    offsets.update({g: offsets[a] for g, a in given.items()})
    wb = Workbook()
    wb.remove(wb.active)
    for name, sh, title, r0 in layout:
        ws = wb.create_sheet(name)
        ws.sheet_view.showGridLines = False
        if title:
            c = ws.cell(row=1, column=1, value=title)
            c.font = Font(name=font, size=14, bold=True, color=hexc(col["primary"]))
            if sh.get("note"):
                c = ws.cell(row=2, column=1, value=sh["note"])
                c.font = Font(name=font, size=9.5, italic=True, color=hexc(col["muted"]))
        rows = [list(r) for r in (sh.get("rows") or []) if isinstance(r, (list, tuple))]
        if not rows:
            continue
        fmts = sh.get("formats") or {}
        width = max(len(r) for r in rows)
        inferred = {}
        thin = Side(style="thin", color=hexc(col["rule"]))
        for ri, row in enumerate(rows):
            total = ri > 0 and _is_total([str(x) for x in row])
            for ci in range(width):
                raw = row[ci] if ci < len(row) else ""
                letter = get_column_letter(ci + 1)
                if ri == 0:
                    v, fmt = (str(raw) if raw is not None else ""), None
                else:
                    v, fmt = cell_value(raw if raw is not None else "")
                    if fmt and fmt != "text":
                        inferred.setdefault(letter, fmt)
                    if isinstance(v, str) and v.startswith("="):
                        v = shift_refs(v, name, offsets)
                c = ws.cell(row=r0 + ri, column=ci + 1, value=v)
                if ri == 0:
                    if isinstance(v, str) and v.startswith("="):
                        c.data_type = "s"   # a heading is words, never a formula
                    c.font = Font(name=font, size=10, bold=True, color=hexc(col["on_primary"]))
                    c.fill = PatternFill("solid", fgColor=hexc(col["primary"]))
                    c.alignment = Alignment(vertical="center", wrap_text=True)
                    continue
                c.font = Font(name=font, size=10, bold=total, color=hexc(col["text"]))
                if total:
                    c.fill = PatternFill("solid", fgColor=hexc(col["callout"]))
                    c.border = Border(top=Side(style="thin", color=hexc(col["text"])), bottom=thin)
                elif ri % 2 == 0:
                    c.fill = PatternFill("solid", fgColor=hexc(col["band"]))
                name_fmt = fmts.get(letter) or fmts.get(str(ci)) or fmt
                if name_fmt == "text" and isinstance(v, str) and v.startswith("'"):
                    c.value = v[1:]
                    c.data_type = "s"
                    c.number_format = "@"
                elif name_fmt in NUMBER_FORMATS:
                    c.number_format = NUMBER_FORMATS[name_fmt]
        # a formula takes its column's format (a total of dollars is in dollars)
        for ri in range(1, len(rows)):
            for ci in range(width):
                c = ws.cell(row=r0 + ri, column=ci + 1)
                letter = get_column_letter(ci + 1)
                if isinstance(c.value, str) and c.value.startswith("=") and c.number_format == "General":
                    f = fmts.get(letter) or inferred.get(letter)
                    if f in NUMBER_FORMATS:
                        c.number_format = NUMBER_FORMATS[f]
                if inferred.get(letter) and (isinstance(c.value, (int, float)) or c.data_type == "f"):
                    c.alignment = Alignment(horizontal="right")
        for letter in inferred:   # headings over numbers sit right, like the numbers
            ws[f"{letter}{r0}"].alignment = Alignment(horizontal="right", vertical="center", wrap_text=True)
        for ci in range(width):
            letter = get_column_letter(ci + 1)
            longest = max((12 if str(r[ci]).startswith("=") else len(str(r[ci])) for r in rows if ci < len(r) and r[ci] is not None), default=8)
            ws.column_dimensions[letter].width = max(9, min(60, longest + 3))
        ws.freeze_panes = ws.cell(row=r0 + 1, column=1)
        ws.row_dimensions[r0].height = 22
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth = 1
        ws.sheet_properties.pageSetUpPr.fitToPage = True
    if not wb.worksheets:
        wb.create_sheet("Sheet1")
    wb.calculation = CalcProperties(fullCalcOnLoad=True)   # Excel works everything out again on opening
    wb.properties.title = spec.get("title") or Path(src).stem
    wb.properties.creator = _author()
    wb.save(str(out))
    _cache_values(out, wb)
    return out


# ---- formula values, so a preview (Quick Look, Outlook, SleePO's Documents) shows totals rather than 0

class _Unsupported(Exception):
    pass


class _XlErr(Exception):
    pass


TOKEN = re.compile(r'\s+|(?P<str>"(?:[^"]|"")*")|(?P<ref>(?:(?:\'(?:[^\']|\'\')+\'|[A-Za-z_][A-Za-z0-9_.]*)!)?\$?[A-Z]{1,3}\$?\d+'
                   r'(?::\$?[A-Z]{1,3}\$?\d+)?)(?![A-Za-z0-9_(])|(?P<num>\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)'
                   r'|(?P<fn>[A-Za-z_][A-Za-z0-9_.]*)(?=\s*\()|(?P<bool>TRUE|FALSE)\b|(?P<op><>|<=|>=|[-+*/^&=<>(),%])')


def _tokens(f):
    out, pos = [], 0
    while pos < len(f):
        m = TOKEN.match(f, pos)
        if not m:
            raise _Unsupported(f[pos:pos + 10])
        pos = m.end()
        if m.lastgroup:
            out.append((m.lastgroup, m.group(m.lastgroup)))
    return out


def _col_num(letters):
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n


class _Calc:
    def __init__(self, grid):
        self.grid, self.memo, self.busy = grid, {}, set()

    def cell(self, sheet, r, c):
        key = (sheet, r, c)
        if key in self.memo:
            v = self.memo[key]
            if isinstance(v, Exception):
                raise v
            return v
        if key in self.busy:
            raise _Unsupported("circular")
        v = self.grid.get(sheet, {}).get((r, c))
        if isinstance(v, str) and v.startswith("="):
            self.busy.add(key)
            try:
                v = self.formula(v[1:], sheet)
            except (_Unsupported, _XlErr) as e:
                self.memo[key] = e
                raise
            finally:
                self.busy.discard(key)
        self.memo[key] = v
        return v

    def formula(self, f, sheet):
        self.toks, self.i, self.sheet = _tokens(f), 0, sheet
        v = self.comp()
        if self.i != len(self.toks):
            raise _Unsupported("trailing")
        return v[0] if isinstance(v, list) and len(v) == 1 else v

    # parsing and evaluating in one pass; IF and IFERROR evaluate every argument, which is fine for these values
    def peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else (None, None)

    def take(self, val=None):
        t = self.peek()
        if val is not None and t[1] != val:
            raise _Unsupported(f"expected {val}")
        self.i += 1
        return t

    def comp(self):
        a = self.concat()
        while self.peek()[1] in ("=", "<>", "<", ">", "<=", ">="):
            op = self.take()[1]
            b = self.concat()
            x, y = self.scalar(a), self.scalar(b)
            a = {"=": x == y, "<>": x != y, "<": x < y, ">": x > y, "<=": x <= y, ">=": x >= y}[op]
        return a

    def concat(self):
        a = self.add()
        while self.peek()[1] == "&":
            self.take()
            a = self.text(a) + self.text(self.add())
        return a

    def add(self):
        a = self.mul()
        while self.peek()[1] in ("+", "-"):
            op = self.take()[1]
            b = self.mul()
            a = self.num(a) + self.num(b) if op == "+" else self.num(a) - self.num(b)
        return a

    def mul(self):
        a = self.pow()
        while self.peek()[1] in ("*", "/"):
            op = self.take()[1]
            b = self.num(self.pow())
            if op == "/" and b == 0:
                raise _XlErr("#DIV/0!")
            a = self.num(a) * b if op == "*" else self.num(a) / b
        return a

    def pow(self):
        a = self.unary()
        while self.peek()[1] == "^":
            self.take()
            a = self.num(a) ** self.num(self.unary())
        return a

    def unary(self):
        if self.peek()[1] in ("+", "-"):
            op = self.take()[1]
            v = self.num(self.unary())
            return -v if op == "-" else v
        v = self.primary()
        while self.peek()[1] == "%":
            self.take()
            v = self.num(v) / 100
        return v

    def primary(self):
        kind, val = self.take()
        if kind == "num":
            return float(val)
        if kind == "str":
            return val[1:-1].replace('""', '"')
        if kind == "bool":
            return val == "TRUE"
        if kind == "ref":
            return self.ref(val)
        if kind == "op" and val == "(":
            v = self.comp()
            self.take(")")
            return v
        if kind == "fn":
            self.take("(")
            args = []
            if self.peek()[1] != ")":
                while True:
                    try:
                        args.append(self.comp())
                    except _XlErr as e:
                        args.append(e)
                    if self.peek()[1] == ",":
                        self.take()
                        continue
                    break
            self.take(")")
            return self.call(val.upper(), args)
        raise _Unsupported(str(val))

    def ref(self, text):
        prefix, _, body = text.rpartition("!")
        sheet = _sheet_of(prefix + "!") if prefix else self.sheet
        ends = [re.fullmatch(r"\$?([A-Z]{1,3})\$?(\d+)", x).groups() for x in body.split(":")]
        (c1, r1), (c2, r2) = ends[0], ends[-1]
        rows = range(min(int(r1), int(r2)), max(int(r1), int(r2)) + 1)
        cols = range(min(_col_num(c1), _col_num(c2)), max(_col_num(c1), _col_num(c2)) + 1)
        if len(rows) * len(cols) > 20000:
            raise _Unsupported("range too large")
        vals = [self.cell(sheet, r, c) for r in rows for c in cols]
        return vals if ":" in body else vals[0]

    def num(self, v):
        if isinstance(v, _XlErr):
            raise v
        if isinstance(v, list):
            if len(v) != 1:
                raise _Unsupported("range as a number")
            v = v[0]
        if v is None or v == "":
            return 0.0
        if isinstance(v, bool):
            return float(v)
        if isinstance(v, (int, float)):
            return float(v)
        raise _XlErr("#VALUE!")

    def scalar(self, v):
        if isinstance(v, _XlErr):
            raise v
        if isinstance(v, list):
            if len(v) != 1:
                raise _Unsupported("range as a value")
            v = v[0]
        return 0.0 if v is None else (float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v)

    def text(self, v):
        v = self.scalar(v)
        if isinstance(v, float):
            return str(int(v)) if v.is_integer() else repr(v)
        return {True: "TRUE", False: "FALSE"}.get(v, str(v)) if isinstance(v, bool) else str(v)

    def flat(self, args):
        for a in args:
            if isinstance(a, _XlErr):
                raise a
            for v in (a if isinstance(a, list) else [a]):
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    yield float(v)

    def call(self, fn, args):
        import math
        if fn == "IFERROR":
            try:
                v = args[0]
                if isinstance(v, _XlErr):
                    raise v
                return self.scalar(v)
            except _XlErr:
                return self.scalar(args[1]) if len(args) > 1 else ""
        if fn == "IF":
            cond = self.scalar(args[0])
            pick = args[1] if (cond if isinstance(cond, bool) else self.num(cond) != 0) else (args[2] if len(args) > 2 else False)
            return self.scalar(pick)
        nums = list(self.flat(args)) if fn in ("SUM", "AVERAGE", "MIN", "MAX", "COUNT", "PRODUCT") else None
        if fn == "SUM":
            return sum(nums)
        if fn == "AVERAGE":
            if not nums:
                raise _XlErr("#DIV/0!")
            return sum(nums) / len(nums)
        if fn == "MIN":
            return min(nums) if nums else 0.0
        if fn == "MAX":
            return max(nums) if nums else 0.0
        if fn == "COUNT":
            return float(len(nums))
        if fn == "PRODUCT":
            return float(math.prod(nums)) if nums else 0.0
        if fn == "COUNTA":
            return float(sum(1 for a in args for v in (a if isinstance(a, list) else [a]) if v not in (None, "")))
        if fn in ("ROUND", "ROUNDUP", "ROUNDDOWN"):
            x, d = self.num(args[0]), int(self.num(args[1])) if len(args) > 1 else 0
            f = 10 ** d
            if fn == "ROUND":
                return math.floor(abs(x) * f + 0.5) / f * (1 if x >= 0 else -1)
            return (math.ceil(abs(x) * f) if fn == "ROUNDUP" else math.floor(abs(x) * f)) / f * (1 if x >= 0 else -1)
        if fn == "ABS":
            return abs(self.num(args[0]))
        if fn == "INT":
            return float(math.floor(self.num(args[0])))
        if fn == "MOD":
            d = self.num(args[1])
            if d == 0:
                raise _XlErr("#DIV/0!")
            return self.num(args[0]) % d
        if fn in ("AND", "OR"):
            vals = [bool(self.num(v)) if not isinstance(v, bool) else v for a in args for v in (a if isinstance(a, list) else [a])]
            return all(vals) if fn == "AND" else any(vals)
        if fn == "NOT":
            v = self.scalar(args[0])
            return not (v if isinstance(v, bool) else self.num(v) != 0)
        raise _Unsupported(fn)


def _cache_values(path, wb):
    """Write each formula's value into the saved workbook (openpyxl stores formulas without one). Formulas SleePO cannot
    work out keep no value; Excel works them out on opening."""
    import zipfile
    from xml.sax.saxutils import escape
    grid = {ws.title: {(c.row, c.column): c.value for row in ws.iter_rows() for c in row if c.value is not None}
            for ws in wb.worksheets}
    calc = _Calc(grid)
    z = zipfile.ZipFile(path)
    entries = [(i, z.read(i.filename)) for i in z.infolist()]
    z.close()
    changed = False
    for k, ws in enumerate(wb.worksheets):
        part = f"xl/worksheets/sheet{k + 1}.xml"
        values = {}
        for (r, c), v in grid[ws.title].items():
            if isinstance(v, str) and v.startswith("="):
                try:
                    values[f"{_col_letters(c)}{r}"] = calc.cell(ws.title, r, c)
                except _XlErr as e:
                    values[f"{_col_letters(c)}{r}"] = e
                except (_Unsupported, ValueError, TypeError, OverflowError, RecursionError):
                    continue

        def put(m):
            if m.group(1) not in values:
                return m.group(0)
            v = values[m.group(1)]
            attrs = re.sub(r'\s+t="[^"]*"', "", m.group(2))
            if isinstance(v, _XlErr):
                t, text = ' t="e"', str(v)
            elif isinstance(v, bool):
                t, text = ' t="b"', "1" if v else "0"
            elif isinstance(v, (int, float)):
                t, text = "", (str(int(v)) if float(v).is_integer() and abs(v) < 1e15 else repr(float(v)))
            elif v is None:
                t, text = "", "0"
            else:
                t, text = ' t="str"', escape(str(v))
            return f'<c r="{m.group(1)}"{attrs}{t}>{m.group(3)}<v>{text}</v></c>'
        for n, (info, data) in enumerate(entries):
            if info.filename == part and values:
                xml = data.decode("utf-8")
                new = re.sub(r'<c r="([A-Z]+\d+)"([^>]*)>(<f>.*?</f>)(?:<v\s*/>|<v></v>)?</c>', put, xml, flags=re.S)
                if new != xml:
                    entries[n] = (info, new.encode("utf-8"))
                    changed = True
    if changed:
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as out:
            for info, data in entries:
                out.writestr(info, data)


def _col_letters(n):
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


# ------------------------------------------------------------------------------------------------ one entry point
def make(src, fmt, out=None, plain_style=False):
    """Make `fmt` (docx, pptx, xlsx) from `src` next to it; returns (path, what it says about the look)."""
    src = Path(src)
    out = Path(out) if out else src.with_suffix("." + fmt)
    b = None if plain_style else brand()
    look = "in the brand" if b else ("plain, as asked" if plain_style else "plain (the org pack sets no brand)")
    if fmt == "docx":
        make_docx(src, out, b)
        if b:
            look = f"in the brand: {b['fonts']['document']}, brand colours" + (", logo" if b.get("logo") else "")
    elif fmt == "pptx":
        make_pptx(src, out, b)
        if b:
            look = f"in the brand: {'the master template' if b.get('deck_template') else 'brand colours (no master template set)'}, {b['fonts']['deck']}"
    elif fmt == "xlsx":
        make_xlsx(src, out, b)
        if b:
            look = f"in the brand: {b['fonts']['sheet']}, brand header row"
    else:
        raise ValueError(fmt)
    return out, look
