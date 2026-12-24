"""People's profile notes: one master (review of 14 Dec 2026, DESIGN-MEMORY-REVIEW.md 4.9).

The notes are written in memory/people/<name>.md (by the user and the triage skill); the database copy (people.profile_md)
is what the packs read. Until 14 Dec 2026 the copy was refreshed only by `import-legacy`, and the person page's summary read
the file while replies, briefs and the MCP server read the copy, so the two could disagree. `sync` (full refresh, and
`assist.cli profiles-sync`) brings the copy in line with each file that changed, writing nothing otherwise; every reader
uses the copy. Work facts (title, manager, company) are not here: they are claims with dates (assist/claims.py)."""
from datetime import datetime, timezone

from . import db
from .importer import legacy   # the Markdown parsers import-legacy uses (scripts/build_ui.py)


def sync(con, log=print):
    n = 0
    folder = db.ASSIST / "memory" / "people"
    for p in legacy.md_files(folder):
        text, meta = legacy.read(p)
        name = legacy.title_of(p, text, meta)
        pid = db.resolve_person(con, name)
        if not pid:
            continue   # a new profile file: import-legacy creates the person (with its aliases)
        cur = con.execute("SELECT profile_md FROM people WHERE id=?", (pid,)).fetchone()
        if cur and (cur["profile_md"] or "") == text:
            continue
        when = meta.get("updated") or datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        con.execute("UPDATE people SET profile_md=?, relationship=COALESCE(?, relationship), updated_at=? WHERE id=?",
                    (text, meta.get("relationship"), str(when), pid))
        n += 1
    if n:
        con.commit()
    log(f"profiles: {n} updated from their files")
    return n
