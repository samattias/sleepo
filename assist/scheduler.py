"""Automatic runs: the full refresh every working morning, without anyone pressing Refresh.

A background thread in the app server checks once a minute. On the configured days, once the local time passes the
configured time and today's morning run has not happened, it starts the full refresh. If the Mac was asleep at that time,
the run happens when it wakes, up to the catch-up cut-off, so a late wake does not trigger a surprise afternoon run.
Asleep includes the few seconds macOS wakes for by itself overnight with the screen off (assist/awake.py): nothing starts then.

A morning run that was cut short (the server stopped, the refresh broke off) or that could not read mail, Teams, Slack or the
calendar is tried once more, RETRY_AFTER later and before the cut-off. One that failed at anything else is not: the Refresh
menu says what failed.

Settings (table `settings`, editable; defaults in brackets):
  schedule_morning      "06:45"   local time (Europe/London)
  schedule_days         "mon,tue,wed,thu,fri"
  schedule_catchup_until "14:00"  no automatic morning run after this time
  schedule_enabled      "1"       "0" turns automatic runs off
  schedule_last_morning           date of the last automatic morning run (written here)
  schedule_retried                date of the last second try (written here)
"""
import threading
import time
from datetime import datetime, timedelta
from .promptkit import USER   # the user in prompt text (assist/profile.py)
from . import profile

try:
    from zoneinfo import ZoneInfo
    LONDON = profile.HERE
except Exception:  # pragma: no cover
    LONDON = None

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
DEFAULTS = {"schedule_morning": "06:45", "schedule_days": "mon,tue,wed,thu,fri", "schedule_catchup_until": "14:00", "schedule_enabled": "1",
            # quick sync (Granola, Apple Mail inbox and sent, local files, documents; no Claude) through the working day, so new meeting notes appear
            "schedule_sync_every": "30", "schedule_sync_from": "08:00", "schedule_sync_until": "19:00", "schedule_sync_enabled": "1"}
_STARTED = False
RETRY_AFTER = timedelta(minutes=20)
_LOCK = threading.Lock()


def _get(con, key):
    r = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return r["value"] if r and r["value"] is not None else DEFAULTS.get(key)


def config(con):
    return {k: _get(con, k) for k in list(DEFAULTS) + ["schedule_last_morning", "schedule_last_sync"]}


def sync_due(con, now=None):
    """A quick sync is due: working day, inside the day window, and the last one (scheduled or not) is older than the interval."""
    c = config(con)
    if c["schedule_sync_enabled"] != "1" or not LONDON:
        return False
    now = now or datetime.now(LONDON)
    days = [d.strip()[:3] for d in (c["schedule_days"] or "").split(",") if d.strip()]
    if DAYS[now.weekday()] not in days or not (c["schedule_sync_from"] <= now.strftime("%H:%M") < c["schedule_sync_until"]):
        return False
    try:
        last = datetime.fromisoformat(c.get("schedule_last_sync") or "2000-01-01T00:00:00+00:00")
    except ValueError:
        last = datetime(2000, 1, 1, tzinfo=LONDON)
    return (now - last).total_seconds() >= int(c["schedule_sync_every"] or 30) * 60


def next_run(con, now=None):
    """When the next automatic morning run is due (local time), for display."""
    c = config(con)
    if c["schedule_enabled"] != "1":
        return None
    now = now or datetime.now(LONDON)
    days = [d.strip()[:3] for d in (c["schedule_days"] or "").split(",") if d.strip()]
    hh, mm = (int(x) for x in c["schedule_morning"].split(":"))
    for i in range(0, 8):
        d = now.replace(hour=hh, minute=mm, second=0, microsecond=0) + timedelta(days=i)
        if DAYS[d.weekday()] in days and d > now:
            return d.isoformat(timespec="minutes")
    return None


def due(con, now=None):
    c = config(con)
    if c["schedule_enabled"] != "1" or not LONDON:
        return False
    now = now or datetime.now(LONDON)
    days = [d.strip()[:3] for d in (c["schedule_days"] or "").split(",") if d.strip()]
    if DAYS[now.weekday()] not in days:
        return False
    hm = now.strftime("%H:%M")
    if not (c["schedule_morning"] <= hm < c["schedule_catchup_until"]) or c.get("schedule_last_morning") == now.date().isoformat():
        return False
    return not _full_refresh_today(now)


def _history(now):
    """Today's full refreshes, oldest first (refresh_history.json, times in this Mac's local time)."""
    import json
    from . import db
    try:
        h = json.loads((db.db_path().parent / "refresh_history.json").read_text())
    except (OSError, ValueError):
        return []
    return [r for r in h.get("full", []) if (r.get("finished") or "").startswith(now.date().isoformat())]


def retry_due(con, now=None):
    """Why this morning's run should be tried once more, or None. Only the last run of the day counts, whoever started it."""
    c = config(con)
    if c["schedule_enabled"] != "1" or not LONDON:
        return None
    now = now or datetime.now(LONDON)
    today = now.date().isoformat()
    if c.get("schedule_last_morning") != today or _get(con, "schedule_retried") == today or now.strftime("%H:%M") >= c["schedule_catchup_until"]:
        return None
    runs = _history(now)
    if any(r.get("ok") for r in runs):
        return None
    if not runs:   # started, never finished: the server stopped under it. It is not running (the caller asked)
        return "it was cut short"
    last = runs[-1]
    try:
        if now.replace(tzinfo=None) - datetime.fromisoformat(last["finished"]) < RETRY_AFTER:
            return None
    except ValueError:
        return None
    if last.get("cut"):
        return "it was cut short"
    return "not read: " + ", ".join(last["missing"]) if last.get("missing") else None


def _full_refresh_today(now):
    """A full refresh already finished today (e.g. started by hand) counts as the morning run."""
    return any(r.get("ok") for r in _history(now))


def _really_awake():
    """A full wake that lasts: asked twice, half a minute apart, so the network is back too."""
    from . import awake
    if not awake.is_awake():
        return False
    time.sleep(30)
    return awake.is_awake()


def _claim(con, key, value, prev=None):
    """Take a run by writing its setting, so a reload or a second process never starts it twice. True for the one that took it."""
    if prev is None:
        cur = con.execute("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value "
                          "WHERE settings.value IS NOT excluded.value", (key, value))
    else:
        cur = con.execute("UPDATE settings SET value=? WHERE key=? AND value=?", (value, key, prev))
    con.commit()
    return cur.rowcount == 1


def tick(con, run_full, is_running, log=print, run_sync=None, awake=_really_awake):
    """One check: start what is due, when the Mac is really awake and nothing runs. Returns what it started, or None."""
    if is_running():
        return None
    why = None if due(con) else retry_due(con)
    what = "morning" if due(con) else "retry" if why else "sync" if run_sync and sync_due(con) else None
    if not what or not awake() or is_running():
        return None
    today = datetime.now(LONDON).date().isoformat()
    if what == "morning":
        if _claim(con, "schedule_last_morning", today):
            log(f"scheduler: starting the morning full refresh ({today})")
            run_full()
            return what
    elif what == "retry":
        if _claim(con, "schedule_retried", today):
            log(f"scheduler: trying this morning's full refresh once more ({why})")
            run_full()
            return what
    else:
        stamp = datetime.now(LONDON).isoformat(timespec="seconds")
        if _claim(con, "schedule_last_sync", stamp, config(con).get("schedule_last_sync")):
            log(f"scheduler: quick sync ({stamp})")
            run_sync()
            return what
    return None


def start(connect, run_full, is_running, log=print, run_sync=None):
    """Start the checker once per process. connect() -> sqlite connection; run_full() starts the refresh; is_running() -> bool."""
    global _STARTED
    from . import db
    if db.DEMO:   # the demo copy (assist/demo.py) runs nothing by itself: imports happen when its user starts them
        return
    with _LOCK:
        if _STARTED:
            return
        _STARTED = True

    def loop():
        time.sleep(20)   # let the server finish starting
        while True:
            try:
                con = connect()
                try:
                    tick(con, run_full, is_running, log, run_sync)
                finally:
                    con.close()
            except Exception as e:  # never let the checker die
                log(f"scheduler: {e}")
            time.sleep(60)
    threading.Thread(target=loop, name="assist-scheduler", daemon=True).start()
