"""Facts with time: what SleePO holds as true about a person, a company, a bet or a topic, since when, from where and how
sure (review of 14 Dec 2026, DESIGN-MEMORY-REVIEW.md 4.3; the shape DESIGN-GRAPH-MEMORY.md 2.5 proposed).

Before this, a changed fact overwrote the old one in place (a title, a manager, a company, a deal stage), so nothing could
say what was true before, and packs could not tell a fresh fact from a stale one. Memory research keeps finding the same
failure: a changed fact retrieved in its old form (LongMemEval's "knowledge updates"; Zep/Graphiti keep two timelines for
this: when a fact held, and when the system learned and retired it).

A claim is (subject, attribute, value) with its sources, who said it, a label (confirmed, likely, unverified), when it
became true (valid_from, as best known), when it stopped (valid_to; none while current), when SleePO recorded it, and the
claim that replaced it. `put` writes only when the value changes, so a sync that learns nothing writes nothing (reads
never write). `current` and `as_of` read; `line` gives a pack the value with its date and label.

Written today by: the org chart and affiliations (people's title, manager, company, department, affiliation), bet status
writes (health and status line), and graph memory's topic rewrites (the summary). Retention: claims about a person follow
the person; a claim whose only sources were purged keeps its value with no sources (it is history, labelled as such).
"""
import json
from datetime import datetime, timezone

LABELS = ("confirmed", "likely", "unverified")
SCHEMA = """
CREATE TABLE IF NOT EXISTS claims (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  subject_type  TEXT NOT NULL,                 -- person | org | initiative | topic
  subject_id    INTEGER NOT NULL,
  attr          TEXT NOT NULL,                 -- title | manager | org | department | affiliation | health | status | summary
  value         TEXT NOT NULL,
  sources_json  TEXT,                          -- [{ref_type, ref_id}] (items, meetings, updates) or [] for a system of record
  said_by       TEXT,                          -- who asserted it: a person, 'org chart', 'Salesforce', 'SleePO'
  label         TEXT,                          -- confirmed | likely | unverified
  valid_from    TEXT,                          -- when it became true, as best known
  valid_to      TEXT,                          -- when it stopped being true; NULL while current
  recorded_at   TEXT NOT NULL,                 -- when SleePO learned it
  superseded_by INTEGER REFERENCES claims(id)
);
CREATE INDEX IF NOT EXISTS claims_subject ON claims (subject_type, subject_id, attr, valid_to);
"""


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ensure_schema(con):
    con.executescript(SCHEMA)


def _has(con):
    return bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='claims'").fetchone())


def put(con, subject_type, subject_id, attr, value, sources=(), said_by=None, label="confirmed", valid_from=None):
    """Record that attr is now value. Unchanged: nothing written, returns the current claim's id. Changed: the current
    claim ends (valid_to) and points at the new one. None or '' as value ends the current claim without a new one."""
    if not _has(con):
        ensure_schema(con)
    value = None if value is None else str(value).strip()
    label = label if label in LABELS else "unverified"
    cur = con.execute("SELECT * FROM claims WHERE subject_type=? AND subject_id=? AND attr=? AND valid_to IS NULL ORDER BY id DESC LIMIT 1",
                      (subject_type, subject_id, attr)).fetchone()
    if cur and value and cur["value"] == value:
        return cur["id"]
    if not cur and not value:
        return None
    now = _now()
    new_id = None
    if value:
        new_id = con.execute("INSERT INTO claims (subject_type, subject_id, attr, value, sources_json, said_by, label, valid_from, recorded_at) "
                             "VALUES (?,?,?,?,?,?,?,?,?)",
                             (subject_type, subject_id, attr, value, json.dumps(list(sources or [])), said_by, label, valid_from or now, now)).lastrowid
    if cur:
        con.execute("UPDATE claims SET valid_to=?, superseded_by=? WHERE id=?", (valid_from or now, new_id, cur["id"]))
    return new_id


def current(con, subject_type, subject_id):
    """{attr: claim row as dict} for what holds now."""
    if not _has(con):
        return {}
    return {r["attr"]: dict(r) for r in con.execute("SELECT * FROM claims WHERE subject_type=? AND subject_id=? AND valid_to IS NULL",
                                                    (subject_type, subject_id))}


def as_of(con, subject_type, subject_id, when):
    """{attr: value} that held at `when` (ISO)."""
    if not _has(con):
        return {}
    out = {}
    for r in con.execute("SELECT attr, value FROM claims WHERE subject_type=? AND subject_id=? AND valid_from<=? "
                         "AND (valid_to IS NULL OR valid_to>?) ORDER BY valid_from", (subject_type, subject_id, when, when)):
        out[r["attr"]] = r["value"]
    return out


def history(con, subject_type, subject_id, attr=None):
    if not _has(con):
        return []
    q = "SELECT * FROM claims WHERE subject_type=? AND subject_id=?" + (" AND attr=?" if attr else "") + " ORDER BY valid_from, id"
    return [dict(r) for r in con.execute(q, (subject_type, subject_id, *([attr] if attr else [])))]


def line(claim, what=None):
    """'title: VP Engineering (since 3 Oct, confirmed)' for a pack, or '' for none."""
    if not claim:
        return ""
    d = (claim.get("valid_from") or claim.get("recorded_at") or "")[:10]
    try:
        when = datetime.fromisoformat(d).strftime("%-d %b %Y") if d else ""
    except ValueError:
        when = d
    bits = [x for x in (f"since {when}" if when else "", claim.get("label") or "", f"said by {claim['said_by']}" if claim.get("said_by") else "") if x]
    return f"{what or claim['attr']}: {claim['value']}" + (f" ({', '.join(bits)})" if bits else "")


def changed_lines(con, subject_type, subject_id, since):
    """What changed about a subject since `since`: 'title: was X, now Y (5 Dec)' lines, for packs that should say so."""
    out = []
    for r in history(con, subject_type, subject_id):
        if r["valid_to"] and r["valid_to"] >= since and r["superseded_by"]:
            new = con.execute("SELECT value, valid_from FROM claims WHERE id=?", (r["superseded_by"],)).fetchone()
            if new:
                out.append(f"{r['attr']}: was {r['value']}, now {new['value']} ({(new['valid_from'] or '')[:10]})")
    return out


def record_person(con, pid, said_by="org chart"):
    """The person row's work facts as claims (title, manager, company, department, affiliation). Called where those fields
    are written (orgchart, affiliations, the profile) and by the backfill; writes only what changed."""
    p = con.execute("SELECT p.*, m.name AS manager_name, o.name AS org_name FROM people p LEFT JOIN people m ON m.id=p.manager_id "
                    "LEFT JOIN orgs o ON o.id=p.org_id WHERE p.id=?", (pid,)).fetchone()
    if not p:
        return
    for attr, value in (("title", p["title"] or p["role"]), ("manager", p["manager_name"]), ("org", p["org_name"]),
                        ("department", p["department"]), ("affiliation", p["affiliation"])):
        put(con, "person", pid, attr, value, said_by=said_by, label="confirmed")


def backfill(con, log=print):
    """Claims for what is held today, where none exists yet (valid_from unknown: recorded now)."""
    ensure_schema(con)
    n = 0
    for (pid,) in con.execute("SELECT id FROM people WHERE is_me=0").fetchall():
        before = con.total_changes
        record_person(con, pid, said_by="org chart")
        n += 1 if con.total_changes > before else 0
    for ini in con.execute("SELECT id FROM initiatives").fetchall():
        u = con.execute("SELECT * FROM initiative_updates WHERE initiative_id=? AND COALESCE(discarded,0)=0 ORDER BY drafted_at DESC LIMIT 1",
                        (ini["id"],)).fetchone()
        if u:
            record_status(con, ini["id"], u)
    con.commit()
    log(f"claims: {n} people recorded; bets' latest statuses recorded")
    return n


def record_status(con, ini_id, u):
    """A bet status written (initiative_updates row u): its health and status line as claims, from its sources."""
    srcs = json.loads(u["sources"] or "[]") if u["sources"] else []
    when = u["drafted_at"]
    put(con, "initiative", ini_id, "health", u["health"], sources=srcs, said_by="SleePO", label="likely", valid_from=when)
    put(con, "initiative", ini_id, "status", u["status_line"], sources=srcs, said_by="SleePO", label="likely", valid_from=when)
