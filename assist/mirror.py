"""The mirror (DESIGN-DYNAMICS.md phase 4; Sam, 17 Dec 2026): the user's own side of the dynamics, from the record, for
them alone, at most weekly (the /week review reads it: `assist.cli dynamics mirror`, GET /api/dynamics/mirror).

The company soul says its rules apply to the user too. Each line is a count with its window, never a score:
- share of the talk in meetings with their own team, beside the next person's;
- who waits longest for the user's mail replies;
- the promises the user made and how they went (by evidence, by the user, overdue, dropped);
- who the user copies their manager on;
- decisions the user recorded under a bet that people with a stake have not heard about from them since.
Then one question, worded as behaviour: someone who kept raising a concern this week, or a direct report gone quiet. The
answer, when the user gives one, is kept in their own words (`assist.cli remember-said`, remember.heard), never inferred.

Settings `dynamics_mirror` = "off" turns it off. Reads only.
"""
import json
from datetime import datetime, timedelta, timezone
from statistics import median

from . import db, dynamics, positions


def _ago(days):
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _d(ts):
    try:
        return datetime.fromisoformat((ts or "")[:10]).strftime("%-d %b")
    except ValueError:
        return (ts or "")[:10]


def off(con):
    return (db.get_setting(con, "dynamics_mirror") or "").lower() in ("off", "0", "false", "no")


def talk_with_team(con, days=30):
    m = dynamics.me(con)
    team = {pid for pid, rel in dynamics.circle(con).items() if rel in ("report", "team")}
    if not team or not dynamics._has(con, "meeting_speakers"):
        return None
    since = _ago(days)[:10]
    mine, nexts = [], []
    for (mid,) in con.execute("SELECT DISTINCT s.meeting_id FROM meeting_speakers s JOIN meetings mt ON mt.id=s.meeting_id WHERE mt.starts_at >= ? "
                              "AND COALESCE(mt.status,'') != 'personal' AND s.person_id IN (%s)" % ",".join("?" * len(team)), (since, *team)):
        rows = con.execute("SELECT person_id, is_me, share FROM meeting_speakers WHERE meeting_id=?", (mid,)).fetchall()
        me_share = next((r["share"] for r in rows if r["is_me"]), None)
        others = [r["share"] or 0 for r in rows if not r["is_me"]]
        if me_share is None or not others or len(rows) < 2:
            continue
        mine.append(me_share)
        nexts.append(max(others))
    if len(mine) < 3:
        return None
    a, b = median(mine), median(nexts)
    return {"n": len(mine), "mine": round(a, 2), "next": round(b, 2), "days": days,
            "line": f"In {len(mine)} recorded meetings with your team over {days} days you spoke about {round(a * 100)}% of the time; "
                    f"the next person about {round(b * 100)}%."}


def slowest_replies(con, n=3):
    out = []
    for pid in dynamics.circle(con):
        r = dynamics.reply_times(con, pid)
        if r.get("mine") is not None and r["mine"] >= 24:
            name = con.execute("SELECT name FROM people WHERE id=?", (pid,)).fetchone()[0]
            out.append({"id": pid, "name": name, "hours": r["mine"], "n": r["n_mine"]})
    out.sort(key=lambda x: -x["hours"])
    if not out:
        return None
    return {"people": out[:n], "line": "Waiting longest for your mail replies (median over 90 days): "
            + "; ".join(f"{x['name']} {dynamics._hours(x['hours'])} ({x['n']} replies)" for x in out[:n]) + "."}


def promises(con, days=60):
    since = _ago(days)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    rows = con.execute("SELECT status, closed_by, due FROM loops WHERE kind='promise' AND COALESCE(origin_at, created_at) >= ? AND dup_of IS NULL", (since,)).fetchall()
    done = sum(1 for r in rows if r["status"] == "done" and not (r["closed_by"] or "").startswith("archive"))
    overdue = sum(1 for r in rows if r["status"] in ("open", "snoozed") and r["due"] and r["due"][:10] < today)
    dropped = sum(1 for r in rows if r["status"] == "dropped" and r["closed_by"] == "sam")
    n = done + overdue + dropped + sum(1 for r in rows if r["status"] in ("open", "snoozed") and not (r["due"] and r["due"][:10] < today))
    if n < 3:
        return None
    return {"n": n, "done": done, "overdue": overdue, "dropped": dropped, "days": days,
            "line": f"Of {n} promises you made in {days} days: {done} done" + (f", {overdue} overdue" if overdue else "")
                    + (f", {dropped} you dropped" if dropped else "") + "."}


def copying_manager(con, days=30):
    m = dynamics.me(con)
    if not m["manager_id"] or not dynamics._has(con, "mail_messages"):
        return None
    boss = dynamics._addrs(con, m["manager_id"])
    alias = {a: pid for a, pid in con.execute("SELECT alias, person_id FROM people_aliases WHERE alias LIKE '%@%'")}
    names = {r[0]: r[1] for r in con.execute("SELECT id, name FROM people")}
    count, n = {}, 0
    for r in con.execute("SELECT mm.to_json, mm.cc_json FROM mail_messages mm JOIN items i ON i.id=mm.item_id WHERE mm.folder='sentitems' AND i.ts >= ?", (_ago(days),)):
        cc = set(dynamics._people_in(r["cc_json"]))
        if not (cc & boss):
            continue
        n += 1
        for a in dynamics._people_in(r["to_json"]):
            pid = alias.get(a)
            if pid and pid != m["manager_id"]:
                count[pid] = count.get(pid, 0) + 1
    if not n:
        return None
    top = sorted(count.items(), key=lambda x: -x[1])[:3]
    return {"n": n, "days": days, "to": [{"id": p, "name": names.get(p, ""), "n": c} for p, c in top],
            "line": f"You copied your manager on {n} emails in {days} days" + (": most often to " + ", ".join(f"{names.get(p, '')} ({c})" for p, c in top) if top else "") + "."}


def decided_without(con, days=30):
    if not dynamics._has(con, "tasks"):
        return None
    out = []
    for r in con.execute("SELECT s.title, s.closed_at, t.initiative_id, i.name AS bet FROM tasks s JOIN tasks t ON t.id=s.parent_id "
                         "JOIN initiatives i ON i.id=t.initiative_id WHERE s.kind='decide' AND s.status='done' AND s.closed_at >= ? "
                         "ORDER BY s.closed_at DESC LIMIT 6", (_ago(days),)):
        unheard = [s["name"] for s in dynamics.consulted(con, r["initiative_id"], days=days)
                   if s["relation"] in ("report", "team", "peer", "manager") and not (s["last"] and s["last"]["ts"] >= r["closed_at"])]
        if unheard:
            out.append({"title": r["title"], "at": r["closed_at"], "bet": r["bet"], "unheard": unheard[:4]})
    if not out:
        return None
    return {"decisions": out, "line": "; ".join(f"You decided “{x['title']}” on {_d(x['at'])} ({x['bet']}); not heard about {x['bet']} from you since: "
                                                + ", ".join(x["unheard"]) for x in out[:2]) + "."}


def question(con):
    """One question for the user, worded as behaviour, or None."""
    if positions._has(con):
        rows = con.execute("SELECT p.person_id, pe.name, p.subject_type, p.subject_id, p.stance, p.quote, p.at FROM positions p JOIN people pe ON pe.id=p.person_id "
                           "WHERE p.at >= ? AND p.stance IN ('concerned','opposes') AND COALESCE(p.verdict,'') != 'wrong' ORDER BY p.at DESC", (_ago(7),)).fetchall()
        by = {}
        for r in rows:
            by.setdefault((r["person_id"], r["subject_type"], r["subject_id"]), []).append(r)
        circ = dynamics.circle(con)
        # a pattern, not a single remark (one line can be someone stating the company's position to a partner), from
        # someone the user works with directly
        by = {k: v for k, v in by.items() if len(v) >= 2 and circ.get(k[0]) in ("report", "team", "peer", "manager")}
        if by:
            (pid, st, sid), rs = max(by.items(), key=lambda kv: (len(kv[1]), kv[1][0]["at"]))
            subj = positions.subject_name(con, st, sid)
            q = rs[0]["quote"].rstrip(" .")
            return {"person_id": pid, "text": f"{rs[0]['name']} {positions.STANCE_WORD[rs[0]['stance']]} on {subj} {len(rs)} times this week, last on "
                                              f"{_d(rs[0]['at'])}: “{q}”. What is behind it, as you see it?"}
    for pid, rel in dynamics.circle(con).items():
        if rel != "report":
            continue
        c = dynamics.contact(con, pid)
        if c["quiet"]:
            name = con.execute("SELECT name FROM people WHERE id=?", (pid,)).fetchone()[0]
            return {"person_id": pid, "text": f"No direct contact with {name} for {c['since_last']} days, against a usual {c['usual_gap']}. Is that deliberate?"}
    return None


def build(con):
    if off(con):
        return {"off": True, "lines": [], "question": None}
    parts = {}
    for k, f in (("talk", talk_with_team), ("replies", slowest_replies), ("promises", promises), ("manager", copying_manager),
                 ("decided", decided_without)):
        try:
            parts[k] = f(con)
        except Exception:
            parts[k] = None
    try:
        q = question(con)
    except Exception:
        q = None
    return {"off": False, "parts": parts, "lines": [v["line"] for v in parts.values() if v], "question": q}


def text(con):
    d = build(con)
    if d["off"]:
        return "The mirror is off (settings dynamics_mirror)."
    L = ["# Your side of it this week (counts from the record, for you alone)"]
    L += [f"- {x}" for x in d["lines"]] or ["- Nothing to show yet."]
    if d["question"]:
        L += ["", "**One question:** " + d["question"]["text"]]
    return "\n".join(L)
