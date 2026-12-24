"""Actions from reading the room (DESIGN-DYNAMICS.md phase 3; Sam, 17 Dec 2026): a few task suggestions, found in code from
the record, never from a model's guess:

- pre-wire: someone with a stake in a heavy bet raised a concern or opposed something about it, and the user has had no
  direct exchange with them about the bet since. "Talk to Gray about PLT before it goes further: he said ... on 9 Dec."
- close the loop: in a meeting of the last three days someone raised a concern or opposed, and the user has had no direct
  exchange with them since.
  (Not "a key person was left out of a meeting": tried on 17 Dec 2026, it proposed briefing people on exit talk with an
  investor. Who is left out of a meeting is often deliberate, and code cannot tell; drafts flag it instead.)
- keep it up: a direct report, peer or the user's manager has gone quiet (no direct contact for three times the usual gap,
  14 days at least) while one of their bets moved in the last two weeks. At most one a week.

Each is a suggested task (origin 'room'), filed under the bet or Team & people, with the source that shows why; the user
accepts, edits or dismisses it like any suggestion, and "Draft it" writes the message in Ask SleePO. At most MAX a run;
a suggestion with the same title made in the last 30 days (taken, open or dismissed) is never made again. Sam takes up few
suggestions (1,084 in ten weeks, 23 taken up, by 14 Dec 2026), so these stay rare and specific.
"""
import json
from datetime import datetime, timedelta, timezone

from . import dynamics, positions

MAX = 2
HEAVY = 4            # bets this heavy or heavier get pre-wire suggestions
ORIGIN = "room"


def _ago(days):
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _d(ts):
    """'2026-12-09T…' as '9 Dec'."""
    try:
        return datetime.fromisoformat((ts or "")[:10]).strftime("%-d %b")
    except ValueError:
        return (ts or "")[:10]


def _first(name):
    return (name or "").split(" ")[0]


def _contact_since(con, pid, since, ini_id=None):
    """True when the user had a direct exchange with this person since `since` (about the bet, when given)."""
    if ini_id:
        for s in dynamics.consulted(con, ini_id, days=45):
            if s["id"] == pid:
                return bool(s["last"] and s["last"]["ts"] >= since)
    c = dynamics.contact(con, pid, days=45)
    return bool(c["last"] and c["last"]["ts"] >= since)


def _said(p):
    t = (p["summary"] or "").strip()
    return t if t.endswith((".", "?", "!")) else t + "."


def _source(p):
    return {"ref": f"P{p['id']}", "label": f"{p['person']} · {p['source']}: “{p['quote'][:140]}”", "url": p["href"]}


def prewire(con):
    out = []
    for b in con.execute("SELECT id, name FROM initiatives WHERE COALESCE(active,1)=1 AND merged_into IS NULL AND weight >= ? ORDER BY weight DESC", (HEAVY,)):
        for p in positions.for_subject(con, "initiative", b["id"], days=30):
            if p["stance"] not in ("concerned", "opposes"):
                continue
            if _contact_since(con, p["person_id"], p["at"], b["id"]):
                continue
            out.append({"title": f"Talk to {_first(p['person'])} about {b['name']} before it goes further",
                        "why": f"{p['person']} {positions.STANCE_WORD[p['stance']]} on {_d(p['at'])}: {_said(p)} You have not talked to them about it since.",
                        "initiative": b["id"], "kind": "do", "sources": [_source(p)], "_at": p["at"], "_rank": 1, "_pos": p["id"]})
    return out


def close_loop(con):
    out = []
    since = _ago(3)
    if not positions._has(con):
        return out
    rows = con.execute("SELECT id FROM positions WHERE meeting_id IS NOT NULL AND at >= ? AND stance IN ('concerned','opposes') "
                       "AND COALESCE(verdict,'') != 'wrong' ORDER BY at DESC", (since,)).fetchall()
    for (pos_id,) in rows:
        r = con.execute("SELECT p.*, pe.name AS person FROM positions p JOIN people pe ON pe.id=p.person_id WHERE p.id=?", (pos_id,)).fetchone()
        p = positions._shape(con, dict(r))
        if _contact_since(con, p["person_id"], p["at"]):
            continue
        ini = p["subject_id"] if p["subject_type"] == "initiative" else \
            (con.execute("SELECT initiative_id FROM topics WHERE id=?", (p["subject_id"],)).fetchone() or [None])[0]
        out.append({"title": f"Answer {_first(p['person'])}'s concern about {p['subject']}",
                    "why": f"In {p['source'].split(' · ')[0]}, {p['person']} {positions.STANCE_WORD[p['stance']]}: {_said(p)} Nothing from you to them since.",
                    "initiative": ini, "area": None if ini else "Team & people", "kind": "do", "sources": [_source(p)], "_at": p["at"], "_rank": 0, "_pos": p["id"]})
    return out


def upkeep(con):
    if con.execute("SELECT 1 FROM tasks WHERE origin=? AND title LIKE 'Check in with %' AND created_at >= ?", (ORIGIN, _ago(7))).fetchone():
        return []   # one a week at most
    out = []
    for pid, rel in dynamics.circle(con).items():
        if rel not in ("report", "peer", "manager"):
            continue
        c = dynamics.contact(con, pid)
        if not c["quiet"]:
            continue
        name = (con.execute("SELECT name FROM people WHERE id=?", (pid,)).fetchone() or [""])[0]
        bets = dynamics.stake(con, pid).get("bets") or []
        moved = [b for b in bets if con.execute("SELECT 1 FROM initiatives i JOIN topics t ON t.initiative_id=i.id WHERE i.name=? AND t.status='current' "
                                                "AND t.last_ts >= ?", (b, _ago(14))).fetchone()]
        if not moved:
            continue
        out.append({"title": f"Check in with {_first(name)}", "area": "Team & people", "kind": "do", "_at": _ago(0), "_rank": 3,
                    "why": f"No direct contact for {c['since_last']} days (usually every {c['usual_gap']}), while {', '.join(moved[:2])} moved in the last two weeks.",
                    "sources": [{"ref": f"p{pid}", "label": f"{name}'s page", "url": f"#/people/{pid}"}]})
    return out[:1]


def suggest(con, log=print, dry=False):
    """Find the candidates in code and store at most MAX new ones as suggestions. Returns what was stored."""
    from . import tasks
    tasks.ensure_schema(con)
    have = {r[0].lower() for r in con.execute("SELECT title FROM tasks WHERE origin=? AND created_at >= ?", (ORIGIN, _ago(30)))}
    have |= {r[0].lower() for r in con.execute("SELECT title FROM tasks WHERE status IN ('open','snoozed','suggested')")}
    found = []
    for f in (prewire, close_loop, upkeep):
        try:
            found += f(con)
        except Exception as e:
            log(f"!! room actions: {f.__name__} failed: {e}")
    stored, seen = [], set()
    used = set()   # positions a suggestion already came from (its source ref P<id>), so one never makes a second
    for (sj,) in con.execute("SELECT sources_json FROM tasks WHERE origin=? AND created_at >= ?", (ORIGIN, _ago(60))):
        used |= {int(x["ref"][1:]) for x in json.loads(sj or "[]") if str(x.get("ref", "")).startswith("P") and x["ref"][1:].isdigit()}
    found.sort(key=lambda x: x.get("_at") or "", reverse=True)
    for x in sorted(found, key=lambda x: x.get("_rank", 9)):   # concerns first, then pre-wire, bring-in, upkeep; newest first within
        t = x["title"].lower()
        if t in have or t in seen or (x.get("_pos") and x["_pos"] in used):   # one suggestion per position
            continue
        seen.add(t)
        if x.get("_pos"):
            used.add(x["_pos"])
        if len(stored) >= MAX:
            break
        spec = {k: v for k, v in x.items() if not k.startswith("_") and v is not None}
        if not dry:
            tasks.create(con, {**spec, "guess_initiative": False}, status="suggested", origin=ORIGIN)
        stored.append(spec)
    if not dry:
        con.commit()
    log(f"room actions: {len(found)} found, {len(stored)} suggested" + ("" if not stored else ": " + "; ".join(s["title"] for s in stored)))
    return stored
