"""How fresh each source is: the one definition the Today widget, the Sources page, each source's page and the daily brief
all use, so they cannot disagree.

A stream (sources row, e.g. outlook.inbox) is
  off      the connector cannot be read: a current problem in assist/connections.py stopped its latest pull (labelled
           Sign-in needed, No access…, aged from its last complete pull), health broken/planned, or the note says so
  unknown  never pulled
  stale    last successful pull older than how often it is meant to update (MAX_AGE_HOURS)
  capped   pulled recently, but a search limit was hit or the pull was partial
  fresh    pulled recently and complete
A system (Outlook, SharePoint…) takes the worst state of its streams and the age of its oldest stream.
Computed at request time from sources.last_pull_at, never from a stored health that does not age.
"""
import re
from datetime import datetime, timezone

from . import org

# How old each source may get before it counts as stale, by how often it is meant to update (hours). None = never stale.
# Salesforce is pulled weekly by design (settings salesforce_every_days, see api.salesforce_due): its limit follows that setting.
MAX_AGE_HOURS = {"granola": 6, "local": 6, "calendar": 30, "outlook.inbox": 30, "outlook.sent": 30, "teams": 30, "slack": 30,
                 "sharepoint": 30, "acme-kb": 24 * 8, "public-docs": 24 * 8, "roadmap": None}
DEFAULT_MAX_AGE = 30
WORST_FIRST = ["stale", "off", "capped", "unknown", "fresh"]
LABEL = {"fresh": "Up to date", "stale": "Stale", "off": "Not connected", "capped": "Capped", "unknown": "Not pulled yet"}
ISSUE_LABEL = {"signin": "Sign-in needed", "access": "No access", "app": "Not running", "unreachable": "Not answering"}   # connections.BAD kinds
# how the latest pull really ran, from pulls.agent
VIA = [(r"mail-local", "Apple Mail"), (r"mail-full|mail-envelopes", "Microsoft 365"), (r"calendar-local", "Calendar.app")]


_M365 = "Your sign-in to the Microsoft 365 connector in Claude"
_DISK = "Full Disk Access for SleePO (System Settings › Privacy & Security)"
# What each source is, how it is read and what it needs, in plain words: the end of a source's own page. Written here, not in
# the database (24 Dec 2026: the rows still said mail text is "never stored" and Slack "works in interactive sessions"). A
# source not named here says what its own import wrote.
ABOUT = {
    "granola": ("Your meetings' notes and transcripts from Granola's API, every 30 minutes. Pictures of what was shown on screen come through "
                "SleePO's own Granola sign-in.", "Your Granola key, kept in this Mac's Keychain"),
    "outlook": ("Inbox and Sent, read from Apple Mail on this Mac every 30 minutes and while the Inbox is open. Read only: nothing is moved, marked "
                "or sent. The text of the messages is kept on this Mac, for as long as the retention period says. If Apple Mail cannot be read, the "
                "morning refresh uses Claude's Microsoft 365 connector.", _DISK),
    "calendar": ("Read from Calendar.app on this Mac at every refresh: two weeks back and two months ahead, with your own answers to invitations. "
                 "Without it, the morning refresh uses Claude's Microsoft 365 connector.", _DISK),
    "teams": ("Chats and channels through Claude's Microsoft 365 connector, read only, each morning and when you press Check messages: every message "
              "since the last pull, word for word, and the files shared in chats.", _M365),
    "slack": ("Direct messages and the channels you follow through Claude's Slack connector, read only, each morning and when you press Check "
              "messages: every message since the last pull, word for word.", "Your sign-in to the Slack connector in Claude"),
    "sharepoint": ("What changed in your own files and in documents about your initiatives and products, through Claude's Microsoft 365 connector, "
                   "read only, each morning. The recent ones are read in full; the files stay where they are.", _M365),
    "local": ("Office files, PDFs and text files in Downloads, Desktop and Documents, at every refresh: name, folder and date, and the text of the "
              "recent ones. Code, private folders and files that are only in the cloud are left out.", "Nothing: the files are on this Mac"),
}


def about(system):
    """{"how", "auth"} of a source, or {} for one whose own import describes it."""
    x = ABOUT.get(system)
    if system == "salesforce":
        c = str((org.section("crm") or {}).get("connector") or "CRM").replace("_", " ")
        return {"how": f"Companies and deals through Claude's {c} connector, read only, once a week. Never contacts, phone numbers or notes.",
                "auth": f"Your sign-in to the {c} connector in Claude"}
    kb = org.section("kb") or {}
    if any(r.get("source") == system for r in kb.get("repos") or []):   # the company's knowledge base and product docs (kb_sync)
        c = kb.get("connector") or "knowledge base"
        return {"how": f"Every note, through Claude's {c} connector, read only, once a week. A note taken out there goes here too.",
                "auth": f"Your sign-in to the {c} connector in Claude"}
    return {"how": x[0], "auth": x[1]} if x else {}


def _age_hours(iso, now):
    if not iso:
        return None
    try:
        t = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return (now - (t if t.tzinfo else t.replace(tzinfo=timezone.utc))).total_seconds() / 3600
    except ValueError:
        return None


def _max_age(con):
    ages = dict(MAX_AGE_HOURS)
    r = con.execute("SELECT value FROM settings WHERE key='salesforce_every_days'").fetchone()
    try:
        days = float(r["value"]) if r and r["value"] else 7
    except ValueError:
        days = 7
    ages["salesforce"] = days * 24 + 24   # one day's grace for the morning it falls due
    return ages


def streams(con, now=None):
    """One row per source stream."""
    now = now or datetime.now(timezone.utc)
    limits = _max_age(con)
    try:   # a connector that needs a new sign-in, or a local import without access (assist/connections.py)
        from . import connections
        stopped = connections.affected_sources(con, now)
    except Exception:
        stopped = {}
    out = []
    for r in con.execute("SELECT id, system, name, health, last_pull_at, note FROM sources ORDER BY sort, id"):
        latest = con.execute("SELECT agent, complete FROM pulls WHERE source_id=? AND agent NOT IN ('claude-code (prototype)', 'importer') "
                             "ORDER BY finished_at DESC, id DESC LIMIT 1", (r["id"],)).fetchone()   # the importer's re-reads say nothing here
        age = _age_hours(r["last_pull_at"], now)
        limit = limits.get(r["id"], DEFAULT_MAX_AGE)
        health, note = (r["health"] or "").lower(), r["note"] or ""
        # what an earlier, partial attempt wrote down is over once a pull has read the source to its end (23 Dec 2026: Teams
        # said "18-21 Dec not read" with those days in: the retry's note outlived the pull that worked)
        if health in ("capped", "partial") and latest and latest["complete"]:
            health, note = "ok", ""
        issue = stopped.get(r["id"])
        if issue:   # 17 Nov 2026: Teams said Up to date for 11 days while every pull failed (a failed pull moves last_pull_at)
            state, note = "off", issue["headline"]
            ok = next((a["last_ok"] for a in issue["affected"] if a["id"] == r["id"]), None)
            age = _age_hours(ok, now)   # the age of what was last read in full
        elif health in ("broken", "planned") or re.search(r"not authenticated|not connected|cannot", note, re.I):
            state = "off"
        elif age is None:
            state = "unknown"
        elif limit is not None and age > limit:
            state = "stale"
        elif health in ("capped", "partial"):
            state = "capped"
        else:
            state = "fresh"
        via = next((v for pat, v in VIA if latest and re.search(pat, latest["agent"] or "")), None)
        out.append({"id": r["id"], "system": r["system"], "name": r["name"], "last": r["last_pull_at"],
                    "age_hours": round(age, 1) if age is not None else None, "max_age_hours": limit,
                    "state": state, "label": ISSUE_LABEL.get(issue["kind"], LABEL[state]) if issue else LABEL[state], "note": note, "via": via,
                    "issue": issue["key"] if issue else None})
    return out


def systems(con, now=None):
    """One row per system (as the Sources page groups them): worst state of its streams, and the age of the oldest stream in
    that state (28 Oct 2026: SharePoint said "Stale · 20 d ago" from the roadmap workbook, which never goes stale, while its
    documents were 6 days old)."""
    by = {}
    for s in streams(con, now):
        by.setdefault(s["system"], []).append(s)
    out = {}
    for sysid, rows in by.items():
        state = min((r["state"] for r in rows), key=WORST_FIRST.index)
        worst = [r for r in rows if r["state"] == state]
        ages = [r["age_hours"] for r in worst if r["age_hours"] is not None]
        lasts = [r["last"] for r in worst if r["last"]]
        label = next((r["label"] for r in worst if r.get("issue")), LABEL[state])
        out[sysid] = {"state": state, "label": label, "issue": next((r["issue"] for r in worst if r.get("issue")), None),
                      "age_hours": max(ages) if ages else None, "last": min(lasts) if lasts else None,
                      "via": " + ".join(dict.fromkeys(r["via"] for r in rows if r["via"])) or None,
                      "streams": rows, "note": "\n".join(f"{r['name']}: {r['label']}" + (f" · {r['note']}" if r["note"] else "") for r in rows)}
    return out
