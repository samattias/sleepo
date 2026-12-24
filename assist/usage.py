"""How the user uses SleePO (Sam, 23 Dec 2026: "add some kind of analytics to my local [SleePO] that tracks how I use the app,
what I click, which pages I use ... so that we can make improvements to the UI based on the usage directly and remove
features that I don't use"): pages opened and time on them, buttons and links clicked, shortcuts pressed, what was asked of the
server, and which controls were on screen, so that one shown often and never used stands out. `assist.cli usage` is the report
to read before changing the UI; the Account page shows the short version with the switch.

Private by construction:
- It stays on this Mac, in usage.db beside the database. Not in assist.db: every write there makes every open tab reload.
- Never what the user reads or writes. The page sends the name of what was clicked, and `static` keeps it only when those exact
  words are written in SleePO's own code (the built front end); a person's name, a subject or a message is not, and is dropped
  (the click then counts as "an item" in its part of the page). Typing is never recorded, only shortcuts pressed outside a
  field. Page addresses keep their pattern (/people/$id), requests their route (/api/replies/{id}/needs).
- On in the development copy; off in an installed release and the demo copy until their user switches it on (settings `usage`).
- Rows go after RETENTION_DAYS; Delete on the Account page removes everything.
Claude's own browser (assist-web/src/lib/usage.ts) and clicks made by scripts are not recorded, so testing does not count.
"""
import re
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import db
from .retention import RETENTION_DAYS

KINDS = {"view", "time", "click", "miss", "key", "do"}
MAX_EVENTS, MAX_SHOWN = 400, 600
_lock = threading.Lock()
_code = {"at": None, "js": "", "names": {}, "pages": None}
_purged = {"day": None}

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, ts TEXT NOT NULL, visit TEXT, kind TEXT NOT NULL, page TEXT NOT NULL,
  area TEXT NOT NULL DEFAULT '', name TEXT NOT NULL DEFAULT '', ms INTEGER, status INTEGER);
CREATE INDEX IF NOT EXISTS events_ts ON events(ts);
CREATE TABLE IF NOT EXISTS shown (day TEXT NOT NULL, page TEXT NOT NULL, area TEXT NOT NULL, name TEXT NOT NULL, n INTEGER NOT NULL,
  PRIMARY KEY (day, page, area, name));
"""


def path():
    return db.db_path().parent / "usage.db"


def _con():
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(p), timeout=10)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA secure_delete = ON")
    c.executescript(SCHEMA)
    return c


# ---------------------------------------------------------------- on or off
def on(con):
    from . import updates
    v = db.get_setting(con, "usage")
    if v in ("on", "off"):
        return v == "on"
    return updates.current() is None and not db.DEMO


def switch(con, value):
    con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('usage', ?)", ("on" if value else "off",))
    con.commit()


def forget():
    """Delete everything recorded."""
    c = _con()
    try:
        c.execute("DELETE FROM events")
        c.execute("DELETE FROM shown")
        c.commit()
        c.execute("VACUUM")
    finally:
        c.close()


# ---------------------------------------------------------------- names: only words written in the app's own code
def _app():
    """The built front end's script, read again when it changes."""
    from .web import WEB_DIST
    fs = sorted((Path(WEB_DIST) / "assets").glob("*.js"))
    at = tuple((f.name, f.stat().st_mtime_ns) for f in fs)
    with _lock:
        if _code["at"] != at:
            _code.update(at=at, js="\n".join(f.read_text(encoding="utf-8", errors="ignore") for f in fs), names={}, pages=None)
    return _code


def _tidy(s):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return re.sub(r"[\s·(]*[\d.,]+[+)]*$", "", s).strip(" ,:·")   # "Unread 35" is Unread


def static(label):
    """The label when it is written in the app's code as it stands ("No response needed", or the fixed start of "No response
    needed: <subject>"), else ''."""
    s = _tidy(label)
    if len(s) > 80 or len(re.findall(r"[^\W\d_]", s)) < 2 or re.fullmatch(r"[A-Z]{2,3}", s):   # numbers, and initials ("MB" is also a size)
        return ""
    c = _app()
    for x in ([s, s.split(":")[0].strip()] if ":" in s else [s]):
        if x not in c["names"]:
            if len(c["names"]) > 5000:
                c["names"].clear()
            c["names"][x] = len(x) > 1 and x in c["js"] and bool(re.search(r"""["'`}]\s?""" + re.escape(x) + r"""[:,]?\s?(?:["'`]|\$\{)""", c["js"]))
        if c["names"][x]:
            return x
    return ""


def _name(cands):
    return next((x for x in (static(c) for c in (cands or [])[:4]) if x), "")


def pages():
    """The app's page patterns that show a page (not the ones that only send you on to another)."""
    c = _app()
    if c["pages"] is None:
        out = []
        for m in re.finditer(r"""path:["'`](/[^"'`]*)["'`],""", c["js"]):
            rest = re.split(r"path:", c["js"][m.end():m.end() + 1500], maxsplit=1)[0]
            if "component:" in rest and "beforeLoad:" not in rest:
                out.append(m.group(1))
        c["pages"] = sorted(set(out))
    return c["pages"]


def page(p):
    """'/people/p-7?tab=…' -> '/people/$id'; an address that is not a page of the app -> '/?'."""
    p = "/" + str(p or "").split("?")[0].split("#")[-1].strip("/")
    known = pages()
    if p in known:
        return p
    seg = p.split("/")
    for k in known:
        ks = k.split("/")
        if "$" in k and (len(ks) == len(seg) or ks[-1] == "$" and len(seg) >= len(ks)) and all(a.startswith("$") or a == b for a, b in zip(ks, seg)):
            return k
    return "/?"


def route(method, p):
    """'POST /api/replies/123/needs' -> 'POST /api/replies/{item_id}/needs', from the server's own routes."""
    from starlette.routing import Match

    from . import api
    p = "/" + str(p or "").split("?")[0].lstrip("/")
    method = method if method in ("POST", "PUT", "PATCH", "DELETE") else "POST"
    for r in api.app.routes:
        if p.startswith("/api/") and getattr(r, "methods", None) and r.matches({"type": "http", "path": p, "method": method})[0] == Match.FULL:
            return f"{method} {r.path}"
    return ""


# ---------------------------------------------------------------- record
def _int(v, hi):
    return max(0, min(int(v), hi)) if isinstance(v, (int, float)) else None


def record(body):
    """One batch from a tab: {visit, events: [{k, at (ms ago), p, a, n: [names], ms, m, u, s}], shown: [{p, a, n}]}."""
    now = datetime.now(timezone.utc)
    visit = re.sub(r"[^a-z0-9-]", "", str(body.get("visit") or ""))[:24]
    rows, seen = [], {}
    for e in (body.get("events") or [])[:MAX_EVENTS]:
        k = e.get("k") if isinstance(e, dict) else None
        if k not in KINDS:
            continue
        name = ""
        if k == "do":
            name = route(e.get("m"), e.get("u"))
            if not name:
                continue
        elif k == "key":
            name = str(e.get("n") or "")
            if not re.fullmatch(r"(⌘|⇧|⌥|⌃){0,3}([!-~]|Enter|Esc|Up|Down|Left|Right)", name):
                continue
        elif k == "click":
            name = _name(e.get("n")) or ("→ " + page(e["to"]) if e.get("to") else "an item")
        ts = now - timedelta(milliseconds=_int(e.get("at"), 3_600_000) or 0)
        rows.append((ts.strftime("%Y-%m-%dT%H:%M:%SZ"), visit, k, page(e.get("p")), static(e.get("a")), name, _int(e.get("ms"), 3_600_000), _int(e.get("s"), 999)))
    for s in (body.get("shown") or [])[:MAX_SHOWN]:
        name = _name(s.get("n")) if isinstance(s, dict) else ""
        if name:
            seen[(page(s.get("p")), static(s.get("a")), name)] = 1   # once per page opened, however many rows carry it
    c = _con()
    try:
        c.executemany("INSERT INTO events (ts, visit, kind, page, area, name, ms, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
        day = now.strftime("%Y-%m-%d")
        c.executemany("INSERT INTO shown (day, page, area, name, n) VALUES (?, ?, ?, ?, 1) ON CONFLICT(day, page, area, name) DO UPDATE SET n=n+1",
                      [(day, *k) for k in seen])
        if _purged["day"] != day:
            cut = (now - timedelta(days=RETENTION_DAYS)).strftime("%Y-%m-%d")
            c.execute("DELETE FROM events WHERE ts < ?", (cut,))
            c.execute("DELETE FROM shown WHERE day < ?", (cut,))
            _purged["day"] = day
        c.commit()
    finally:
        c.close()
    return len(rows), len(seen)


# ---------------------------------------------------------------- report
SEEN_ENOUGH = 5   # a control on screen in this many page visits and never used is worth a look


def report(days=30):
    c = _con()
    try:
        cut = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
        q = lambda sql, *a: [dict(r) for r in c.execute(sql, (cut, *a))]  # noqa: E731
        since = c.execute("SELECT MIN(ts) FROM events").fetchone()[0]
        pg = q("SELECT page, SUM(kind='view') AS views, SUM(CASE WHEN kind='time' THEN ms ELSE 0 END)/60000.0 AS minutes, "
               "COUNT(DISTINCT substr(ts,1,10)) AS days, MAX(ts) AS last FROM events WHERE ts>=? GROUP BY page HAVING views>0 ORDER BY minutes DESC, views DESC")
        used = q("SELECT page, area, name, COUNT(*) AS n, COUNT(DISTINCT substr(ts,1,10)) AS days, MAX(ts) AS last FROM events "
                 "WHERE ts>=? AND kind='click' GROUP BY page, area, name ORDER BY n DESC")
        hit = {(r["page"], r["area"], r["name"]) for r in used}
        unused = [r for r in q("SELECT page, area, name, SUM(n) AS shown FROM shown WHERE day>=? GROUP BY page, area, name ORDER BY shown DESC")
                  if r["shown"] >= SEEN_ENOUGH and (r["page"], r["area"], r["name"]) not in hit]
        done = q("SELECT name, COUNT(*) AS n, SUM(status>=400) AS failed, CAST(AVG(ms) AS INT) AS ms, MAX(ts) AS last FROM events "
                 "WHERE ts>=? AND kind='do' GROUP BY name ORDER BY n DESC")
        keys = q("SELECT page, name, COUNT(*) AS n FROM events WHERE ts>=? AND kind='key' GROUP BY page, name ORDER BY n DESC")
        miss = q("SELECT page, area, COUNT(*) AS n FROM events WHERE ts>=? AND kind='miss' GROUP BY page, area ORDER BY n DESC")
        opened = {r["page"] for r in pg}
        return {"days": days, "since": since, "active_days": q("SELECT COUNT(DISTINCT substr(ts,1,10)) AS n FROM events WHERE ts>=?")[0]["n"],
                "pages": [dict(r, minutes=round(r["minutes"], 1)) for r in pg], "never_opened": [p for p in pages() if p not in opened],
                "used": used, "unused": unused, "done": done, "keys": keys, "nothing_happened": miss}
    finally:
        c.close()


def describe(r, top=40):
    if not r["since"]:
        return "usage: nothing recorded yet"
    where = lambda x: x["page"] + (f" · {x['area']}" if x["area"] else "")  # noqa: E731
    out = [f"SleePO usage, last {r['days']} days (recording since {r['since'][:10]}; {r['active_days']} day(s) with use)", "", "Pages (minutes in front of you, times opened, days, last)"]
    out += [f"  {p['minutes']:>7.1f} min  {p['views']:>4}×  {p['days']:>2}d  {p['last'][:10]}  {p['page']}" for p in r["pages"]]
    out += ["", "Never opened: " + (", ".join(r["never_opened"]) or "none")]
    for title, rows, line in (
            ("Clicked", r["used"], lambda x: f"{x['n']:>5}×  {x['days']:>2}d  {x['name']}  [{where(x)}]"),
            (f"On screen in {SEEN_ENOUGH}+ page visits and never clicked", r["unused"], lambda x: f"{x['shown']:>5} visits  {x['name']}  [{where(x)}]"),
            ("Asked of the server, by the user", r["done"], lambda x: f"{x['n']:>5}×  {x['ms'] or 0:>6} ms  {x['name']}" + (f"  ({x['failed']} failed)" if x["failed"] else "")),
            ("Shortcuts", r["keys"], lambda x: f"{x['n']:>5}×  {x['name']}  [{x['page']}]"),
            ("Clicks where nothing is clickable", r["nothing_happened"], lambda x: f"{x['n']:>5}×  {where(x)}")):
        out += ["", title] + ([f"  {line(x)}" for x in rows[:top]] or ["  none"]) + ([f"  … and {len(rows) - top} more"] if len(rows) > top else [])
    return "\n".join(out)
