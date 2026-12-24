"""Open a new message in Outlook for Mac, filled in (Sam, 28 Oct 2026: "open in Outlook desktop rather than the web app").

Until IT approves SleePO's Outlook access (outlook_drafts.py, 22 Oct 2026), Open in Outlook could not save a real draft and
fell back to Outlook on the web's compose page. This opens the desktop app instead: an Outlook template (.emltpl) handed to
Outlook itself (`open -a`), whatever the Mac's default mail app is. Outlook opens it as a new message with To, Cc, Subject and
the text in the user's own font (outlook_format.py); Sam sends it or not. Until 22 Dec 2026 it was a mailto: link, which
carries plain text only, so the font was not his; that is still what opens when the template cannot be. Like the web fallback
it is a new message, not a reply in the email's thread. Nothing is sent from here.

The template holds the email's text: it is written to a private temporary folder and deleted two minutes later."""
import re
import shutil
import subprocess
import tempfile
import threading
import time
from email.message import EmailMessage
from email.policy import SMTP
from pathlib import Path
from urllib.parse import quote

APP = Path("/Applications/Microsoft Outlook.app")
ADDR = re.compile(r"[^@\s,;<>\"']+@[^@\s,;<>\"']+\.[A-Za-z]{2,}")


FOLDER = "sleepo-outlook-"
KEEP_S = 120   # Outlook reads the template when it opens it, a cold start included


def clean(xs):
    return [x.strip() for x in (xs or []) if isinstance(x, str) and ADDR.fullmatch(x.strip())]


def template(to, cc, subject, body):
    """The new message as an Outlook template: only real addresses, the subject on one line (so nothing can add headers)."""
    from . import outlook_format
    m = EmailMessage(policy=SMTP)
    m["Subject"] = " ".join((subject or "").split())[:250]
    if clean(to):
        m["To"] = ", ".join(clean(to))
    if clean(cc):
        m["Cc"] = ", ".join(clean(cc))
    m["X-Unsent"] = "1"   # a message to write, not one received
    m.set_content(f"<html><body>{outlook_format.to_html((body or '')[:20000])}</body></html>", subtype="html")
    return m.as_bytes()


def _sweep():
    """Folders a stopped server left behind."""
    for d in Path(tempfile.gettempdir()).glob(FOLDER + "*"):
        try:
            if time.time() - d.stat().st_mtime > 5 * KEEP_S:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass


def url(to, cc, subject, body):
    """The mailto: link: only real addresses, the subject and text percent-encoded (so nothing can add headers)."""
    parts = [f"cc={quote(','.join(clean(cc)), safe='@,')}"] if clean(cc) else []
    parts += [f"subject={quote((subject or '')[:250], safe='')}", f"body={quote((body or '')[:20000], safe='')}"]
    return "mailto:" + ",".join(quote(a, safe="@") for a in clean(to)) + "?" + "&".join(parts)


def compose(to, cc, subject, body):
    if not APP.is_dir():
        raise FileNotFoundError("Outlook for Mac is not installed")
    _sweep()
    folder = None
    try:
        folder = Path(tempfile.mkdtemp(prefix=FOLDER))   # readable by this user only
        path = folder / "New email.emltpl"
        path.write_bytes(template(to, cc, subject, body))
        subprocess.run(["open", "-a", str(APP), str(path)], check=True, timeout=15, capture_output=True)
        t = threading.Timer(KEEP_S, shutil.rmtree, args=(folder,), kwargs={"ignore_errors": True})
        t.daemon = True
        t.start()
    except subprocess.TimeoutExpired:   # Outlook may still be opening it: a second message would be a duplicate
        raise
    except Exception:
        if folder:
            shutil.rmtree(folder, ignore_errors=True)
        subprocess.run(["open", "-a", str(APP), url(to, cc, subject, body)], check=True, timeout=15, capture_output=True)
