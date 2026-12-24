"""Reading the room: the dynamics between the user and the people they work with (DESIGN-DYNAMICS.md; Sam, 17 Dec 2026:
"how can we make SleePO more emotionally intelligent by understanding the company dynamics, politics?").

Phase 1, everything here is computed in code from what SleePO already holds, with no model call, and reads only:

- circle: who it covers first (the user's manager, peers, direct reports and the people with a profile, the hot list).
- stake: what a person owns and is measured on (title, the profile's Owns, the bets naming them).
- track_record: what they owed the user and how it went, only from items closed by evidence or by the user (never the
  22 Oct archive or an expiry, which say nothing about delivery), with the count and the window.
- reply_times: how fast they answer the user and the user them, by mail, against their own usual.
- escalations: threads where someone added the user's manager, or another participant's manager, or widened the thread.
- talk: their share of the talk in meetings with the user, and the user's share in those meetings.
- contact: the last direct contact and the usual gap (mail between them, a DM, a meeting they spoke in).
- consulted: for a bet, the people with a stake and whether the user has had direct contact with them about it lately.
- audience: for a draft, who is on it and how they relate to the user and to each other.

Every line describes behaviour with its count and window, never a feeling or a trait. Track records and the user's own
patterns are private: `block(purpose='drafts')` leaves them out, so no draft to anyone can carry them.
"""
import json
import re
from datetime import datetime, timedelta, timezone
from statistics import median

from . import profile

INVOLVED = ("from", "author", "speaker", "dm", "organizer", "to", "attendee", "cc", "invitee", "member", "owner", "shared")
MIN_RECORD = 3          # fewer things owed than this say nothing about a track record
MIN_REPLIES = 3
MAX_GAP_H = 24 * 14     # a reply after two weeks is a new conversation, not an answer
PREFIX = re.compile(r"^\s*((re|fw|fwd|aw|tr|wg|sv|antw)\s*:\s*)+", re.I)


def _now():
    return datetime.now(timezone.utc)


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _dt(s):
    if not s:
        return None
    s = s.strip().replace(" ", "T")
    if len(s) == 10:
        s += "T00:00:00Z"
    if not s.endswith("Z") and "+" not in s[10:]:
        s += "Z"
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def _shown(a="m"):
    from . import entities
    return entities.shown_sql(a)


def _has(con, t):
    return con.execute("SELECT 1 FROM sqlite_master WHERE name=?", (t,)).fetchone() is not None


def me(con):
    r = con.execute("SELECT id, manager_id, name FROM people WHERE is_me=1 ORDER BY id LIMIT 1").fetchone()
    return dict(r) if r else {"id": None, "manager_id": None, "name": ""}


def _internal_domains():
    from .entities import INTERNAL
    return INTERNAL


def is_internal(con, pid):
    from .entities import registrable
    dom = _internal_domains()
    addrs = [a for (a,) in con.execute("SELECT alias FROM people_aliases WHERE person_id=? AND alias LIKE '%@%'", (pid,))]
    if not addrs:
        p = con.execute("SELECT org_source, manager_id FROM people WHERE id=?", (pid,)).fetchone()
        return bool(p and (p["manager_id"] or (p["org_source"] or "") in ("orgchart", "bamboohr")))
    return any(registrable(a.split("@", 1)[1]) in dom for a in addrs)


# ---------------------------------------------------------------- who it covers
def relation(con, pid, m=None):
    """How a person relates to the user: manager | peer | report | team | colleague | external."""
    m = m or me(con)
    if not pid or pid == m["id"]:
        return "me"
    p = con.execute("SELECT id, manager_id FROM people WHERE id=?", (pid,)).fetchone()
    if not p:
        return "external"
    if pid == m["manager_id"]:
        return "manager"
    if p["manager_id"] and p["manager_id"] == m["id"]:
        return "report"
    if m["manager_id"] and p["manager_id"] == m["manager_id"]:
        return "peer"
    seen, cur = set(), p["manager_id"]
    while cur and cur not in seen:   # deeper in the user's organisation
        if cur == m["id"]:
            return "team"
        seen.add(cur)
        r = con.execute("SELECT manager_id FROM people WHERE id=?", (cur,)).fetchone()
        cur = r["manager_id"] if r else None
    return "colleague" if is_internal(con, pid) else "external"


REL_LABEL = {"manager": "your manager", "peer": "a peer (same manager as you)", "report": "reports to you", "team": "in your organisation",
             "colleague": "a colleague", "external": "outside the company", "me": "you"}


def label(rel, first=None):
    """How someone relates to the user, in words: 'your manager' for the app, "Sam's manager" for a prompt (first=name)."""
    if not first:
        return REL_LABEL.get(rel, rel)
    return {"manager": f"{first}'s manager", "peer": f"a peer of {first}'s (same manager)", "report": f"reports to {first}",
            "team": f"in {first}'s organisation", "colleague": "a colleague", "external": "outside the company", "me": first}.get(rel, rel)


def circle(con):
    """{person id: relation} for the people dynamics covers first: the user's manager, peers and direct reports, and
    everyone with a profile (the hot list). Settings `dynamics_people` (JSON list of names) adds people."""
    m = me(con)
    if not m["id"]:
        return {}
    ids = set()
    if m["manager_id"]:
        ids.add(m["manager_id"])
        ids |= {r[0] for r in con.execute("SELECT id FROM people WHERE manager_id=? AND COALESCE(active,1)=1", (m["manager_id"],))}
    ids |= {r[0] for r in con.execute("SELECT id FROM people WHERE manager_id=? AND COALESCE(active,1)=1", (m["id"],))}
    ids |= {r[0] for r in con.execute("SELECT id FROM people WHERE COALESCE(profile_md,'')!='' AND COALESCE(active,1)=1")}
    try:
        from . import db as _db
        extra = json.loads(_db.get_setting(con, "dynamics_people") or "[]")
    except Exception:
        extra = []
    for n in extra:
        r = con.execute("SELECT id FROM people WHERE lower(name)=lower(?)", (n,)).fetchone()
        if r:
            ids.add(r[0])
    ids.discard(m["id"])
    return {i: relation(con, i, m) for i in sorted(ids)}


# ---------------------------------------------------------------- stake
def _section(md, head):
    m = re.search(rf"(?ms)^##\s*{head}[^\n]*\n(.*?)(?=^##\s|\Z)", md or "")
    return re.sub(r"\s+", " ", m.group(1)).strip() if m else ""


def stake(con, pid):
    """What a person owns and is measured on: title, the profile's Owns, the bets naming them as key people."""
    p = con.execute("SELECT name, title, role, profile_md FROM people WHERE id=?", (pid,)).fetchone()
    if not p:
        return {}
    owns = _section(p["profile_md"], "Owns")
    bets = []
    for r in con.execute("SELECT name, key_people, owner FROM initiatives WHERE COALESCE(active,1)=1 AND merged_into IS NULL"):
        names = []
        try:
            names = json.loads(r["key_people"] or "[]")
        except ValueError:
            names = [x.strip() for x in (r["key_people"] or "").split(",")]
        if p["name"] in names or (r["owner"] or "") == p["name"]:
            bets.append(r["name"])
    return {"title": p["title"] or p["role"] or "", "owns": _cut(owns, 300), "bets": bets}


def _cut(t, n):
    t = re.sub(r"^\s*-\s*", "", t or "").replace(" - ", "; ")
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0].rstrip(",;:.") + " …"


def stake_line(s):
    bits = []
    if s.get("title"):
        bits.append(s["title"])
    if s.get("owns"):
        bits.append("owns: " + s["owns"])
    if s.get("bets"):
        bits.append("key person on: " + ", ".join(s["bets"]))
    return "; ".join(bits)


# ---------------------------------------------------------------- track record
def track_record(con, pid, days=120):
    """What this person owed the user in the window and how it went. Counts only items with real evidence: open, or
    closed as done by evidence or by the user; dropped, archived and expired items say nothing about delivery."""
    now = _now()
    since, today = _iso(now - timedelta(days=days)), now.strftime("%Y-%m-%d")
    rows = []
    for r in con.execute("SELECT id, title, due, status, closed_at, closed_by, origin_at, last_activity_at, created_at FROM loops "
                         "WHERE kind='waiting' AND person_id=? AND COALESCE(origin_at, created_at) >= ? AND dup_of IS NULL", (pid, since)):
        rows.append(("L", dict(r)))
    if _has(con, "tasks"):
        for r in con.execute("SELECT id, title, due, status, closed_at, closed_by, created_at, updated_at AS last_activity_at FROM tasks "
                             "WHERE parent_id IS NOT NULL AND owner_person_id=? AND created_at >= ? AND accepted_at IS NOT NULL "
                             "AND (loop_id IS NULL OR loop_id NOT IN (SELECT id FROM loops WHERE person_id=?))", (pid, since, pid)):
            rows.append(("T", dict(r)))
    n = delivered = late = overdue = silent = 0
    lates = []
    for _, r in rows:
        if r["status"] == "done" and not (r["closed_by"] or "").startswith("archive"):
            n += 1
            delivered += 1
            if r["due"] and r["closed_at"] and r["closed_at"][:10] > r["due"][:10]:
                late += 1
                d1, d2 = _dt(r["due"]), _dt(r["closed_at"])
                if d1 and d2:
                    lates.append((d2 - d1).days)
        elif r["status"] in ("open", "snoozed"):
            n += 1
            if r["due"] and r["due"][:10] < today:
                overdue += 1
            else:
                last = _dt(r["last_activity_at"] or r.get("origin_at") or r["created_at"])
                if last and (now - last).days >= 21:
                    silent += 1
    out = {"n": n, "delivered": delivered, "late": late, "overdue": overdue, "silent": silent, "days": days,
           "late_by": round(median(lates)) if lates else None}
    out["line"] = record_line(out)
    return out


def record_line(t):
    if t["n"] < MIN_RECORD:
        return ""
    bits = [f"{t['delivered']} delivered" + (f" ({t['late']} late" + (f", by about {t['late_by']} days" if t.get("late_by") else "") + ")" if t["late"] else "")]
    if t["overdue"]:
        bits.append(f"{t['overdue']} overdue now")
    if t["silent"]:
        bits.append(f"{t['silent']} open with no word for 3 weeks or more")
    return f"Of {t['n']} things owed to you in {t['days']} days: " + ", ".join(bits) + "."


# ---------------------------------------------------------------- reply times
def _addrs(con, pid):
    return {a.lower() for (a,) in con.execute("SELECT alias FROM people_aliases WHERE person_id=? AND alias LIKE '%@%'", (pid,))}


def _people_in(js):
    try:
        return [(x.get("address") or "").lower() for x in json.loads(js or "[]")]
    except (ValueError, AttributeError):
        return []


def _key(conv, subject):
    s = PREFIX.sub("", subject or "").strip().lower()
    return ("s:" + s) if len(s) > 3 else ("c:" + (conv or ""))


def _hours(h):
    if h is None:
        return ""
    if h < 1:
        return "under an hour"
    if h < 24:
        return f"about {round(h)} h"
    d = h / 24
    return f"about {round(d)} day" + ("s" if round(d) != 1 else "")


def reply_times(con, pid, days=90, recent=30):
    """Median hours for this person to answer the user by mail, and for the user to answer them, over the window and the
    last `recent` days. A reply is the next message in the thread from the other side, within two weeks."""
    addrs = _addrs(con, pid)
    if not addrs or not _has(con, "mail_messages"):
        return {"theirs": None, "mine": None, "line": ""}
    now = _now()
    since = _iso(now - timedelta(days=days))
    msgs = con.execute("SELECT i.id, i.ts, i.kind, mm.from_address, mm.to_json, mm.cc_json, mm.conversation_id, mm.subject, mm.folder "
                       "FROM mail_messages mm JOIN items i ON i.id=mm.item_id WHERE i.ts >= ? AND i.noise=0 ORDER BY i.ts", (since,)).fetchall()
    threads = {}
    for r in msgs:
        mine = r["folder"] == "sentitems" or r["kind"] == "sent" or profile.is_me(r["from_address"] or "")
        frm = (r["from_address"] or "").lower()
        rec = set(_people_in(r["to_json"]) + _people_in(r["cc_json"]))
        if mine and not (rec & addrs):
            continue
        if not mine and frm not in addrs:
            continue
        threads.setdefault(_key(r["conversation_id"], r["subject"]), []).append(("me" if mine else "them", _dt(r["ts"])))
    theirs, mine_, theirs_recent = [], [], []
    cut = now - timedelta(days=recent)
    for seq in threads.values():
        seq = sorted({(t, who) for who, t in seq if t})
        for (t0, w0), (t1, w1) in zip(seq, seq[1:]):
            if w0 == w1:
                continue
            h = (t1 - t0).total_seconds() / 3600
            if h <= 0 or h > MAX_GAP_H:
                continue
            if w1 == "them":
                theirs.append(h)
                if t1 >= cut:
                    theirs_recent.append(h)
            else:
                mine_.append(h)
    out = {"theirs": round(median(theirs), 1) if len(theirs) >= MIN_REPLIES else None, "n_theirs": len(theirs),
           "mine": round(median(mine_), 1) if len(mine_) >= MIN_REPLIES else None, "n_mine": len(mine_),
           "theirs_recent": round(median(theirs_recent), 1) if len(theirs_recent) >= 2 else None, "days": days}
    out["slower"] = bool(out["theirs"] and out["theirs_recent"] and len(theirs) >= 5 and out["theirs_recent"] >= 2 * max(out["theirs"], 2))
    bits = []
    if out["theirs"] is not None:
        bits.append(f"they answer your mail in {_hours(out['theirs'])} (median of {len(theirs)})"
                    + (f", slower lately: {_hours(out['theirs_recent'])} in the last {recent} days" if out["slower"] else ""))
    if out["mine"] is not None:
        bits.append(f"you answer theirs in {_hours(out['mine'])} (median of {len(mine_)})")
    out["line"] = ("By mail over {d} days: ".format(d=days) + "; ".join(bits) + ".") if bits else ""
    return out


# ---------------------------------------------------------------- talk
def talk(con, pid, days=90):
    """Their median share of the talk in recorded meetings with the user, and the user's share in those meetings."""
    if not _has(con, "meeting_speakers"):
        return {"n": 0, "line": ""}
    since = _iso(_now() - timedelta(days=days))[:10]
    rows = con.execute("SELECT s.meeting_id, s.share FROM meeting_speakers s JOIN meetings m ON m.id=s.meeting_id "
                       "WHERE s.person_id=? AND s.is_me=0 AND m.starts_at >= ? AND COALESCE(m.status,'')!='personal'", (pid, since)).fetchall()
    ids = [r["meeting_id"] for r in rows]
    if len(ids) < 2:
        return {"n": len(ids), "line": ""}
    q = ",".join("?" * len(ids))
    mine = [r[0] for r in con.execute(f"SELECT share FROM meeting_speakers WHERE is_me=1 AND meeting_id IN ({q})", ids) if r[0] is not None]
    t, mi = median([r["share"] or 0 for r in rows]), (median(mine) if mine else None)
    out = {"n": len(ids), "theirs": round(t, 2), "mine": round(mi, 2) if mi is not None else None, "days": days}
    out["line"] = (f"In {len(ids)} recorded meetings with you over {days} days they spoke about {round(t * 100)}% of the time"
                   + (f", you about {round(mi * 100)}%" if mi is not None else "") + ".")
    return out


# ---------------------------------------------------------------- contact
def contact(con, pid, days=84):
    """The last direct contact (mail between the two, a DM, a meeting they spoke in) and the usual gap between contact days."""
    now = _now()
    since = _iso(now - timedelta(days=days))
    days_ = set()
    last = None
    q = (f"SELECT i.ts, i.kind, m.role, cm.conversation_kind FROM mentions m JOIN items i ON i.id=m.ref_id "
         f"LEFT JOIN chat_messages cm ON cm.item_id=i.id WHERE m.ref_type='item' AND m.entity_type='person' AND m.entity_id=? "
         f"AND {_shown('m')} AND i.noise=0 AND i.ts >= ? AND i.ts <= ? AND ("
         f"(i.kind='mail' AND m.role='from') OR (i.kind='sent' AND m.role IN ('to','cc')) OR "
         f"(i.kind='chat' AND COALESCE(cm.conversation_kind,'') IN ('dm','oneOnOne','one_on_one')) OR (i.kind='note' AND m.role IN ('speaker','attendee')))")
    for r in con.execute(q, (pid, since, _iso(now))):
        days_.add(r["ts"][:10])
        if not last or r["ts"] > last["ts"]:
            last = {"ts": r["ts"], "how": {"mail": "their email", "sent": "your email", "chat": "a direct message", "note": "a meeting"}[r["kind"]]}
    ds = sorted(days_, reverse=True)
    gaps = [(datetime.fromisoformat(a) - datetime.fromisoformat(b)).days for a, b in zip(ds, ds[1:])]
    since_last = (now.date() - datetime.fromisoformat(ds[0]).date()).days if ds else None
    usual = round(median(gaps)) if len(gaps) >= 3 else None
    out = {"last": last, "since_last": since_last, "usual_gap": usual, "contact_days": len(ds), "days": days}
    out["quiet"] = bool(since_last is not None and usual and since_last >= max(3 * usual, 14))
    if since_last is None:
        out["line"] = f"No direct contact in {days} days."
    else:
        when = "today" if since_last == 0 else "yesterday" if since_last == 1 else f"{since_last} days ago"
        often = ("; usually daily" if usual == 1 else f"; usually every {usual} days") if usual else ""
        out["line"] = f"Last direct contact {when} ({last['how']}){often}" + ("; quieter than usual." if out["quiet"] else ".")
    return out


# ---------------------------------------------------------------- escalations
def escalations(con, days=14):
    """Mail threads with the user where someone (not the user) added the user's manager, the manager of someone already on
    the thread, or three or more new colleagues. Newest first; one entry per thread (its latest such message)."""
    if not _has(con, "mail_messages"):
        return []
    m = me(con)
    since = _iso(_now() - timedelta(days=days))
    alias = {a: pid for a, pid in con.execute("SELECT alias, person_id FROM people_aliases WHERE alias LIKE '%@%'")}
    mgr = {r[0]: r[1] for r in con.execute("SELECT id, manager_id FROM people WHERE manager_id IS NOT NULL")}
    names = {r[0]: r[1] for r in con.execute("SELECT id, name FROM people")}
    rows = con.execute("SELECT i.id, i.ts, i.kind, mm.from_address, mm.from_name, mm.to_json, mm.cc_json, mm.conversation_id, mm.subject, mm.folder "
                       "FROM mail_messages mm JOIN items i ON i.id=mm.item_id WHERE i.ts >= ? AND i.noise=0 ORDER BY i.ts", (since,)).fetchall()
    threads = {}
    for r in rows:
        threads.setdefault(_key(r["conversation_id"], r["subject"]), []).append(r)
    out = []
    for key, seq in threads.items():
        if len(seq) < 2:
            continue
        seen, hit, mine_in = set(), None, False
        for i, r in enumerate(seq):
            mine = r["folder"] == "sentitems" or r["kind"] == "sent" or profile.is_me(r["from_address"] or "")
            frm = alias.get((r["from_address"] or "").lower())
            parts = {alias.get(a) for a in _people_in(r["to_json"]) + _people_in(r["cc_json"])} - {None}
            if m["id"] in parts or mine:
                mine_in = True
            here = parts | ({frm} if frm else set())
            if i and not mine and frm != m["id"]:
                added = here - seen - {m["id"]}
                why = []
                for a in added:
                    if a == m["manager_id"]:
                        why.append({"id": a, "name": names.get(a, ""), "why": "your manager"})
                    else:
                        under = [p for p in seen if mgr.get(p) == a and p != m["id"]]
                        if under:
                            why.append({"id": a, "name": names.get(a, ""), "why": f"{names.get(under[0], 'a participant')}'s manager"})
                        elif frm and mgr.get(frm) == a:
                            why.append({"id": a, "name": names.get(a, ""), "why": "the sender's manager"})
                widened = len([a for a in added if is_internal(con, a)]) >= 3
                if why or widened:
                    hit = {"item_id": r["id"], "ts": r["ts"], "subject": PREFIX.sub("", r["subject"] or "").strip(), "by_id": frm,
                           "by": names.get(frm) or r["from_name"] or r["from_address"] or "", "added": why,
                           "widened": len(added) if widened else 0}
            seen |= here
        if hit and mine_in:
            hit["thread_item_id"] = seq[-1]["id"]
            hit["line"] = escalation_line(hit)
            out.append(hit)
    return sorted(out, key=lambda h: h["ts"], reverse=True)


def escalation_line(h):
    if h["added"]:
        a = h["added"][0]
        more = f" and {len(h['added']) - 1} more" if len(h["added"]) > 1 else ""
        return f"{h['by']} added {a['name']} ({a['why']}){more} to the thread"
    return f"{h['by']} widened the thread to {h['widened']} more colleagues"


def escalation_for(con, item_ids, days=14):
    """{item id: escalation} for the given items (an email or its thread's newest message)."""
    ids = set(item_ids)
    out = {}
    for h in escalations(con, days):
        for k in (h["item_id"], h["thread_item_id"]):
            if k in ids:
                out[k] = h
    return out


# ---------------------------------------------------------------- consulted
def stakeholders(con, ini_id, days=30, limit=8):
    """People with a stake in a bet: its key people and owner, people its current topics name, owners of steps under it,
    and the people most involved in what was linked to it lately. The user left out."""
    m = me(con)
    r = con.execute("SELECT name, key_people, owner FROM initiatives WHERE id=?", (ini_id,)).fetchone()
    if not r:
        return []
    from . import relevance as R
    score, why = {}, {}

    def add(pid, w, reason):
        if not pid or pid == m["id"]:
            return
        score[pid] = score.get(pid, 0) + w
        why.setdefault(pid, reason)

    try:
        kp = json.loads(r["key_people"] or "[]")
    except ValueError:
        kp = [x.strip() for x in (r["key_people"] or "").split(",")]
    for n in kp + ([r["owner"]] if r["owner"] else []):
        p = R.resolve(con, n)
        add(p["id"] if p else None, 10, "key person on the bet")
    if _has(con, "topics"):
        for t in con.execute("SELECT people_json, raised_by FROM topics WHERE initiative_id=? AND status='current'", (ini_id,)):
            for n in json.loads(t["people_json"] or "[]")[:4]:
                p = R.resolve(con, n)
                add(p["id"] if p else None, 3, "in its current topics")
            if t["raised_by"] and t["raised_by"] != "you":
                p = R.resolve(con, t["raised_by"])
                add(p["id"] if p else None, 4, "raised one of its topics")
    if _has(con, "tasks"):
        for (pid,) in con.execute("SELECT s.owner_person_id FROM tasks s JOIN tasks t ON t.id=s.parent_id WHERE t.initiative_id=? "
                                  "AND s.owner_person_id IS NOT NULL AND s.status IN ('open','snoozed','done') AND s.created_at >= ?",
                                  (ini_id, _iso(_now() - timedelta(days=90)))):
            add(pid, 3, "owns a step under it")
    since = _iso(_now() - timedelta(days=days))
    for pid, n in con.execute(f"SELECT mp.entity_id, COUNT(DISTINCT mi.ref_id) FROM mentions mi JOIN items i ON i.id=mi.ref_id "
                              f"JOIN mentions mp ON mp.ref_type='item' AND mp.ref_id=mi.ref_id AND mp.entity_type='person' "
                              f"WHERE mi.ref_type='item' AND mi.entity_type='initiative' AND mi.entity_id=? AND {_shown('mi')} AND {_shown('mp')} "
                              f"AND mp.role IN ({','.join('?' * len(INVOLVED))}) AND i.ts >= ? AND i.noise=0 GROUP BY 1",
                              (ini_id, *INVOLVED, since)):
        if n >= 3:
            add(pid, min(n, 8), f"in {n} linked emails, messages or meetings")
    active = {r[0] for r in con.execute("SELECT id FROM people WHERE COALESCE(active,1)=1")}
    top = sorted((p for p in score if p in active), key=lambda p: -score[p])[:limit]
    names = {r[0]: r[1] for r in con.execute(f"SELECT id, name FROM people WHERE id IN ({','.join('?' * len(top))})", top)} if top else {}
    return [{"id": p, "name": names.get(p, ""), "why": why[p], "relation": relation(con, p, m)} for p in top]


def consulted(con, ini_id, days=30):
    """For each stakeholder of a bet, the user's last direct exchange about it in the window: mail or a message between
    the two linked to the bet, or a meeting linked to it that they spoke in or confirmed attending."""
    since = _iso(_now() - timedelta(days=days))
    out = []
    for s in stakeholders(con, ini_id):
        pid = s["id"]
        q = (f"SELECT i.ts, i.kind, i.subject FROM mentions mi JOIN items i ON i.id=mi.ref_id JOIN mentions mp ON mp.ref_type='item' "
             f"AND mp.ref_id=i.id AND mp.entity_type='person' AND mp.entity_id=? LEFT JOIN chat_messages cm ON cm.item_id=i.id "
             f"WHERE mi.ref_type='item' AND mi.entity_type='initiative' AND mi.entity_id=? AND {_shown('mi')} AND {_shown('mp')} AND i.ts >= ? "
             f"AND ((i.kind='sent' AND mp.role IN ('to','cc')) OR (i.kind='mail' AND mp.role='from') OR "
             f"(i.kind='chat' AND COALESCE(cm.conversation_kind,'') IN ('dm','oneOnOne','one_on_one')) OR (i.kind='note' AND mp.role IN ('speaker','attendee'))) "
             f"ORDER BY i.ts DESC LIMIT 1")
        r = con.execute(q, (pid, ini_id, since)).fetchone()
        mt = None
        if _has(con, "meeting_speakers"):
            mt = con.execute("SELECT m.starts_at, m.title FROM mentions mi JOIN meetings m ON m.id=mi.ref_id JOIN meeting_speakers s ON s.meeting_id=m.id "
                             f"WHERE mi.ref_type='meeting' AND mi.entity_type='initiative' AND mi.entity_id=? AND {_shown('mi')} AND s.person_id=? "
                             "AND m.starts_at >= ? AND COALESCE(m.status,'')!='personal' ORDER BY m.starts_at DESC LIMIT 1",
                             (ini_id, pid, since[:10])).fetchone()
        best = None
        if r:
            best = {"ts": r["ts"], "how": {"sent": "your email", "mail": "their email", "chat": "a direct message", "note": "a meeting"}[r["kind"]],
                    "title": r["subject"] or ""}
        if mt and (not best or mt["starts_at"] > best["ts"]):
            best = {"ts": mt["starts_at"], "how": "a meeting", "title": mt["title"] or ""}
        out.append({**s, "last": best})
    return out


# ---------------------------------------------------------------- audience (drafts)
def _resolve_any(con, x):
    from . import relevance as R
    if isinstance(x, dict):
        x = x.get("address") or x.get("name") or ""
    x = (x or "").strip()
    m = re.search(r"<([^>]+@[^>]+)>", x)
    p = R.resolve(con, m.group(1) if m else x)
    return x, (dict(p) if p else None)


def audience(con, to=(), cc=(), first=None):
    """Who is on a draft and how they relate to the user and to each other. Returns {people, flags, lines}; flags are
    codes the audience check uses: manager_on, boss_and_report, external, mixed, wide."""
    m = me(con)
    people = []
    for role, xs in (("to", to or ()), ("cc", cc or ())):
        for x in xs:
            raw, p = _resolve_any(con, x)
            if not raw or profile.is_me(raw) or (p and p["id"] == m["id"]):
                continue
            rel = relation(con, p["id"], m) if p else ("colleague" if raw.split("@")[-1].lower() in _internal_domains() else "external")
            people.append({"role": role, "raw": raw, "id": p["id"] if p else None, "name": p["name"] if p else raw,
                           "relation": rel, "manager_id": (con.execute("SELECT manager_id FROM people WHERE id=?", (p["id"],)).fetchone() or [None])[0] if p else None})
    ids = {x["id"] for x in people if x["id"]}
    flags, notes = [], []
    if any(x["relation"] == "manager" for x in people):
        flags.append("manager_on")
    pairs = [(x, y) for x in people for y in people if x["id"] and y["id"] and x["manager_id"] == y["id"]]
    if pairs:
        flags.append("boss_and_report")
        notes += [f"{y['name']} is {x['name']}'s manager" for x, y in pairs[:3]]
    ext = [x for x in people if x["relation"] == "external"]
    if ext:
        flags.append("external")
        if len(ext) < len(people):
            flags.append("mixed")
    if len(people) > 6:
        flags.append("wide")
    lines = [f"- {x['name']} ({label(x['relation'], first)}; {x['role']})" for x in people]
    if notes:
        lines.append("- Between them: " + "; ".join(notes) + ".")
    if ids:
        lines.append(f"- {len(people)} people in all" + (", some outside the company" if "mixed" in flags else "") + ".")
    return {"people": people, "flags": flags, "lines": lines}


# ---------------------------------------------------------------- the pack block
def person_lines(con, pid, purpose="briefs"):
    """Lines about one person for a prompt. purpose 'drafts' leaves out the track record, reply times and talk shares:
    a draft to anyone must never carry a judgement of someone's reliability."""
    out = []
    s = stake(con, pid)
    if stake_line(s):
        out.append("Stake: " + stake_line(s))
    if purpose != "drafts":
        for f in (track_record, reply_times, talk, contact):
            try:
                ln = f(con, pid)["line"]
            except Exception:
                ln = ""
            if ln:
                out.append(ln)
    return out


def block(con, pids, purpose="briefs", title=None):
    """The dynamics section of a pack: one entry per person in the circle, as behaviour with counts and windows."""
    circ = circle(con)
    m = me(con)
    first = profile.get(con)["first_name"] or "the user"
    L = []
    for pid in dict.fromkeys(p for p in pids if p):
        if pid == m["id"]:
            continue
        rel = circ.get(pid) or relation(con, pid, m)
        if pid not in circ and rel in ("external", "colleague"):
            lines = person_lines(con, pid, "drafts")   # outside the circle: their stake only
        else:
            lines = person_lines(con, pid, purpose)
        name = (con.execute("SELECT name FROM people WHERE id=?", (pid,)).fetchone() or [""])[0]
        if lines:
            L.append(f"## {name} ({label(rel, first)})\n" + "\n".join(f"- {x}" for x in lines))
    if not L:
        return ""
    head = title or (f"# The people involved: their stake and how things have gone with {first} (computed from the record: behaviour "
                     f"with counts and windows, never a judgement of character; private to {first}, never to be repeated to anyone; "
                     f"'you' and 'your' in these lines mean {first})")
    return head + "\n" + "\n\n".join(L)


# ---------------------------------------------------------------- pages (reads only)
def room_for(con, stype, sid):
    """Where people stand on a bet (its own positions and its current topics') or a topic, with who has a stake and the
    user's last direct exchange about the bet. For the bet and topic pages."""
    from . import positions
    m = me(con)
    if stype == "initiative":
        ini_id = sid
        tops = [r[0] for r in con.execute("SELECT id FROM topics WHERE initiative_id=? AND status='current' AND COALESCE(private,0)=0", (sid,))] \
            if _has(con, "topics") else []
        pos = positions.for_subject(con, "initiative", sid)
    else:
        t = con.execute("SELECT initiative_id, people_json, raised_by, private FROM topics WHERE id=?", (sid,)).fetchone()
        if not t or t["private"]:
            return {"people": [], "private": bool(t and t["private"])}
        ini_id, tops, pos = t["initiative_id"], [], positions.for_subject(con, "topic", sid)
    for tid in tops:
        pos += positions.for_subject(con, "topic", tid)
    by = {}
    for p in sorted(pos, key=lambda x: x["at"], reverse=True):
        by.setdefault(p["person_id"], []).append(p)
    rows = {}
    if ini_id:
        for s in consulted(con, ini_id):
            rows[s["id"]] = {**s, "label": label(s["relation"])}
    if stype == "topic":
        from . import relevance as R
        names = json.loads(t["people_json"] or "[]") + ([t["raised_by"]] if t["raised_by"] and t["raised_by"] != "you" else [])
        for n in names[:8]:
            p = R.resolve(con, n)
            if p and p["id"] != m["id"] and p["id"] not in rows:
                rel = relation(con, p["id"], m)
                rows[p["id"]] = {"id": p["id"], "name": p["name"], "why": "part of this topic", "relation": rel, "label": label(rel), "last": None}
    for pid, ps in by.items():
        if pid not in rows:
            rel = relation(con, pid, m)
            rows[pid] = {"id": pid, "name": ps[0]["person"], "why": "took a position on it", "relation": rel, "label": label(rel), "last": None}
        rows[pid]["positions"] = ps[:3]
    out = list(rows.values())
    for r in out:
        r.setdefault("positions", [])
        r["consulted"] = bool(r.get("last"))
    # who took a position first (newest first), then the rest by how much they are in it
    out = sorted([r for r in out if r["positions"]], key=lambda r: r["positions"][0]["at"], reverse=True) + [r for r in out if not r["positions"]]
    return {"people": out, "bet_id": ini_id, "window_days": 30}


def person_view(con, pid):
    """The person page's private read: how they relate to the user, their stake, the counts (track record, replies, talk,
    contact) and where they stand on the bets and topics."""
    from . import positions
    m = me(con)
    rel = relation(con, pid, m)
    out = {"relation": rel, "label": label(rel), "stake": stake(con, pid), "in_circle": pid in circle(con)}
    for k, f in (("record", track_record), ("replies", reply_times), ("talk", talk), ("contact", contact)):
        try:
            out[k] = f(con, pid)
        except Exception:
            out[k] = {"line": ""}
    out["positions"] = positions.for_person(con, pid)
    return out
