"""An email's plain draft text as Outlook writes it: the user's own default font, and an empty line between paragraphs
(Sam, 22 Dec 2026: "when I ... copy emails and then paste them into Outlook, it doesn't preserve the paragraph spacing ...
Open in Outlook ... doesn't use the same as my default font").

Outlook for Mac's settings cannot be read, so the default font is the one most of the user's own recent sent emails were
written in (read from Apple Mail, kept in memory for half a day, never stored). Settings `outlook_font` ("Calibri|11pt")
overrides it. Used by Open in Outlook (outlook_desktop.py, outlook_drafts.py), the Outlook pane, and, through
GET /api/outlook/font, Copy in the app (assist-web/src/lib/outlook.ts, which builds the same markup)."""
import html
import re
import time
from collections import Counter

DEFAULT = ("Aptos, Arial, Helvetica, sans-serif", "12pt")   # Outlook's own default
KEEP_S = 12 * 3600
RETRY_S = 600         # nothing found (Mail not readable yet): look again sooner
LOOK_AT = 20          # newest sent emails read
_cache = {"at": 0.0, "font": None, "found": False}

QUOTED = re.compile(r"(?i)id=\"?(?:divRplyFwdMsg|mail-editor-reference|appendonsend)|border-top:\s*solid|<blockquote")
STYLE = re.compile(r"(?i)<(?:div|p|span|li)\b[^>]*?\bstyle=(\"[^\"]*\"|'[^']*')")
FAMILY = re.compile(r"[\w ,'\-]{2,200}")
SIZE = re.compile(r"\d{1,2}(?:\.\d+)?(?:pt|px)")


def _clean(family, size):
    """(family, size) safe to put in a style attribute, or None."""
    family, size = (family or "").replace('"', "'").strip(), (size or "").strip()
    return (family, size) if FAMILY.fullmatch(family) and SIZE.fullmatch(size) else None


def font_of(body):
    """The (family, size) most of an email's own text is in (what it quotes left out), or None."""
    start = (body or "").lower().find("<body")
    own = QUOTED.split((body or "")[max(start, 0):], maxsplit=1)[0]
    seen = Counter()
    for m in STYLE.finditer(own):
        style = html.unescape(m.group(1)[1:-1])
        fam, size = re.search(r"(?i)font-family:\s*([^;]+)", style), re.search(r"(?i)font-size:\s*([^;]+)", style)
        got = _clean(fam.group(1), size.group(1)) if fam and size else None
        if got:
            seen[got] += 1
    return seen.most_common(1)[0][0] if seen else None


def _detect(con):
    from . import applemail
    seen = Counter()
    for r in con.execute("SELECT internet_message_id FROM mail_messages WHERE folder='sentitems' AND internet_message_id IS NOT NULL "
                         "ORDER BY sent_at DESC LIMIT ?", (LOOK_AT,)).fetchall():
        try:
            got = font_of(applemail.html_body(r[0]))
        except applemail.NoAccess:
            return None
        except Exception:   # one unreadable email
            continue
        if got:
            seen[got] += 1
    top = seen.most_common(1)
    return top[0][0] if top and top[0][1] >= 3 else None   # one odd email is not a default


def font():
    """(family, size) of the user's default Outlook font. Reads only."""
    if _cache["font"] and time.time() - _cache["at"] < (KEEP_S if _cache["found"] else RETRY_S):
        return _cache["font"]
    from . import db
    got = None
    try:
        con = db.connect()
        try:
            got = _clean(*((db.get_setting(con, "outlook_font") or "|").split("|") + [""])[:2]) or _detect(con)
        finally:
            con.close()
    except Exception:   # never in the way of opening an email
        got = None
    _cache.update(at=time.time(), font=got or DEFAULT, found=bool(got))
    return _cache["font"]


def to_html(text, of=None):
    """Plain draft text as Outlook's own markup: a div per line, an empty one for an empty line, each with the font."""
    family, size = of or font()
    style = f"font-family: {family}; font-size: {size}; color: rgb(0, 0, 0);"
    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").strip("\n").rstrip().split("\n")
    return "".join(f'<div style="{style}">{html.escape(ln.rstrip()) if ln.strip() else "<br>"}</div>' for ln in lines)
