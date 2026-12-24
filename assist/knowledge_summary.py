"""Knowledge › Summary (Sam, 16 Dec 2026: "a kind of knowledge summary page that shows all of the knowledge I have. So, how
many documents, how many relationships, how many meetings, how many emails ... its own kind of summary page"): everything
SleePO holds, counted, in four groups (conversations, relationships, documents, work and memory). Each tile is one kind of
thing with its total, what it is made of, how many came in the last 7 days and when the newest arrived, and opens the page
that lists it. Where a page or the sidebar already counts something, the tile uses the same rule, so the numbers agree:
Emails, Documents and the open pipeline are `api._store_counts`'s; companies are the Companies list's
(`companies.listing`); links follow the one display rule (`entities.shown_sql`). Personal meetings are left out, as
everywhere. Reads only: plain SELECTs, nothing written (GET /api/knowledge/summary)."""
from datetime import datetime, timedelta, timezone

WEEK = 7

# what a person is to the user, by people.affiliation (the Relationships page's own buckets), in the order shown
AFFILIATION = (("employee", "colleagues"), ("customer", "at customers"), ("partner", "at partners"), ("investor", "investors and board"),
               ("vendor", "at vendors"), ("external", "other outside people"), ("unclassified", "not classified yet"), ("former employee", "former colleagues"))
# the Companies list's sections, less our own
RELATION = (("customer", "customers"), ("prospect", "prospects"), ("partner", "partners"), ("investor", "investors"), ("vendor", "vendors"), ("other", "other"))
# what a link points at (mentions.entity_type)
LINKED_TO = (("person", "to people"), ("initiative", "to bets"), ("org", "to companies"), ("task", "to tasks"),
             (("product", "roadmap", "ticket"), "to products, roadmap and tickets"), ("doc", "to documents"))


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _one(con, sql, args=()):
    try:
        r = con.execute(sql, args).fetchone()
    except Exception:   # a table an older database does not have yet
        return None
    return r[0] if r else None


def _n(con, sql, args=()):
    return _one(con, sql, args) or 0


def _rows(con, sql, args=()):
    try:
        return con.execute(sql, args).fetchall()
    except Exception:
        return []


def _parts(pairs):
    """[(label, n)] → the tile's breakdown, zeros left out."""
    return [{"label": label, "n": int(n)} for label, n in pairs if n]


def _tile(key, label, n, to, parts=(), new=None, last=None, note="", when="newest"):
    """when: what `last` is (the newest item, the last pull, the last activity), for the tile's foot."""
    return {"key": key, "label": label, "n": int(n or 0), "to": to, "parts": list(parts), "new": new, "last": last, "when": when, "note": note}


def _mail(con, since, now):
    src = "source_id IN ('outlook.inbox', 'outlook.sent')"
    n = _n(con, f"SELECT COUNT(*) FROM items WHERE {src}")
    received = _n(con, "SELECT COUNT(*) FROM items WHERE source_id='outlook.inbox'")
    sent = _n(con, "SELECT COUNT(*) FROM items WHERE source_id='outlook.sent'")
    threads = _n(con, "SELECT COUNT(DISTINCT conversation_id) FROM mail_messages WHERE conversation_id IS NOT NULL AND conversation_id != ''")
    noise = _n(con, f"SELECT COUNT(*) FROM items WHERE {src} AND noise=1")
    return _tile("mail", "Emails", n, "/inbox", _parts([("received", received), ("sent", sent), ("threads", threads)]),
                 new=_n(con, f"SELECT COUNT(*) FROM items WHERE {src} AND ts >= ? AND ts <= ?", (since, now)),
                 last=_one(con, f"SELECT MAX(ts) FROM items WHERE {src} AND ts <= ?", (now,)),
                 note=f"{noise:,} automated or noise" if noise else "")


def _messages(con, since, now):
    """The messages themselves (chat_messages), as the Messages page shows them: older summary-only rows are not counted."""
    base = "FROM chat_messages cm JOIN items i ON i.id=cm.item_id"
    n = _n(con, f"SELECT COUNT(*) {base}")
    by_app = {r[0]: r[1] for r in _rows(con, f"SELECT cm.source_id, COUNT(*) {base} GROUP BY cm.source_id")}
    by_kind = {r[0]: r[1] for r in _rows(con, f"SELECT COALESCE(cm.conversation_kind, ''), COUNT(*) {base} GROUP BY 1")}
    convs = _n(con, f"SELECT COUNT(DISTINCT cm.source_id || ':' || cm.conversation_id) {base} WHERE cm.conversation_id IS NOT NULL")
    return _tile("messages", "Teams and Slack messages", n, "/messages",
                 _parts([("Teams", by_app.get("teams", 0)), ("Slack", by_app.get("slack", 0)), ("conversations", convs)]),
                 new=_n(con, f"SELECT COUNT(*) {base} WHERE cm.sent_at >= ? AND cm.sent_at <= ?", (since, now)),
                 last=_one(con, f"SELECT MAX(cm.sent_at) {base} WHERE cm.sent_at <= ?", (now,)),
                 note=" · ".join(x for x in (f"{by_kind.get('dm', 0):,} in direct messages" if by_kind.get("dm") else "",
                                             f"{by_kind.get('group', 0) + by_kind.get('meeting', 0):,} in group and meeting chats" if by_kind.get("group") or by_kind.get("meeting") else "",
                                             f"{by_kind.get('channel', 0):,} in channels" if by_kind.get("channel") else "") if x))


def _meetings(con, since, now):
    """Recorded meetings (Granola notes matched or not to the calendar), personal ones out; hours from the calendar slot, or how
    long the recording ran when there is none."""
    base = "FROM meetings m JOIN items i ON i.id=m.note_item_id WHERE COALESCE(m.status, '') != 'personal'"
    n = _n(con, f"SELECT COUNT(*) {base}")
    heard = "COALESCE((SELECT MAX(s.last_t) FROM meeting_speakers s WHERE s.meeting_id=m.id), 0) / 3600.0"
    hours = _one(con, f"SELECT SUM(CASE WHEN m.ends_at > m.starts_at AND julianday(m.ends_at) - julianday(m.starts_at) < 0.5 "
                      f"THEN (julianday(m.ends_at) - julianday(m.starts_at)) * 24 ELSE {heard} END) {base}")
    speakers = _n(con, f"SELECT COUNT(*) {base} AND EXISTS (SELECT 1 FROM meeting_speakers s WHERE s.meeting_id=m.id)")
    cal = "source_id='calendar' AND kind='event' AND noise=0 AND json_extract(payload, '$.removed') IS NULL"
    events = _n(con, f"SELECT COUNT(*) FROM items WHERE {cal}")
    return _tile("meetings", "Meetings recorded", n, "/meetings",
                 _parts([("hours", round(hours) or 1 if hours else 0), ("with who said what", speakers), ("calendar events", events)]),
                 new=_n(con, f"SELECT COUNT(*) {base} AND m.starts_at >= ? AND m.starts_at <= ?", (since, now)),
                 last=_one(con, f"SELECT MAX(m.starts_at) {base} AND m.starts_at <= ?", (now,)))


def _people(con):
    rows = {r[0]: r[1] for r in _rows(con, "SELECT COALESCE(NULLIF(affiliation, ''), 'unclassified'), COUNT(*) FROM people WHERE COALESCE(is_me, 0)=0 GROUP BY 1")}
    known = {k for k, _ in AFFILIATION}
    other = sum(v for k, v in rows.items() if k not in known)
    pairs = [(label, rows.get(k, 0) + (other if k == "unclassified" else 0)) for k, label in AFFILIATION]
    return _tile("people", "People", sum(rows.values()), "/people", _parts(pairs))


def _companies(con):
    from . import companies
    try:
        rows = [x for x in companies.listing(con, logos=False) if x["relation"] != "ours"]
    except Exception:
        rows = []
    by = {}
    for x in rows:
        by[x["relation"]] = by.get(x["relation"], 0) + 1
    return _tile("companies", "Companies", len(rows), "/companies", _parts([(label, by.get(k, 0)) for k, label in RELATION]),
                 last=max((x["last"] for x in rows if x.get("last")), default=None), when="last activity")


def _links(con):
    """Links between things SleePO shows (the one display rule): an email to its people, a meeting to its bet, a document to
    its company. What the Explore graph and every "Linked to" strip are drawn from. No count of new ones: the morning's full
    re-link dates most links again."""
    from . import entities
    shown = entities.shown_sql("m")
    by = {r[0]: r[1] for r in _rows(con, f"SELECT m.entity_type, COUNT(*) FROM mentions m WHERE {shown} GROUP BY 1")}
    pairs = [(label, sum(by.get(k, 0) for k in (key if isinstance(key, tuple) else (key,)))) for key, label in LINKED_TO]
    return _tile("links", "Connections", sum(by.values()), "/explore/graph", _parts(pairs))


def _files(con, since, now):
    """Files from SharePoint and OneDrive, and on this Mac (the Documents page lists them)."""
    where = "(source_id='local' OR (kind='doc' AND source_id='sharepoint'))"
    sp = _n(con, "SELECT COUNT(*) FROM items WHERE kind='doc' AND source_id='sharepoint'")
    local = _n(con, "SELECT COUNT(*) FROM items WHERE source_id='local'")
    return _tile("files", "Files", sp + local, "/documents", _parts([("SharePoint and OneDrive", sp), ("on this Mac", local)]),
                 new=_n(con, f"SELECT COUNT(*) FROM items WHERE {where} AND ts >= ? AND ts <= ?", (since, now)),
                 last=_one(con, f"SELECT MAX(ts) FROM items WHERE {where} AND ts <= ?", (now,)), when="newest change")


def _attachments(con, since, now):
    """Files attached to email (not pictures inside the text) and files shared in Teams and Slack chats."""
    mail = "FROM mail_attachments a JOIN mail_messages m ON m.item_id=a.item_id JOIN items i ON i.id=a.item_id WHERE a.is_inline=0"
    chat = "FROM chat_attachments a JOIN chat_messages m ON m.item_id=a.item_id JOIN items i ON i.id=a.item_id"
    n_mail, n_chat = _n(con, f"SELECT COUNT(*) {mail}"), _n(con, f"SELECT COUNT(*) {chat}")
    last = max((x for x in (_one(con, f"SELECT MAX(i.ts) {mail} AND i.ts <= ?", (now,)), _one(con, f"SELECT MAX(m.sent_at) {chat} WHERE m.sent_at <= ?", (now,))) if x), default=None)
    return _tile("attachments", "Attachments", n_mail + n_chat, "/documents", _parts([("in email", n_mail), ("shared in chats", n_chat)]),
                 new=_n(con, f"SELECT COUNT(*) {mail} AND i.ts >= ? AND i.ts <= ?", (since, now)) + _n(con, f"SELECT COUNT(*) {chat} WHERE m.sent_at >= ? AND m.sent_at <= ?", (since, now)),
                 last=last)


def _reference(con, since, now):
    """The company knowledge base's notes (on the Documents page) and the product docs' pages (read by search and Ask
    SleePO), both mirrored weekly (assist/kb_sync.py)."""
    where = "kind='doc' AND source_id IN ('acme-kb', 'public-docs')"
    kb = _n(con, "SELECT COUNT(*) FROM items WHERE kind='doc' AND source_id='acme-kb'")
    product = _n(con, "SELECT COUNT(*) FROM items WHERE kind='doc' AND source_id='public-docs'")
    return _tile("reference", "Knowledge base", kb + product, "/documents", _parts([("knowledge base notes", kb), ("product docs pages", product)]),
                 new=_n(con, f"SELECT COUNT(*) FROM items WHERE {where} AND ts >= ? AND ts <= ?", (since, now)) or None,
                 last=_one(con, f"SELECT MAX(pulled_at) FROM items WHERE {where}"), when="mirrored")


def _bets(con, since):
    active = _n(con, "SELECT COUNT(*) FROM initiatives WHERE COALESCE(active, 1)=1 AND merged_into IS NULL")
    topics = _n(con, "SELECT COUNT(*) FROM topics WHERE status='current'")
    pinned = _n(con, "SELECT COUNT(*) FROM topics WHERE status='current' AND pinned_at IS NOT NULL")
    return _tile("initiatives", "Bets", active, "/initiatives", _parts([("topics top of mind", topics), ("pinned", pinned)]),
                 last=_one(con, "SELECT MAX(last_ts) FROM topics WHERE status='current'"), when="last discussed")


def _tasks(con):
    """Tasks on the user's list and the suggestions waiting for them; the open-items register (replies owed, promises, waits)
    under it."""
    top = {r[0]: r[1] for r in _rows(con, "SELECT status, COUNT(*) FROM tasks WHERE parent_id IS NULL GROUP BY status")}
    loops = {r[0]: r[1] for r in _rows(con, "SELECT kind, COUNT(*) FROM loops WHERE status IN ('open', 'snoozed') GROUP BY kind")}
    on_list, suggested = top.get("open", 0) + top.get("snoozed", 0), top.get("suggested", 0)
    owed = [(loops.get("reply", 0), "replies owed"), (loops.get("promise", 0) + loops.get("decision", 0), "promises"), (loops.get("waiting", 0), "waiting on others")]
    n_open = sum(n for n, _ in owed)
    return _tile("tasks", "Tasks", on_list + suggested, "/tasks", _parts([("on your list", on_list), ("suggested", suggested), ("done", top.get("done", 0))]),
                 note=f"{n_open:,} open items: " + ", ".join(f"{n:,} {label}" for n, label in owed if n) if n_open else "")


def _memories(con, since):
    rows = _rows(con, "SELECT kind, people_json FROM memories WHERE status='active'")
    people = sum(1 for r in rows if (r[1] or "[]") not in ("[]", "", "null"))
    by = {}
    for r in rows:
        by[r[0]] = by.get(r[0], 0) + 1
    return _tile("memories", "Memories", len(rows), "/memory",
                 _parts([("facts", by.get("fact", 0)), ("preferences", by.get("preference", 0)), ("corrections", by.get("correction", 0)), ("about people", people)]),
                 new=_n(con, "SELECT COUNT(*) FROM memories WHERE status='active' AND created_at >= ?", (since,)) or None,
                 last=_one(con, "SELECT MAX(COALESCE(updated_at, created_at)) FROM memories WHERE status='active'"), when="updated")


def _roadmap(con):
    by = {r[0]: r[1] for r in _rows(con, "SELECT COALESCE(horizon, ''), COUNT(*) FROM roadmap_items GROUP BY 1")}
    shipped = sum(v for k, v in by.items() if k.lower() == "shipped")
    return _tile("roadmap", "Roadmap items", sum(by.values()), "/roadmap", _parts([("planned", sum(by.values()) - shipped), ("shipped", shipped)]),
                 last=_one(con, "SELECT MAX(updated_at) FROM roadmap_items"), when="read from the workbook")


def _pipeline(con, since):
    opp = "source_id='salesforce' AND kind='opportunity' AND noise=0"
    open_ = _n(con, f"SELECT COUNT(*) FROM items WHERE {opp} AND COALESCE(json_extract(payload, '$.is_open'), 1) <> 0")
    closed = _n(con, f"SELECT COUNT(*) FROM items WHERE {opp} AND COALESCE(json_extract(payload, '$.is_open'), 1) = 0")
    return _tile("pipeline", "Open opportunities", open_, "/pipeline", _parts([("closed deals", closed)]),
                 last=_one(con, f"SELECT MAX(pulled_at) FROM items WHERE {opp}"), note="from Salesforce, company and deal data only", when="pulled")


def build(con, now=None):
    """The page: groups of tiles, and the line under the title (how much, over what span, how much this week)."""
    at = now or datetime.now(timezone.utc)
    now_s, since = _iso(at), _iso(at - timedelta(days=WEEK))
    conv = [_mail(con, since, now_s), _messages(con, since, now_s), _meetings(con, since, now_s)]
    rel = [_people(con), _companies(con), _links(con)]
    docs = [_files(con, since, now_s), _attachments(con, since, now_s), _reference(con, since, now_s)]
    read = _n(con, "SELECT COUNT(*) FROM doc_cards")
    work = [_bets(con, since), _tasks(con), _memories(con, since), _roadmap(con), _pipeline(con, since)]
    groups = [
        {"key": "conversations", "label": "Conversations", "tiles": conv},
        {"key": "relationships", "label": "Relationships", "tiles": rel},
        {"key": "documents", "label": "Documents", "tiles": docs, "note": f"{read:,} read and summarised by SleePO" if read else ""},
        {"key": "work", "label": "Work and memory", "tiles": [t for t in work if t["n"] or t["parts"]]},
    ]
    held = conv + docs   # the records themselves: emails, messages, meetings and files
    # since when: the oldest email or meeting (some Teams rows carry a placeholder date of 1 January)
    first = _one(con, "SELECT MIN(ts) FROM items WHERE source_id IN ('outlook.inbox', 'outlook.sent', 'granola') AND ts <= ?", (now_s,))
    return {"built": now_s, "week": WEEK, "groups": groups,
            "total": sum(t["n"] for t in held), "new": sum(t["new"] or 0 for t in held), "people": rel[0]["n"], "companies": rel[1]["n"],
            "links": rel[2]["n"], "first": first, "last": max((t["last"] for t in held if t["last"]), default=None)}
