"""The reply Sam is working on for an email, kept so it survives leaving the email (Sam, 22 Oct 2026: a draft taken back from
the chat with Use in reply, or his own edits in the composer, came back as the old recommended reply after navigating away).

One row per email: the text in the Inbox's composer, its reply mode, and where it last came from (chat: Use in reply; edit:
Sam typing or a regenerate). The composer loads it ahead of the recommended reply (assist/replies.py predraft). Email-derived
text: kept RETENTION_DAYS (assist/retention.py), like the pre-drafts. Nothing is sent.

How it is answered is kept with it (reply, reply all, forward; who a forward goes to): a text that comes without one, as a
version the chat wrote does, keeps the mode the reply had, else the recommended reply's (23 Dec 2026: a reply-all changed in
Ask SleePO came back as Reply, dropping everyone on copy).
"""
import json
from datetime import datetime, timedelta, timezone

from . import db
from .retention import RETENTION_DAYS

SCHEMA = """CREATE TABLE IF NOT EXISTS reply_working (
  item_id    INTEGER PRIMARY KEY,   -- the email being answered
  body       TEXT NOT NULL,
  mode       TEXT,                  -- reply | replyall | followup | forward
  source     TEXT,                  -- chat (Use in reply) | edit (the composer) | generated (a draft he asked for, kept by the job)
  updated_at TEXT NOT NULL,
  recipients TEXT                   -- JSON: who a forward goes to, or the names added to Cc
)"""
MODES = ("reply", "replyall", "followup", "forward")


def ensure_schema(con):
    con.execute(SCHEMA)
    if "recipients" not in {r[1] for r in con.execute("PRAGMA table_info(reply_working)")}:
        con.execute("ALTER TABLE reply_working ADD COLUMN recipients TEXT")


def _cut():
    return (datetime.now(timezone.utc) - timedelta(days=RETENTION_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _list(text):
    try:
        v = json.loads(text or "[]")
    except ValueError:
        return []
    return [str(x) for x in v if str(x).strip()] if isinstance(v, list) else []


def _row(con, item_id):
    if not db.has_table(con, "reply_working"):
        return None
    r = con.execute("SELECT * FROM reply_working WHERE item_id=? AND updated_at >= ?", (item_id, _cut())).fetchone()
    return dict(r) if r else None


def _recommended(con, item_id):
    """How the recommended reply answers this email: (mode, recipients), or (None, [])."""
    if not db.has_table(con, "reply_predrafts"):
        return None, []
    r = con.execute("SELECT mode, recipients FROM reply_predrafts WHERE item_id=? AND status='ok'", (item_id,)).fetchone()
    return (r["mode"], _list(r["recipients"])) if r and r["mode"] in MODES else (None, [])


def _resolve(con, item_id, mode, recipients):
    """A kept mode and recipients, completed from the recommended reply where they are missing."""
    if mode in MODES and (recipients or mode != "forward"):
        return mode, recipients
    m, to = _recommended(con, item_id)
    if mode not in MODES:
        return m, recipients or to
    return mode, to if m == mode else recipients


def response(con, item_id):
    """How this email is being answered: {mode, recipients}, from the reply he is working on, else the recommended one. mode is
    None when neither says. Reads only."""
    r = _row(con, item_id) or {}
    mode, to = _resolve(con, item_id, r.get("mode"), _list(r.get("recipients")))
    return {"mode": mode, "recipients": to}


def get(con, item_id):
    """The reply he is working on, with its mode and recipients. Reads only: put() clears what is past RETENTION_DAYS."""
    r = _row(con, item_id)
    return dict(r, **response(con, item_id)) if r else None


def put(con, item_id, body, mode=None, source="edit", recipients=None):
    """Keep the text. mode or recipients None: as they were (a change between a forward and a reply starts a new list)."""
    from . import research
    ensure_schema(con)
    con.execute("DELETE FROM reply_working WHERE updated_at < ?", (_cut(),))
    if not (body or "").strip():
        con.execute("DELETE FROM reply_working WHERE item_id=?", (item_id,))
        research.drop(con, f"reply:{item_id}")   # back to the recommended reply, and to what that one rests on
    else:
        research.back_to(con, f"reply:{item_id}", body)
        was = response(con, item_id)
        new = mode if mode in MODES else was["mode"]
        if recipients is None:
            recipients = was["recipients"] if (new == "forward") == (was["mode"] == "forward") else []
        con.execute("INSERT INTO reply_working (item_id, body, mode, source, updated_at, recipients) VALUES (?,?,?,?,?,?) ON CONFLICT(item_id) DO UPDATE SET "
                    "body=excluded.body, mode=excluded.mode, source=excluded.source, updated_at=excluded.updated_at, recipients=excluded.recipients",
                    (item_id, body[:20000], new, source if source in ("chat", "edit", "generated") else "edit", db.now(),
                     json.dumps([str(x)[:200] for x in recipients[:20]])))
    con.commit()


def keep_result(con, j):
    """A finished writing run's text, kept as the reply he is working on, unless he changed the text while it was being written:
    then his stays and the job says so (held), and the page offers the new version beside it (23 Dec 2026: it was overwritten)."""
    now = _row(con, j["item_id"])
    if now and now["updated_at"] >= (j.get("asked_at") or "9"):
        mine = now["body"].strip()
        if mine != (j["body"] or "").strip() and mine not in {(j.get(k) or "").strip()[:20000] for k in ("kept", "current", "shown")}:
            return True
    put(con, j["item_id"], j["body"], j.get("mode"), "generated", j.get("add"))
    return False
