"""Fixed kinds and real deletion (review of 14 Dec 2026, DESIGN-MEMORY-REVIEW.md 4.8): legacy item kinds mapped to the list
(assist/lineage.py kind_for: sent mail stored as 'mail' becomes 'sent'; 'teams', 'message', 'slack' become 'chat';
'calendar' becomes 'event'), and the full-text indexes delete for real (FTS5 secure-delete), as the tables do
(db.connect turns on secure_delete)."""


def up(con):
    from .. import lineage
    for (src, kind), new in lineage.LEGACY_KINDS.items():
        con.execute("UPDATE OR IGNORE items SET kind=? WHERE source_id=? AND kind=?", (new, src, kind))
    con.execute("UPDATE OR IGNORE items SET kind='sent' WHERE source_id='outlook.sent' AND kind='mail'")
    for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND sql LIKE '%USING fts5%'").fetchall():
        try:
            con.execute(f"INSERT INTO {t}({t}, rank) VALUES ('secure-delete', 1)")
        except Exception:
            pass   # an external-content or older table without the option
