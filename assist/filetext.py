"""A file's whole text, read from the original when something needs it (24 Dec 2026).

What SleePO stores of a file is for finding it: its first 20,000 characters. Two kinds of question need more: a figure in a
spreadsheet (until this day a workbook was stored as its words alone, every number dropped, so no draft could quote one) and
a clause deep in a contract (one attached PDF in five was cut before its end). So what reads a file to answer something
(assist/lookup.py for the writers, ask-read for the chat) reads the original: the file on this Mac, or the attachment as
Apple Mail holds it. Nothing more is stored. Reads only; files about people or excluded folders stay out, as for the chat."""
import io
import os
import re
import tempfile
from datetime import date, datetime, time
from pathlib import Path

LIMIT = 400_000          # characters of one file handed on
BYTES = 30_000_000       # a file larger than this is not opened
CUT = 19_000             # stored text this long was probably cut (localfiles.MAX_TEXT)
SHEETS = ("xlsx", "xlsm")
READS = SHEETS + ("docx", "pptx", "pdf", "md", "txt", "csv", "tsv", "html", "htm", "doc", "rtf", "odt")


def ext_of(name):
    return name.rsplit(".", 1)[-1].lower() if "." in (name or "") else ""


def _cell(c):
    """A cell as Excel shows it, near enough: whole numbers whole, percentages with their sign, dates as YYYY-MM-DD."""
    v = c.value
    if v is None:
        return ""
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d") if v.time() == time(0) else v.strftime("%Y-%m-%d %H:%M")
    if isinstance(v, (date, time)):
        return v.isoformat()
    if isinstance(v, (int, float)):
        f = getattr(c, "number_format", "") or ""
        if "%" in f:
            return f"{round(v * 100, 2):g}%"
        return str(int(v)) if float(v).is_integer() else f"{v:.4f}".rstrip("0").rstrip(".")
    return re.sub(r"\s+", " ", str(v)).strip()


def workbook(src, limit=LIMIT):
    """Every sheet of a workbook as lines of tab-separated cells, the numbers in them. src: a path or a file object."""
    import warnings
    import openpyxl
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        wb = openpyxl.load_workbook(src, read_only=True, data_only=True)
        out, size = [], 0
        try:
            for ws in wb.worksheets:
                rows = []
                for row in ws.iter_rows():
                    cells = [_cell(c) for c in row]
                    while cells and not cells[-1]:
                        cells.pop()
                    if cells:
                        rows.append("\t".join(cells))
                        size += len(rows[-1]) + 1
                    if size > limit:
                        break
                hidden = "" if ws.sheet_state == "visible" else ", hidden"
                out.append(f"## Sheet: {ws.title} ({len(rows)} rows{hidden})\n" + "\n".join(rows))
                if size > limit:
                    break
        finally:
            wb.close()
    return "\n\n".join(out)[:limit]


# ------------------------------------------------------------------------------------------------ Word and PowerPoint
# Until 24 Dec 2026 what was stored of these was one long line: every run of letters apart ("Head count"), "&amp;" for "&", no
# paragraphs, no table rows, and nothing of a chart, a SmartArt drawing, a form field or a speaker note.
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
HEADING = re.compile(r"(?:Heading|berschrift|Titre|Título|Titolo|Kop|Rubrik)\s?(\d)")   # a style's id follows Word's language


def _words(el, ns):
    """The words under an element as they read: tabs, line breaks and a text box's own lines kept, deleted text left out."""
    out = []

    def walk(e):
        for c in e:
            t = c.tag
            if t == ns + "t":
                out.append(c.text or "")
            elif t in (ns + "br", ns + "cr"):
                out.append("\n")
            elif t == ns + "tab":
                out.append("\t")
            elif t == ns + "noBreakHyphen":
                out.append("-")
            elif t in (ns + "pPr", ns + "rPr", ns + "del", MC + "Fallback"):
                continue
            elif t == ns + "p":   # a text box inside a paragraph
                out.append("\n"), walk(c), out.append("\n")
            else:
                walk(c)
    walk(el)
    return re.sub(r"\n{2,}", "\n", "".join(out)).strip("\n")


def _kids(el, *tags):
    """The children with these tags, also inside a form field or a tracked insertion."""
    for c in el:
        if c.tag in tags:
            yield c
        elif c.tag in (W + "sdt", W + "sdtContent", W + "ins", W + "customXml", W + "smartTag"):
            yield from _kids(c, *tags)


def _row(cells):
    return "| " + " | ".join(re.sub(r"\s+", " ", c).strip() for c in cells) + " |"


def docx(src):
    """A Word document as lines: headings with #, list items with -, a table's rows with |, then the comments in it."""
    import xml.etree.ElementTree as ET
    import zipfile
    with zipfile.ZipFile(src) as z:
        body = ET.fromstring(z.read("word/document.xml")).find(W + "body")
        notes = ET.fromstring(z.read("word/comments.xml")) if "word/comments.xml" in z.namelist() else ()
    out = []
    for el in _kids(body, W + "p", W + "tbl"):
        if el.tag == W + "tbl":
            for tr in _kids(el, W + "tr"):
                out.append(_row(" ".join(_words(p, W) for p in tc.iter(W + "p")) for tc in _kids(tr, W + "tc")))
            continue
        text, style = _words(el, W), el.find(f"{W}pPr/{W}pStyle")
        lvl = HEADING.search(style.get(W + "val") or "") if style is not None else None
        out.append(("#" * int(lvl.group(1)) + " " if lvl else "- " if text and el.find(f"{W}pPr/{W}numPr") is not None else "") + text)
    said = [f"- {c.get(W + 'author') or 'Someone'}: " + " ".join(_words(p, W) for p in c.iter(W + "p")) for c in notes]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out + (["", "Comments in the file:"] + said if said else []))).strip()


def _number(v):
    try:
        return f"{float(v):.6g}"
    except (TypeError, ValueError):
        return v or ""


def _chart(root):
    """A chart's figures as a small table: the categories, then a row per series."""
    title = root.find(f"{C}chart/{C}title")
    out = ["Chart" + (f": {re.sub(chr(10), ' ', _words(title, A))}" if title is not None and _words(title, A) else "")]
    pts = lambda el: {int(p.get("idx") or 0): p.findtext(C + "v") or "" for p in el.iter(C + "pt")} if el is not None else {}
    for i, s in enumerate(root.iter(C + "ser")):
        cat, val = (pts(s.find(C + a) if s.find(C + a) is not None else s.find(C + b)) for a, b in (("cat", "xVal"), ("val", "yVal")))
        ks = sorted(val)[:40]
        if not i and cat:
            out.append(_row([""] + [cat.get(k, "") for k in ks]))
        out.append(_row([next(iter(pts(s.find(C + "tx")).values()), "")] + [_number(val[k]) for k in ks]))
    return "\n".join(out) if len(out) > 1 else ""


def pptx(src):
    """A deck slide by slide: its text in reading order, tables as rows, charts with their figures, SmartArt, the speaker notes."""
    import posixpath
    import xml.etree.ElementTree as ET
    import zipfile
    with zipfile.ZipFile(src) as z:
        names = set(z.namelist())
        slides = sorted((n for n in names if re.match(r"ppt/slides/slide\d+\.xml$", n)), key=lambda n: int(re.findall(r"\d+", n)[-1]))

        def lines(el):
            for c in el:
                if c.tag == A + "tbl":
                    yield from (_row(" ".join(_words(p, A) for p in tc.iter(A + "p")) for tc in tr.findall(A + "tc")) for tr in c.findall(A + "tr"))
                elif c.tag == A + "p":
                    yield _words(c, A)
                elif c.tag != MC + "Fallback":
                    yield from lines(c)
        out = []
        for i, n in enumerate(slides, 1):
            L, rels = [x for x in lines(ET.fromstring(z.read(n))) if x.strip()], f"ppt/slides/_rels/{posixpath.basename(n)}.rels"
            for r in ET.fromstring(z.read(rels)) if rels in names else ():
                part = posixpath.normpath(posixpath.join("ppt/slides", r.get("Target") or ""))
                kind = (r.get("Type") or "").rpartition("/")[2]
                if part not in names or kind not in ("chart", "diagramData", "notesSlide"):
                    continue
                root = ET.fromstring(z.read(part))
                if kind == "chart":
                    L.append(_chart(root))
                elif kind == "diagramData":
                    L += [x for x in lines(root) if x.strip()]
                else:
                    body = [s for s in root.iter(P + "sp") if s.find(f"{P}nvSpPr/{P}nvPr/{P}ph[@type='body']") is not None]
                    said = " ".join(x for s in body for x in lines(s) if x.strip())
                    L += [f"Notes: {said}"] if said else []
            out.append(f"--- slide {i} ---\n" + "\n".join(x for x in L if x))
        return "\n\n".join(out)


def of_bytes(data, ext, limit=LIMIT):
    """The text of a file's content, or None when it cannot be read."""
    if not data or len(data) > BYTES or ext not in READS:
        return None
    from . import localfiles
    f = io.BytesIO(data)
    try:
        if ext in SHEETS:
            text = workbook(f, limit)
        elif ext == "docx":
            text = docx(f)
        elif ext == "pptx":
            text = pptx(f)
        elif ext == "pdf":
            from pypdf import PdfReader
            out, size = [], 0
            for i, p in enumerate(PdfReader(f).pages[:300]):
                out.append(f"--- page {i + 1} ---\n{p.extract_text() or ''}")
                size += len(out[-1])
                if size > limit:
                    break
            text = "\n\n".join(out)
        elif ext in ("html", "htm"):
            text = localfiles.html_text(data.decode("utf-8", "ignore"))
        elif ext in ("doc", "rtf", "odt"):   # textutil needs a file: a private one, deleted at once
            fd, tmp = tempfile.mkstemp(suffix="." + ext)
            try:
                os.write(fd, data)
                os.close(fd)
                text = localfiles.extract(Path(tmp), ext)
            finally:
                os.unlink(tmp)
        else:
            text = data.decode("utf-8", "ignore").lstrip("\ufeff")
    except Exception:
        return None
    return (text or "")[:limit] or None


def _local(con, item_id):
    from . import chat_tools, localfiles
    p = localfiles.path_of(con, item_id)
    if not p or localfiles.PRIVATE.search(str(p)) or not chat_tools.allowed_path(p):
        return None
    st = p.stat()
    if st.st_size > BYTES or getattr(st, "st_flags", 0) & localfiles.SF_DATALESS:   # in the cloud only: opening it would download it
        return None
    return of_bytes(p.read_bytes(), ext_of(p.name))


def _attached(con, att_id):
    from . import applemail, mailsync
    r = con.execute("SELECT a.name, a.graph_id, m.internet_message_id FROM mail_attachments a JOIN mail_messages m ON m.item_id=a.item_id WHERE a.id=?", (att_id,)).fetchone()
    if not r or ext_of(r["name"]) not in READS:
        return None
    n = re.match(r"am(\d+):", r["graph_id"] or "")
    got = applemail.attachment(r["internet_message_id"], r["name"], int(n.group(1)) - 1 if n else None)
    text = of_bytes(got[0], ext_of(r["name"])) if got else None
    return mailsync.mask(text, attachment=True) if text else None


def whole(con, ref, name, stored):
    """The whole text of a file by its reference (lf-, ma-, sp-<id>), when what is stored of it is not enough: a workbook, or a
    text that was cut or is missing. None when the stored text is the best there is. A SharePoint file is read from a copy of
    the same name on this Mac or in the mail, because SleePO does not download files."""
    if not (ext_of(name) in SHEETS or len(stored or "") >= CUT or not (stored or "").strip()):
        return None
    k, _, n = (ref or "").partition("-")
    if not n.isdigit():
        return None
    try:
        if k == "lf":
            return _local(con, int(n))
        if k == "ma":
            try:
                t = _attached(con, int(n))
            except Exception:   # Apple Mail's store cannot be read from here: a copy on this Mac may do
                t = None
            return t or _copy(con, name, skip=("ma", int(n)))
        if k == "sp":
            return _copy(con, name)
    except Exception:   # no access, a damaged file: what is stored stands
        return None
    return None


def _copy(con, name, skip=None):
    """The newest file of exactly this name on this Mac, else attached to an email SleePO holds."""
    for r in con.execute("SELECT id FROM items WHERE source_id='local' AND kind='doc' AND lower(subject)=lower(?) ORDER BY ts DESC LIMIT 2", (name,)).fetchall():
        t = _local(con, r[0])
        if t:
            return t
    for r in con.execute("SELECT a.id FROM mail_attachments a JOIN mail_messages m ON m.item_id=a.item_id WHERE lower(a.name)=lower(?) "
                         "ORDER BY COALESCE(m.received_at, m.sent_at) DESC LIMIT 2", (name,)).fetchall():
        if skip != ("ma", r[0]):
            try:
                t = _attached(con, r[0])
            except Exception:
                t = None
            if t:
                return t
    return None


# ------------------------------------------------------------------------------------------------ files stored as they were read before
REPAIRED = "filetext_workbooks"   # settings row: the files already read again
OLD = ("(lower({n}) LIKE '%.xls_' AND instr(text, char(9)) = 0 OR lower({n}) LIKE '%.docx' AND instr(text, char(10)) = 0 "
       "OR lower({n}) LIKE '%.pptx' AND text NOT LIKE '--- slide%')")


def repair(con, log=print, limit=250):
    """Office files stored before 24 Dec 2026: workbooks held only their words, Word and PowerPoint files were one long line
    with "&amp;" in it. Each is read again once from the original; where that is gone, the marks at least become the letters
    they stand for. Runs with the file scan; does nothing once they are done. A file that says no more than it did keeps
    its card; one with more in it now (a workbook's figures, a deck's charts and notes) gets a new one."""
    import html
    import json
    from . import db, doccards, localfiles
    words = lambda t: len(re.findall(r"\w+", t))
    done = set(json.loads(db.get_setting(con, REPAIRED) or "[]"))
    rows = [(f"lf-{r[0]}", r[1], r[2]) for r in con.execute(f"SELECT id, subject, text FROM items WHERE source_id='local' AND kind='doc' AND length(text) > 0 AND {OLD.format(n='subject')}")]
    rows += [(f"ma-{r[0]}", r[1], r[2]) for r in con.execute(f"SELECT id, name, text FROM mail_attachments WHERE length(text) > 0 AND {OLD.format(n='name')}")]
    todo = [x for x in rows if x[0] not in done][:limit]
    n = 0
    for ref, name, stored in todo:
        done.add(ref)
        text = (whole(con, ref, name, "") or html.unescape(stored))[:localfiles.MAX_TEXT]
        if text == stored:
            continue
        table = "items" if ref.startswith("lf-") else "mail_attachments"
        con.execute(f"UPDATE {table} SET text=? WHERE id=?", (text, int(ref[3:])))
        if words(text) <= 1.15 * words(html.unescape(stored)) and db.has_table(con, "doc_cards"):
            con.execute("UPDATE doc_cards SET text_hash=? WHERE doc_id=? AND text_hash=?", (doccards._hash(text), ref, doccards._hash(stored)))
        n += 1
    if todo:
        db.set_setting(con, REPAIRED, json.dumps(sorted(done)))
        con.commit()
        log(f"Office files read again as they are written: {n} of {len(todo)}")
    return n
