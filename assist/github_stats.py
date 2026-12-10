"""How many people look at and use the public repository (Sam, 10 Dec 2026: "Is there a way to get analytics from GitHub, as
how many people downloaded the repo and installed it ... I'm sharing it with a few colleagues. I'm curious to see who's
actually using it").

GitHub gives counts, never names, and keeps its traffic for 14 days only. So in the development copy (the one releases are
made from), once a day, SleePO reads them with the user's own GitHub sign-in (`gh api`) and keeps every day in
jobs/github_stats.json, never in the database:
- traffic per day: page views and unique visitors, clones and unique cloners (a day still inside GitHub's 14-day window takes
  its latest figure), the 14-day totals at each snapshot, and the sites visitors came from;
- stars, forks and watchers, as counts (no user names are kept);
- check-ins: the download count of each release's check-in.json (assist/updates.py check_in). A copy running a release
  downloads it at most once a day, so the growth between two snapshots, per day, is about how many copies were in use, by
  version. Copies with the daily check switched off, and copies of releases published before the check-in, are not counted.
Clones mostly measure bots (services copy every new public repository) and updates (an update fetches the repository).
`assist.cli github-stats` takes a snapshot; the full refresh runs it when the last is over 20 hours old, and the Account page
starts one when it opens on an old one (writing only the job file). `report()` is what the Account page shows. Installed
copies never run it: their users are the ones being counted.
"""
import json
import os
import re
import shutil
import subprocess
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import db, updates

STATE = db.db_path().parent / "jobs" / "github_stats.json"   # tests point it elsewhere
EXPORT = Path.home() / "Developer" / "sleepo-code"   # scripts/export_code.py's copy: its git remote is the public repository
DUE = 20 * 3600
KEEP = 800   # daily snapshots kept: counts only, a little over two years
WEEKS = 8    # weeks the Account page shows


# ---------------------------------------------------------------- where
def gh():
    """GitHub's command line, also where the server's PATH does not reach (Homebrew)."""
    return shutil.which("gh") or next((p for p in ("/opt/homebrew/bin/gh", "/usr/local/bin/gh") if os.path.exists(p)), None)


def repo(con=None):
    """'owner/name' of the public repository this copy publishes, or None: settings `github_stats_repo`, else the export
    copy's git remote. None in an installed copy."""
    if updates.current():
        return None
    if con is not None:
        r = (db.get_setting(con, "github_stats_repo") or "").strip()
        if re.match(r"^[\w.-]+/[\w.-]+$", r):
            return r
    return updates.repo(EXPORT) if (EXPORT / ".git").exists() else None


# ---------------------------------------------------------------- the snapshot
def _state():
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def _write(st):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False))
    tmp.replace(STATE)
    return st


def _api(path):
    exe = gh()
    if not exe:
        raise RuntimeError("GitHub's command line (gh) isn't installed")
    p = subprocess.run([exe, "api", "-H", "Accept: application/vnd.github+json", path], capture_output=True, text=True, timeout=60)
    if p.returncode:
        raise RuntimeError(((p.stderr or "").strip().splitlines() or ["gh api failed"])[-1][:300])
    return json.loads(p.stdout or "null")


def snapshot(name, api=None, today=None):
    """Read GitHub's numbers for `name` now and keep them (see the module's notes). Returns the kept state."""
    api = api or _api
    info = api(f"repos/{name}") or {}
    views = api(f"repos/{name}/traffic/views") or {}
    clones = api(f"repos/{name}/traffic/clones") or {}
    refs = api(f"repos/{name}/traffic/popular/referrers") or []
    rels = api(f"repos/{name}/releases?per_page=100") or []
    st = _state()
    if st.get("repo") not in (None, name):   # another repository: start again
        st = {}
    days = st.get("days") or {}
    for rows, a, b in ((views.get("views"), "views", "visitors"), (clones.get("clones"), "clones", "cloners")):
        for row in rows or []:
            d = (row.get("timestamp") or "")[:10]
            if d:
                days.setdefault(d, {}).update({a: int(row.get("count") or 0), b: int(row.get("uniques") or 0)})
    checkins = {rel["tag_name"]: int(a.get("download_count") or 0) for rel in rels if rel.get("tag_name")
                for a in rel.get("assets") or [] if a.get("name") == updates.CHECKIN}
    day = today or datetime.now(timezone.utc).date().isoformat()
    sample = {"day": day, "at": db.now(), "stars": int(info.get("stargazers_count") or 0), "forks": int(info.get("forks_count") or 0),
              "watchers": int(info.get("subscribers_count") or 0), "views14": int(views.get("count") or 0),
              "visitors14": int(views.get("uniques") or 0), "clones14": int(clones.get("count") or 0),
              "cloners14": int(clones.get("uniques") or 0), "checkins": checkins}
    samples = sorted([s for s in st.get("samples") or [] if s.get("day") != day] + [sample], key=lambda s: s["day"])[-KEEP:]
    referrers = [{"site": r.get("referrer") or "", "views": int(r.get("count") or 0), "visitors": int(r.get("uniques") or 0)}
                 for r in refs if r.get("referrer")]
    return _write({"repo": name, "at": db.now(), "at_ts": time.time(), "error": "", "days": dict(sorted(days.items())),
                   "samples": samples, "referrers": referrers})


def run(con=None, api=None):
    """Take a snapshot of this copy's public repository. True when one was kept; a failure is kept as the error, with the data."""
    name = repo(con)
    if not name:
        return False
    try:
        snapshot(name, api=api)
        return True
    except Exception as e:   # offline, signed out of gh, no push access (traffic needs it): say so, keep what was known
        st = _state()
        st.update(repo=st.get("repo") or name, error=f"{e}"[:300] or type(e).__name__, tried=db.now(), at_ts=time.time())
        _write(st)
        return False


def due():
    return time.time() - (_state().get("at_ts") or 0) > DUE


_BG = threading.Lock()


def soon(con=None):
    """From the Account page: take the daily snapshot in the background when it is due. Writes only the job file."""
    if not repo(con) or not due() or not _BG.acquire(blocking=False):
        return

    def go():
        try:
            run()
        finally:
            _BG.release()
    threading.Thread(target=go, daemon=True).start()


# ---------------------------------------------------------------- reading it
def daily_checkins(samples):
    """({day: {version: check-ins that day}}, the days covered): each growth between two snapshots spread evenly over the days
    after the first up to the second."""
    ss = [s for s in samples if isinstance(s.get("checkins"), dict)]
    out, covered = {}, set()
    for a, b in zip(ss, ss[1:]):
        da, dz = date.fromisoformat(a["day"]), date.fromisoformat(b["day"])
        span = (dz - da).days
        if span < 1:
            continue
        days = [(da + timedelta(days=i)).isoformat() for i in range(1, span + 1)]
        covered.update(days)
        for tag, n in b["checkins"].items():
            grow = n - (a["checkins"].get(tag) or 0)
            if grow > 0:
                v = tag.lstrip("v")
                for d in days:
                    out.setdefault(d, {})[v] = out.get(d, {}).get(v, 0) + grow / span
    return out, covered


def in_use(samples, window=7, end=None):
    """Copies in use a day over the last `window` days with snapshots, overall and by version; None before two snapshots."""
    daily, covered = daily_checkins(samples)
    if not covered:
        return None
    last = date.fromisoformat(end or max(covered))
    days = [d for d in covered if 0 <= (last - date.fromisoformat(d)).days < window]
    if not days:
        return None
    by = {}
    for d in days:
        for v, n in (daily.get(d) or {}).items():
            by[v] = by.get(v, 0) + n
    by = {v: round(n / len(days), 1) for v, n in by.items()}
    return {"per_day": round(sum(by.values()), 1), "days": len(days),
            "by_version": dict(sorted(by.items(), key=lambda kv: updates.parse(kv[0]) or (), reverse=True))}


def weeks(st, n=WEEKS):
    """The last `n` weeks (Monday first) with views and clones, and copies in use a day where check-ins were measured."""
    days = st.get("days") or {}
    daily, covered = daily_checkins(st.get("samples") or [])
    known = sorted(set(days) | covered)
    if not known:
        return []
    out = []
    end = date.fromisoformat(known[-1])
    monday = end - timedelta(days=end.weekday())
    first = date.fromisoformat(known[0])
    for i in range(n):
        start = monday - timedelta(weeks=i)
        if start + timedelta(days=6) < first:
            break
        ds = [(start + timedelta(days=k)).isoformat() for k in range(7)]
        cov = [d for d in ds if d in covered]
        use = round(sum(sum((daily.get(d) or {}).values()) for d in cov) / len(cov), 1) if cov else None
        out.append({"week": start.isoformat(), "views": sum((days.get(d) or {}).get("views", 0) for d in ds),
                    "clones": sum((days.get(d) or {}).get("clones", 0) for d in ds), "in_use": use})
    return out


def report(con=None):
    """What the Account page shows. Reads only."""
    name = repo(con)
    if not name:
        return {"available": False}
    st = _state()
    st = st if st.get("repo") in (None, name) else {}
    samples = st.get("samples") or []
    last = samples[-1] if samples else {}
    first = next(iter(st.get("days") or {}), None)
    return {"available": True, "repo": name, "at": st.get("at"), "error": st.get("error") or "", "tried": st.get("tried"),
            "gh": bool(gh()), "since": first, "now": {k: last.get(k) for k in ("stars", "forks", "watchers", "views14",
                                                                               "visitors14", "clones14", "cloners14")} if last else None,
            "checkins": {t.lstrip("v"): n for t, n in sorted((last.get("checkins") or {}).items(), key=lambda kv: updates.parse(kv[0]) or (),
                                                             reverse=True)},
            "in_use": in_use(samples), "weeks": weeks(st), "referrers": st.get("referrers") or []}


def describe(r):
    """A few lines for the terminal."""
    if not r.get("available"):
        return "github-stats: no public repository here (an installed copy, or no export copy)"
    if not r.get("now"):
        return f"github-stats: {r['repo']}: no snapshot yet" + (f" ({r['error']})" if r.get("error") else "")
    n, u = r["now"], r.get("in_use")
    lines = [f"{r['repo']} · {r['at']}" + (f" · last try failed: {r['error']}" if r.get("error") else ""),
             f"  last 14 days: {n['views14']} views from {n['visitors14']} visitors; {n['clones14']} clones by {n['cloners14']} (mostly automated)",
             f"  stars {n['stars']} · forks {n['forks']} · watchers {n['watchers']}",
             "  copies in use: " + (f"about {u['per_day']} a day over {u['days']} day(s): "
                                    + ", ".join(f"{v} {c}" for v, c in u["by_version"].items()) if u else
                                    "not measured yet (needs a release with check-in.json and two daily snapshots)")]
    if r.get("checkins"):
        lines.append("  check-ins so far: " + ", ".join(f"{v} {c}" for v, c in r["checkins"].items()))
    if r.get("referrers"):
        lines.append("  came from: " + ", ".join(f"{x['site']} {x['views']}" for x in r["referrers"]))
    return "\n".join(lines)
