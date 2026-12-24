"""Document previews inside the app, like Finder's Quick Look.

- Local PDFs and images: the file itself (the browser's own viewer).
- Local Office files (docx, pptx, xlsx, keynote…): macOS Quick Look renders an HTML preview bundle (qlmanage -p); it is
  served from a cache folder and shown in a sandboxed frame with no network access.
- Thumbnails for the list: qlmanage -t, cached.
- SharePoint / OneDrive Office files: Office for the web's embed view (best effort; needs the browser signed in to M365).
- Email attachments (Sam, 7 Dec 2026: "it should open in documents ... where I could preview it"): the original is read
  from Apple Mail per view (assist/applemail.py attachment) or from the stored copy when the Microsoft 365 pull kept one.
  A PDF or picture is served as it is; an Office file is written to a private temporary folder only while Quick Look
  renders it, then deleted, so what stays is the same derived preview as for a local file.
- Everything else falls back to the extracted text.

Only files Assist indexed can be previewed (ids resolve through the database, never a path from the request). Cloud-only
OneDrive files are not previewed (that would download them). The cache keeps derived copies, so entries older than
RETENTION_DAYS (assist/retention.py) are removed whenever a new one is made.
"""
import contextlib
import shutil
import subprocess
import tempfile
import time
import urllib.parse
from pathlib import Path

from .retention import RETENTION_DAYS

CACHE = Path.home() / "Library" / "Caches" / "Assist" / "previews"
IMAGE = {"png", "jpg", "jpeg", "gif", "webp", "svg", "heic"}
QUICKLOOK = {"doc", "docx", "rtf", "ppt", "pptx", "xls", "xlsx", "csv", "key", "pages", "numbers", "odt", "odp", "ods", "txt", "md"}
OFFICE_WEB = {"doc", "docx", "ppt", "pptx", "xls", "xlsx"}
TEXT_EXT = {"md", "markdown", "mdx", "txt", "text"}   # read as text, Markdown rendered (the app's DocViewer), never Quick Look's raw view
MISS_SECS = 300   # an original that is not there, or a preview that could not be made, is not looked for again for 5 minutes
HUNG_SECS = 86400   # a file Quick Look never finishes with: not for a day
_MISSES = {}   # key -> when it may be asked again


def _ext(name):
    return (name or "").rsplit(".", 1)[-1].lower() if "." in (name or "") else ""


def local_path(con, doc_id):
    if not doc_id.startswith("lf-") or not doc_id[3:].isdigit():
        return None
    from . import localfiles
    r = con.execute("SELECT payload FROM items WHERE id=? AND source_id='local'", (int(doc_id[3:]),)).fetchone()
    if r and '"cloud_only": true' in (r["payload"] or ""):
        return None
    return localfiles.path_of(con, int(doc_id[3:]))


def _attachment_row(con, doc_id):
    """The mail_attachments row behind an "ma-<id>" document, with its message's Message-ID, or None."""
    if not doc_id.startswith("ma-") or not doc_id[3:].isdigit():
        return None
    # a file Sam added to an email (links.add_file, kind 'added') is kept as text only: it has no original to preview
    return con.execute("SELECT a.id, a.item_id, a.name, a.content_type, a.path, a.graph_id, m.internet_message_id FROM mail_attachments a "
                       "JOIN mail_messages m ON m.item_id=a.item_id WHERE a.id=? AND a.is_inline=0 AND COALESCE(a.kind, '') <> 'added'",
                       (int(doc_id[3:]),)).fetchone()


def _missed(key):
    """True while a miss recorded for this key is recent (a list's thumbnails and live reloads ask again and again)."""
    return time.time() < _MISSES.get(key, 0)


def _miss(key, secs=MISS_SECS):
    now = time.time()
    for k in [k for k, t in _MISSES.items() if now >= t]:
        _MISSES.pop(k, None)
    _MISSES[key] = now + secs


def _quick_look(args, d, timeout):
    """Run Quick Look into the folder d. True unless it never finished (24 Dec 2026: one deck kept it for the whole 30 s, the
    request failed, and every visit to Documents waited for it again)."""
    try:
        subprocess.run(["qlmanage", *args], capture_output=True, timeout=timeout)
        return True
    except subprocess.TimeoutExpired:
        _miss(("made", str(d)), HUNG_SECS)
        return False


def attachment_mode(name, has_source):
    """How an email attachment can be previewed, from its name alone (no Apple Mail read: the list calls this per row)."""
    ext = _ext(name)
    if not has_source or ext in TEXT_EXT:   # a text file reads as text, rendered
        return None
    return "pdf" if ext == "pdf" else "image" if ext in IMAGE else "quicklook" if ext in QUICKLOOK else None


def attachment_bytes(con, doc_id):
    """(bytes, name, content type) of an email attachment's original, or None when it is not on this Mac."""
    a = _attachment_row(con, doc_id)
    if not a:
        return None
    if a["path"]:   # a copy the Microsoft 365 pull stored (assist/mailsync.py)
        from . import mailsync
        f = (mailsync.attachments_dir() / a["path"]).resolve()
        if mailsync.attachments_dir().resolve() in f.parents and f.is_file():
            return f.read_bytes(), a["name"], a["content_type"] or "application/octet-stream"
    if not a["internet_message_id"]:
        return None
    from . import applemail
    gid = a["graph_id"] or ""
    index = int(gid[2:].split(":", 1)[0]) if gid.startswith("am") and gid[2:].split(":", 1)[0].isdigit() else None
    key = ("original", a["internet_message_id"], a["name"], index)
    if _missed(key):
        return None
    try:
        hit = applemail.attachment(a["internet_message_id"], a["name"], index)
    except Exception:   # no Full Disk Access, Mail's store moved, an unreadable file
        hit = None
    if not hit:
        _miss(key)
    return (hit[0], a["name"], hit[1] or a["content_type"] or "application/octet-stream") if hit else None


def attachment_present(con, doc_id):
    """Whether an email attachment's original can be served now (the Documents pane offers Preview and Download only then).
    The same read as serving it, so the two never disagree; a miss is remembered for MISS_SECS."""
    return attachment_bytes(con, doc_id) is not None


@contextlib.contextmanager
def _materialised(con, doc_id):
    """A file Quick Look can open: a local file as it is, an email attachment written to a private temporary folder that
    is deleted as soon as the preview is made. Yields None when there is no file."""
    if doc_id.startswith("lf-"):
        yield local_path(con, doc_id)
        return
    hit = attachment_bytes(con, doc_id)
    if not hit:
        yield None
        return
    folder = Path(tempfile.mkdtemp(prefix="assist-att-"))   # 0700, this user only
    try:
        # a fixed name: the sender chooses the attachment's name ("..", 300 characters), Quick Look needs only the extension
        ext = _ext(hit[1])
        f = folder / ("attachment." + ext if ext.isalnum() and len(ext) <= 10 else "attachment")
        f.write_bytes(hit[0])
        yield f
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _cache_slot(con, doc_id, kind):
    """Cache folder for one file version: a local file by its modified time; an attachment never changes."""
    if doc_id.startswith("ma-"):
        return CACHE / f"{doc_id}-{kind}" if _attachment_row(con, doc_id) else None
    p = local_path(con, doc_id)
    return _slot(doc_id, p, kind) if p else None


def mode(con, doc_id, name=None, url=None):
    """How the app can preview this document: pdf | image | quicklook | office-web | text."""
    if doc_id.startswith("ma-"):
        a = _attachment_row(con, doc_id)
        return attachment_mode(a["name"], bool(a["path"] or a["internet_message_id"])) if a else None
    p = local_path(con, doc_id) if doc_id.startswith("lf-") else None
    ext = _ext(p.name if p else name)
    if p:
        if ext == "pdf":
            return "pdf"
        if ext in IMAGE:
            return "image"
        if ext in QUICKLOOK:
            return "quicklook"
    if doc_id.startswith("sp-") and ext in OFFICE_WEB and url:
        return "office-web"
    return "text"


def office_embed(url):
    """Office for the web embed URL for a SharePoint/OneDrive file path."""
    u = urllib.parse.urlsplit(url)
    parts = [p for p in u.path.split("/") if p]
    if len(parts) < 3 or parts[0] not in ("sites", "personal"):
        return None
    site = f"/{parts[0]}/{parts[1]}"
    src = urllib.parse.quote(urllib.parse.unquote(u.path))
    return f"{u.scheme}://{u.netloc}{site}/_layouts/15/WopiFrame.aspx?sourcedoc={src}&action=embedview"


def _prune():
    cutoff = time.time() - RETENTION_DAYS * 86400
    if CACHE.exists():
        for d in CACHE.iterdir():
            try:
                if d.stat().st_mtime < cutoff:
                    shutil.rmtree(d, ignore_errors=True) if d.is_dir() else d.unlink()
            except OSError:
                pass


def _slot(doc_id, p, kind):
    """Cache folder for one file version (re-rendered when the file changes)."""
    return CACHE / f"{doc_id}-{int(p.stat().st_mtime)}-{kind}"


def thumbnail(con, doc_id, size=480):
    d = _cache_slot(con, doc_id, f"t{size}")
    if not d:
        return None
    hit = list(d.glob("*.png")) if d.exists() else []
    if hit:
        return hit[0]
    if _missed(("made", str(d))):
        return None
    with _materialised(con, doc_id) as p:
        if not p:
            _miss(("made", str(d)))
            return None
        d.mkdir(parents=True, exist_ok=True)
        _prune()
        if not _quick_look(["-t", "-s", str(size), "-o", str(d), str(p)], d, 12):
            return None
    hit = list(d.glob("*.png"))
    if not hit:
        _miss(("made", str(d)))
    return hit[0] if hit else None


def quicklook(con, doc_id):
    """The Quick Look HTML preview bundle folder for a local Office file or an email attachment (contains Preview.html)."""
    d = _cache_slot(con, doc_id, "ql")
    if not d:
        return None
    hit = list(d.glob("*.qlpreview")) if d.exists() else []
    if hit and (hit[0] / "Preview.html").exists():
        return hit[0]
    if _missed(("made", str(d))):
        return None
    with _materialised(con, doc_id) as p:
        if not p:
            _miss(("made", str(d)))
            return None
        d.mkdir(parents=True, exist_ok=True)
        _prune()
        if not _quick_look(["-p", "-o", str(d), str(p)], d, 60):
            return None
    hit = list(d.glob("*.qlpreview"))
    if not (hit and (hit[0] / "Preview.html").exists()):
        _miss(("made", str(d)))
        return None
    return hit[0]
