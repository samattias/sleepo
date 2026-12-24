"""Up to when a source has been read without a hole, from its complete pulls (Sam, 23 Dec 2026: "Fix the refresh").

Teams and Slack used to start from when the last complete pull finished. That skipped what arrived while a run was frozen by
sleep (23 Dec 2026: read up to 06:10, finished 08:34, so the next pull began at 08:04), and a backfill of old days counted as
if it had read up to now. Each pull records the window it read: `read_to` follows the windows that join up.
"""
from datetime import datetime, timedelta, timezone

LOOKBACK = timedelta(days=30)   # older pulls say nothing about today
SLACK = timedelta(minutes=5)   # windows a few minutes apart still join


def _t(iso):
    try:
        t = datetime.fromisoformat((iso or "").replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def read_to(con, source_id):
    """The moment up to which the source is read, or None when it never was. Reads only."""
    rows = []
    for r in con.execute("SELECT window_from, window_to, finished_at FROM pulls WHERE source_id=? AND complete=1 ORDER BY finished_at, id", (source_id,)):
        end = _t(r["finished_at"])
        if end:   # a window can be written down as ending after the pull did: it read nothing from later than its own end
            rows.append((_t(r["window_from"]), min(_t(r["window_to"]) or end, end), end))
    if not rows:
        return None
    rows = [x for x in rows if x[2] >= rows[-1][2] - LOOKBACK]
    first = next((i for i, (_, to, end) in enumerate(rows) if end - to < timedelta(days=1)), None)   # not a backfill of old days
    if first is None:
        return max(to for _, to, _ in rows)
    cover = rows[first][1]
    for start, to, _ in rows[first + 1:]:
        if start is None or start <= cover + SLACK:   # one that starts later leaves a hole: the next pull starts at the hole
            cover = max(cover, to)
    return cover
