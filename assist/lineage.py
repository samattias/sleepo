"""What goes when a source goes (review of 14 Dec 2026, DESIGN-MEMORY-REVIEW.md 4.8).

Records point at items in about twenty tables, most without a foreign key (mentions, graph_touches, tagged, history,
document cards and folders, task-link checks, claims' sources), and five purge paths each cleaned a different few: on
14 Dec 2026 1,639 graph-memory links, 71 document cards, 61 folders, 74 history actions and 65 attachment links pointed at
nothing. Deletion is exact only when derived data keeps its lineage and the delete follows it (Lightfoot, Nov 2026); and
derived copies of personal data must go with their source (the org's retention rule).

forget_items(con, ids) removes the items and everything derived from them alone: links, graph-memory touches, tags,
link checks, cards and folders of the document, task proposals, the reply SleePO was writing, the items' mail and chat rows
and attachments. What cites them among other sources keeps its other sources: a commitment's source and a history action's
item become empty, a claim loses that source. The search index, the passage index and the vectors drop the items on their
next sync (they are rebuilt from the database). `integrity(con)` counts what points at nothing; `repair(con)` removes it.
Deleted rows are overwritten on disk (db.connect turns on secure_delete).
"""
import json

from . import db

# (table, column, how): "delete" the row, "null" the column. Item-keyed tables only; documents are keyed by prefix below.
BY_ITEM = [
    ("mentions", "ref_id", "delete", "ref_type='item'"),
    ("tagged", "ref_id", "delete", "ref_type='item'"),
    ("graph_touches", "item_id", "delete", None),
    ("task_link_checks", "item_id", "delete", None),
    ("task_proposals", "item_id", "delete", None),
    ("reply_working", "item_id", "delete", None),
    ("response_calls", "item_id", "delete", None),
    ("reply_predrafts", "item_id", "delete", None),
    ("fact_sources", "item_id", "null", None),
    ("history_actions", "item_id", "null", None),
    ("mail_attachments", "item_id", "delete", None),
    ("mail_messages", "item_id", "delete", None),
    ("chat_attachments", "item_id", "delete", None),
    ("chat_messages", "item_id", "delete", None),
    ("meeting_shots", "note_item_id", "delete", None),
    ("positions", "item_id", "delete", None),          # where someone stood, from this message (assist/positions.py)
]
DOC_PREFIX = {"sharepoint": "sp", "acme-kb": "kb", "local": "lf"}


def _cols(con, t):
    try:
        return {r[1] for r in con.execute(f"PRAGMA table_info('{t}')")}
    except Exception:
        return set()


def _chunks(ids, n=400):
    ids = list(ids)
    for i in range(0, len(ids), n):
        yield ids[i:i + n]


def forget_items(con, ids):
    """Remove the items and what was derived from them alone. Returns {table: rows}. The caller commits."""
    ids = [int(i) for i in ids if i is not None]
    out = {}
    if not ids:
        return out
    for chunk in _chunks(ids):
        q = ",".join("?" * len(chunk))
        docs = [f"{DOC_PREFIX[r['source_id']]}-{r['id']}" for r in con.execute(f"SELECT id, source_id FROM items WHERE id IN ({q})", chunk)
                if r["source_id"] in DOC_PREFIX]
        atts = [f"ma-{r[0]}" for r in con.execute(f"SELECT id FROM mail_attachments WHERE item_id IN ({q})", chunk)] if "id" in _cols(con, "mail_attachments") else []
        atts += [f"ca-{r[0]}" for r in con.execute(f"SELECT id FROM chat_attachments WHERE item_id IN ({q})", chunk)] if "id" in _cols(con, "chat_attachments") else []
        for t, col, how, extra in BY_ITEM:
            if col not in _cols(con, t):
                continue
            where = f"{col} IN ({q})" + (f" AND {extra}" if extra else "")
            sql = f"DELETE FROM {t} WHERE {where}" if how == "delete" else f"UPDATE {t} SET {col}=NULL WHERE {where}"
            out[t] = out.get(t, 0) + con.execute(sql, chunk).rowcount
        if "ref" in _cols(con, "draft_research"):   # what a reply was checked against (assist/research.py)
            for k in ("reply", "prereply"):
                out["draft_research"] = out.get("draft_research", 0) + con.execute(f"DELETE FROM draft_research WHERE ref IN ({q})", [f"{k}:{i}" for i in chunk]).rowcount
        keys = docs + atts
        for t in ("doc_cards", "doc_folders"):
            if keys and "doc_id" in _cols(con, t):
                for kc in _chunks(keys):
                    out[t] = out.get(t, 0) + con.execute(f"DELETE FROM {t} WHERE doc_id IN ({','.join('?' * len(kc))})", kc).rowcount
        if keys and "ref_id" in _cols(con, "mentions"):   # attachment links are keyed by the attachment
            for kc in _chunks([int(k.split("-")[1]) for k in atts]):
                out["mentions"] = out.get("mentions", 0) + con.execute(
                    f"DELETE FROM mentions WHERE ref_type='attachment' AND ref_id IN ({','.join('?' * len(kc))})", kc).rowcount
        if "sources_json" in _cols(con, "claims"):
            for r in con.execute("SELECT id, sources_json FROM claims WHERE sources_json LIKE '%\"item\"%'").fetchall():
                src = json.loads(r["sources_json"] or "[]")
                kept = [s for s in src if not (s.get("ref_type") == "item" and s.get("ref_id") in chunk)]
                if len(kept) != len(src):
                    con.execute("UPDATE claims SET sources_json=? WHERE id=?", (json.dumps(kept), r["id"]))
                    out["claims"] = out.get("claims", 0) + 1
        for col in ("note_item_id", "event_item_id"):
            if col in _cols(con, "meetings"):
                con.execute(f"UPDATE meetings SET {col}=NULL WHERE {col} IN ({q})", chunk)
        out["items"] = out.get("items", 0) + con.execute(f"DELETE FROM items WHERE id IN ({q})", chunk).rowcount
    return out


# ------------------------------------------------------------------------------------------------ integrity
def _orphans(con):
    """(label, count SQL, repair SQL or None). Repairs delete derived rows that point at nothing, and re-point links to
    merged companies at the company they were merged into."""
    checks = [
        ("graph-memory links to topics that are gone", "FROM graph_touches g WHERE g.entity_type='topic' AND NOT EXISTS (SELECT 1 FROM topics t WHERE t.id=g.entity_id)",
         "DELETE FROM graph_touches WHERE entity_type='topic' AND entity_id NOT IN (SELECT id FROM topics)"),
        ("graph-memory reviews of topics that are gone", "FROM graph_changes g WHERE g.entity_type='topic' AND NOT EXISTS (SELECT 1 FROM topics t WHERE t.id=g.entity_id)",
         "DELETE FROM graph_changes WHERE entity_type='topic' AND entity_id NOT IN (SELECT id FROM topics)"),
        ("graph-memory links to items that are gone", "FROM graph_touches g WHERE NOT EXISTS (SELECT 1 FROM items i WHERE i.id=g.item_id)",
         "DELETE FROM graph_touches WHERE item_id NOT IN (SELECT id FROM items)"),
        ("document cards of files that are gone",
         "FROM doc_cards d WHERE (d.doc_id LIKE 'sp-%' OR d.doc_id LIKE 'lf-%' OR d.doc_id LIKE 'kb-%') AND NOT EXISTS (SELECT 1 FROM items i WHERE i.id=CAST(substr(d.doc_id, 4) AS INTEGER))",
         "DELETE FROM doc_cards WHERE (doc_id LIKE 'sp-%' OR doc_id LIKE 'lf-%' OR doc_id LIKE 'kb-%') AND CAST(substr(doc_id, 4) AS INTEGER) NOT IN (SELECT id FROM items)"),
        ("document cards of attachments that are gone",
         "FROM doc_cards d WHERE d.doc_id LIKE 'ma-%' AND NOT EXISTS (SELECT 1 FROM mail_attachments a WHERE a.id=CAST(substr(d.doc_id, 4) AS INTEGER))",
         "DELETE FROM doc_cards WHERE doc_id LIKE 'ma-%' AND CAST(substr(doc_id, 4) AS INTEGER) NOT IN (SELECT id FROM mail_attachments)"),
        ("document folders of files that are gone",
         "FROM doc_folders d WHERE ((d.doc_id LIKE 'sp-%' OR d.doc_id LIKE 'lf-%' OR d.doc_id LIKE 'kb-%') AND NOT EXISTS (SELECT 1 FROM items i WHERE i.id=CAST(substr(d.doc_id, 4) AS INTEGER))) "
         "OR (d.doc_id LIKE 'ma-%' AND NOT EXISTS (SELECT 1 FROM mail_attachments a WHERE a.id=CAST(substr(d.doc_id, 4) AS INTEGER)))",
         "DELETE FROM doc_folders WHERE ((doc_id LIKE 'sp-%' OR doc_id LIKE 'lf-%' OR doc_id LIKE 'kb-%') AND CAST(substr(doc_id, 4) AS INTEGER) NOT IN (SELECT id FROM items)) "
         "OR (doc_id LIKE 'ma-%' AND CAST(substr(doc_id, 4) AS INTEGER) NOT IN (SELECT id FROM mail_attachments))"),
        ("history actions whose item is gone", "FROM history_actions h WHERE h.item_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM items i WHERE i.id=h.item_id)",
         "UPDATE history_actions SET item_id=NULL WHERE item_id IS NOT NULL AND item_id NOT IN (SELECT id FROM items)"),
        ("attachment links whose attachment is gone",
         "FROM mentions m WHERE m.ref_type='attachment' AND NOT EXISTS (SELECT 1 FROM mail_attachments a WHERE a.id=m.ref_id)",
         "DELETE FROM mentions WHERE ref_type='attachment' AND ref_id NOT IN (SELECT id FROM mail_attachments)"),
        ("links to documents that are gone",
         "FROM mentions m WHERE m.entity_type='doc' AND NOT EXISTS (SELECT 1 FROM items i WHERE i.id=m.entity_id)",
         "DELETE FROM mentions WHERE entity_type='doc' AND entity_id NOT IN (SELECT id FROM items)"),
        ("links to companies merged into another", "FROM mentions m JOIN orgs o ON o.id=m.entity_id WHERE m.entity_type='org' AND o.merged_into IS NOT NULL",
         "UPDATE OR IGNORE mentions SET entity_id=(SELECT merged_into FROM orgs WHERE orgs.id=mentions.entity_id) "
         "WHERE entity_type='org' AND entity_id IN (SELECT id FROM orgs WHERE merged_into IS NOT NULL)"),
        ("items of a kind outside the list", f"FROM items WHERE kind NOT IN ({','.join(repr(k) for k in sorted(KINDS))})", None),
    ]
    return checks


KINDS = {"mail", "sent", "chat", "channel", "event", "note", "doc", "opportunity"}
LEGACY_KINDS = {("teams", "teams"): "chat", ("slack", "message"): "chat", ("slack", "slack"): "chat", ("calendar", "calendar"): "event"}


def kind_for(source_id, kind):
    """A bundle's kind checked against the list (review of 14 Dec 2026, 4.8: kinds were free text at ingest, so sent mail was
    stored as both 'mail' and 'sent' and old bundles left 'teams', 'message', 'slack', 'calendar'). None: not a known kind."""
    k = (kind or "").strip().lower()
    if (source_id, k) in LEGACY_KINDS:
        return LEGACY_KINDS[(source_id, k)]
    if source_id == "outlook.sent" and k == "mail":
        return "sent"
    return k if k in KINDS else None


def integrity(con):
    """[(label, count)] of what points at nothing or is outside the vocabularies. Reads only."""
    out = []
    for label, frm, _ in _orphans(con):
        try:
            out.append((label, con.execute(f"SELECT COUNT(*) {frm}").fetchone()[0]))
        except Exception:
            continue
    return out


def repair(con, log=print):
    """Remove the orphans `integrity` counts (they are derived rows) and re-point links to merged companies."""
    n = 0
    for label, frm, fix in _orphans(con):
        if not fix:
            continue
        try:
            k = con.execute(fix).rowcount
        except Exception as e:
            log(f"integrity: {label}: {e}")
            continue
        if k:
            log(f"integrity: {label}: {k} fixed")
            n += k
    if db.has_table(con, "mentions"):   # re-pointing can leave a duplicate the UPDATE OR IGNORE skipped
        n += con.execute("DELETE FROM mentions WHERE entity_type='org' AND entity_id IN (SELECT id FROM orgs WHERE merged_into IS NOT NULL)").rowcount
    shells = [r[0] for r in con.execute("SELECT id FROM items WHERE subject='(message older than the retention period)' AND text IS NULL")]
    if shells:   # emptied messages kept only because links pointed at them: the links go with them now
        forget_items(con, shells)
        log(f"integrity: {len(shells)} emptied messages and what pointed at them removed")
        n += len(shells)
    con.commit()
    return n
