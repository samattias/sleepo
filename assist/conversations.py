"""The Messages page's conversations, grouped on the server (Sam, 23 Dec 2026: "Speed up Messages").

The page used to download every stored Teams and Slack message (4.2 MB, and only the newest 5,000), group them in the
browser, and do both again on every change in the database. Now it asks for the list (listing: names, apps, counts, dates)
and for the newest messages of the one conversation it shows (thread); searching reads every message here (q).

The rules are the page's own, moved here unchanged:
- a chat's id says what it is and which it is (id_kind): the pulls named one chat many ways ("DM Rowan", "1:1 chat", "Slack
  bridge channel c9fae7"), so a name decides only for the few old rows without a real id;
- a direct message with a known person, by any name they go by, is one conversation across Teams and Slack;
- a group or meeting chat has one title (chatsync.chat_titles), a channel its own name;
- a message two pulls stored twice shows once, the copy kept being the one that links back to the app;
- rows that hold only an old summary (no chat_messages row) are left out, and noise unless it is asked for.

Reads only. The grouping is kept in memory until the database changes, or its caller's `stamp` does."""
import json
import re
import threading
from datetime import datetime, timezone

from . import chatsync, profile

APPS = ("teams", "slack")
PAGE = 80              # messages shown when a conversation opens; scrolling up asks for more
MAX_PAGE = 5000
TWIN_SECS = 5 * 60     # the same text from the same sender this close together is one message stored twice
RELAY = re.compile(r"^\[slack\] <[^>]*>\s*")   # what the Slack bridge puts before a message; a relayed picture is nothing else
_CACHE = {}            # noise -> (stamp, groups)
_LOCK = threading.Lock()

DM_PREFIX = re.compile(r"^(?:dm\s*:?\s*(?:with\s+)?|1:1\s+chat\s+(?:with\s+)?|chat\s*:?\s*(?:with\s+)?|direct\s+message\s+(?:with\s+)?)", re.I)


def kind_of(thread, item_kind=None, conv_kind=None):
    """dm, group or channel, from the type the pull stored and the name it gave. A channel post's own kind wins over a name
    that looks like a direct message ("Acme All channel"); a name that is one person's chat wins over a stored "group"."""
    t = thread.lower()
    if conv_kind == "channel" or item_kind == "channel" or t.startswith("#") or re.search(r"\bchannel\b|slack bridge", t):
        return "channel"
    if re.search(r"\b1:1\b|^dm\b|^chat with [^,/+]+$|^chat with [^,/+(]+\(", t) and not re.search(r"\bgroup\b", t):
        return "dm"
    if conv_kind in ("group", "meeting") or re.search(r"\bgroup\b|\bmeeting chat\b", t) or re.search(r"\S\s*/\s*\S+\s*/\s*\S", t):
        return "group"   # "Gray / Tatum / Sam chat"
    if conv_kind == "dm":
        return "dm"
    if t.startswith(("group", "meeting chat")) or re.search(r"\((group|meeting) chat\)\s*$", t) or re.search(r",|\+\s*\d", t):
        return "group"
    return "dm"


def id_kind(source, cid, stored=None):
    """dm, meeting, group or channel from a Teams or Slack conversation id; None for an id a pull made up, or none at all."""
    c = cid or ""
    if source == "teams":
        return "dm" if c.endswith("@unq.gbl.spaces") else "meeting" if c.startswith("19:meeting_") else "group" if c.endswith("@thread.v2") \
            else "channel" if c.endswith(("@thread.skype", "@thread.tacv2")) else None
    if re.fullmatch(r"D[A-Z0-9]{8,}", c):
        return "dm"
    return ("group" if stored == "group" else "channel") if re.fullmatch(r"[CG][A-Z0-9]{8,}", c) else None


def _channel(names):
    """(a channel's name, its team where a pull gave it), from the names the pulls used, newest first."""
    name = team = None
    for n in names:
        n = (n or "").strip()
        m = re.match(r"^(?:teams|slack) channel:\s*(?!slack bridge)(.+)$", n, re.I) or re.match(r"^(#\S+)$", n)
        t = re.match(r"^channel\s+([^/]+?)\s*/\s*(.+)$", n, re.I)
        name = name or (m.group(1).strip() if m else None)
        if t and not team and (not name or t.group(2).strip().lower() == name.lower()):
            name, team = name or t.group(2).strip(), t.group(1).strip()
    return name or _title(names[0] or "Channel (name not recorded)"), team


def _key(source, thread):
    """ "DM Gray" and "DM Gray Selby" are the same conversation."""
    t = re.sub(r"^DM\s+", "DM ", thread.strip(), flags=re.I).lower()
    return f"{source}|" + re.sub(r"^(dm \S+)\s+\S+$", r"\1", t)


def _title(thread):
    if thread.strip() == "DM":
        return "Direct messages (person not recorded)"
    t = thread
    for p in (r"^DM\s+", r"^Group DM\s+", r"^group chat\s+", r"^meeting chat\s+", r"^channel\s+"):
        t = re.sub(p, "", t, flags=re.I)
    return t or "Direct message"


def split_dm(thread):
    """(the other person's name, the topic) of a direct message, from the many names the pulls give one: "DM: Finley Kirby",
    "1:1 chat Ellis Ingram", "Chat with Gray Selby (naming prefix)", "Ellis Ingram (DM)", "Sam / Ellis Ingram"."""
    t, topic = thread.strip(), ""
    m = re.search(r"\s*\(([^)]*)\)\s*$", t)
    if m:
        t = t[:m.start()].strip()
        if m.group(1).strip().lower() != "dm":
            topic = m.group(1).strip()
    name = re.sub(r"\s+(dm|1:1|chat)$", "", DM_PREFIX.sub("", t), flags=re.I).strip()
    parts = [x for x in re.split(r"\s*[,/]\s*", name) if x and not profile.is_me(x)]
    return (parts[0] if len(parts) == 1 else name), topic


def _people(con):
    """A lookup from a name to (id, name), for merging direct messages: only a sure match counts, the full name, another
    full name they go by (people_aliases), or a first name nobody else has."""
    full, firsts = {}, {}
    for r in con.execute("SELECT id, name FROM people WHERE COALESCE(is_me, 0)=0 ORDER BY id"):
        if profile.mentions_me(r["name"]):
            continue
        full[r["name"].lower()] = (r["id"], r["name"])
        firsts.setdefault(r["name"].split(" ")[0].lower(), []).append((r["id"], r["name"]))
    by_id = {p[0]: p for p in full.values()}
    for r in con.execute("SELECT alias, person_id FROM people_aliases WHERE alias LIKE '% %' AND alias NOT LIKE '%@%'"):
        if r["person_id"] in by_id:
            full.setdefault(r["alias"].lower(), by_id[r["person_id"]])

    def find(name):
        k = name.lower()
        one = firsts.get(k) or []
        return full.get(k) or (one[0] if " " not in k and len(one) == 1 else None)
    return find


def _secs(ts):
    m = re.match(r"(\d{4}-\d\d-\d\d)(?:T(\d\d:\d\d)(:\d\d)?)?", ts or "")
    if not m:
        return 0
    return datetime.fromisoformat(f"{m.group(1)}T{m.group(2) or '00:00'}{m.group(3) or ':00'}").replace(tzinfo=timezone.utc).timestamp()


def _utc(ts):
    """A few early pulls stored times without their zone; they are UTC like the rest, and a browser reads them as local."""
    return ts + "Z" if re.search(r"T\d\d:\d\d(:\d\d(\.\d+)?)?$", ts) else ts


def _alike(a, b):
    """Two texts of one message, as two pulls wrote it down (a mention as a name or an id, a link in full or not), not two
    messages sent in the same second."""
    x, y = set(re.findall(r"\w+", a)), set(re.findall(r"\w+", b))
    return a == b or not x or not y or len(x & y) >= 0.6 * min(len(x), len(y))


def _once(items):
    """The messages oldest first with each shown once, and {the copy left out: the copy kept}. The same message is the same
    sender in the same app at the same second with much the same words, or with the same text (20+ characters) within five
    minutes."""
    kept, alias = [], {}
    for i in items:
        exact = not i["ts"].endswith(":00Z")   # a time to the second, not a date or a rounded minute
        j = len(kept) - 1
        while j >= 0 and i["secs"] - kept[j]["secs"] <= TWIN_SECS:
            k = kept[j]
            if k["source_id"] == i["source_id"] and k["from_name"] == i["from_name"] and (
                    (exact and k["ts"] == i["ts"] and _alike(k["norm"], i["norm"])) or (len(RELAY.sub("", i["norm"])) >= 20 and k["norm"] == i["norm"])):
                break
            j -= 1
        if j < 0 or i["secs"] - kept[j]["secs"] > TWIN_SECS:
            kept.append(i)
        elif i["url"] and not kept[j]["url"]:
            alias[kept[j]["id"]] = i["id"]
            kept[j] = i
        else:
            alias[i["id"]] = kept[j]["id"]
    return kept, alias


def _dm(key, msgs, find):
    """(key, title, person) of a one-to-one chat: who it is with by the names its messages carry, else by who else wrote in
    it, so a message a pull stored under "1:1 chat" or "Chat (PLT document)" joins the rest."""
    names = {}
    for m in msgs:
        n = split_dm(m["thread"] or "")[0]
        if n and n.lower() != "dm":
            names[n] = names.get(n, 0) + 1
    writers = [m["from_name"] for m in msgs if m["from_name"] and not (profile.is_me(m["from_name"]) or profile.mentions_me(m["from_name"]))]
    found = {}
    for n, count in [*names.items(), *((w, 1) for w in writers)]:
        p = find(n)
        if p:
            found[p] = found.get(p, 0) + count
    if found:
        p = max(found, key=found.get)
        return f"dm|p-{p[0]}", p[1], p
    mine = next((n for n in names if profile.is_me(n) or profile.mentions_me(n)), None)
    if mine and len(names) == 1 and not writers:
        return key, f"{mine} (you)", None   # his notes to himself
    others = {n: c for n, c in names.items() if n != mine}
    return key, max(others, key=others.get) if others else writers[0] if writers else "Direct message", None


def describe(con, item_id):
    """{kind, title, person (their name, for a direct message with someone SleePO knows)} of the chat a message is in, named as
    the Messages page names it, or None when its id does not say (an old row). Reads that chat only."""
    m = con.execute("SELECT source_id, conversation_id, conversation_kind FROM chat_messages WHERE item_id=?", (int(item_id),)).fetchone()
    kind = m and id_kind(m["source_id"], m["conversation_id"], m["conversation_kind"])
    if not kind:
        return None
    cid = m["conversation_id"]
    msgs = [dict(r) for r in con.execute("SELECT conversation_name AS thread, author AS from_name FROM chat_messages WHERE source_id=? AND conversation_id=? "
                                         "ORDER BY sent_at DESC", (m["source_id"], cid))]
    person = None
    if kind == "dm":
        _, title, person = _dm("", msgs, _people(con))
    elif kind == "channel":
        title = _channel(list(dict.fromkeys(x["thread"] for x in msgs)))[0]
    else:
        title = chatsync.chat_titles(con, [cid]).get(cid) or "Group chat"
    return {"kind": kind, "title": title, "person": person[1] if person else None}


def _build(con, noise):
    rows = [dict(r) for r in con.execute(
        "SELECT i.id, i.source_id, i.kind, i.ts, i.from_name, i.thread, i.url, COALESCE(i.noise, 0) AS noise, "
        "m.conversation_kind AS conv_kind, m.conversation_id AS conv_id, m.body_text AS body "
        "FROM chat_messages m JOIN items i ON i.id=m.item_id WHERE i.source_id IN ('teams', 'slack') "
        "ORDER BY i.source_id DESC, i.ts DESC, i.id")]
    hidden = {a: 0 for a in APPS}
    if not noise:
        for r in rows:
            hidden[r["source_id"]] += bool(r["noise"])
        rows = [r for r in rows if not r["noise"]]
    chats = {}
    for r in rows:
        r["id_kind"] = id_kind(r["source_id"], r["conv_id"], r["conv_kind"])
        if r["id_kind"]:
            chats.setdefault((r["source_id"], r["conv_id"]), []).append(r)
    titles = chatsync.chat_titles(con, [r["conv_id"] for r in rows if r["conv_id"] and (r["id_kind"] in ("group", "meeting") or (not r["id_kind"] and r["conv_kind"] in ("group", "meeting")))])
    find, named, convs = _people(con), {}, {}
    who = {}   # (app, chat id) -> (key, title, person)
    for (app, cid), msgs in chats.items():
        kind, key = msgs[0]["id_kind"], f"{app}|chat|{cid}"
        if kind == "dm":
            who[app, cid] = _dm(key, msgs, find)
        elif kind == "channel":
            title, team = _channel(list(dict.fromkeys(m["thread"] for m in msgs)))
            who[app, cid] = (key, title, None, team)
        else:
            who[app, cid] = (key, titles.get(cid) or "Group chat", None)
    alike = {}   # two channels of one name in different teams ("General"): say the team where a pull gave it
    for k, w in who.items():
        if len(w) == 4:
            alike.setdefault((k[0], w[1].lower()), []).append(k)
    for ks in alike.values():
        for k in ks:
            key, title, _, team = who[k]
            who[k] = (key, f"{title} ({team})" if len(ks) > 1 and team else title, None)
    for r in rows:
        thread = r["thread"] or ("Slack" if r["source_id"] == "slack" else "Teams")
        at = (r["source_id"], thread, r["kind"], r["conv_kind"], r["conv_id"])
        if at not in named:   # a chat's messages share their name: work it out once
            kind = r["id_kind"]
            if kind:
                key, title, person = who[r["source_id"], r["conv_id"]]
                topic = split_dm(thread)[1] if kind == "dm" else ""
            else:   # no real id: by its name
                kind, key, title, topic, person = kind_of(thread, r["kind"], r["conv_kind"]), _key(r["source_id"], thread), _title(thread), "", None
                if kind == "dm":
                    name, about = split_dm(thread)
                    person = find(name) if name else None
                    if person:
                        key, title, topic = f"dm|p-{person[0]}", person[1], about
                elif kind == "group" and r["conv_kind"] in ("group", "meeting") and titles.get(r["conv_id"]):
                    key, title = f"{r['source_id']}|chat|{r['conv_id']}", titles[r["conv_id"]]
            named[at] = (kind, key, title, topic, person)
        kind, key, title, topic, person = named[at]
        c = convs.get(key)
        if not c:
            c = convs[key] = {"key": key, "kind": kind, "title": title, "person": f"p-{person[0]}" if person else None, "items": []}
        elif not c["person"] and kind == "dm" and len(title) > len(c["title"]):
            c["title"] = title
        r["ts"] = _utc(r["ts"])
        r["topic"], r["secs"], r["norm"] = topic, _secs(r["ts"]), " ".join((r.pop("body") or "").split()).lower()
        c["items"].append(r)
    where, by_key = {}, {}
    for c in convs.values():
        c["last"] = max(i["ts"] for i in c["items"])
        items, alias = _once(sorted(c["items"], key=lambda i: i["ts"]))
        for i in items:
            where[i["id"]] = (c["key"], i["id"])
        for a, b in alias.items():
            while b in alias:   # the kept copy was itself replaced by a later one with a link
                b = alias[b]
            where[a] = (c["key"], b)
        senders = {}
        for i in items:
            if i["from_name"] and not profile.mentions_me(i["from_name"]):
                senders[i["from_name"]] = senders.get(i["from_name"], 0) + 1
        apps = {}
        for a in APPS:
            mine = [i for i in items if i["source_id"] == a]
            if mine:
                apps[a] = {"count": len(mine), "newest": mine[-1]["id"], "link": next((i["url"] for i in reversed(mine) if i["url"]), None)}
        c.update(items=[{"id": i["id"], "source_id": i["source_id"], "topic": i["topic"]} for i in items], apps=apps,
                 newest=items[-1]["id"], count=len(items), senders=sorted(senders, key=lambda n: -senders[n]))
        by_key[c["key"]] = c
    return {"list": sorted(convs.values(), key=lambda c: c["last"], reverse=True), "by_key": by_key, "where": where, "hidden": hidden}


def groups(con, noise=False, stamp=None):
    """The grouped conversations, built again only when `stamp` (the database's fingerprint) has changed."""
    if stamp is None:
        return _build(con, noise)
    with _LOCK:   # one build at a time: the list and the open conversation are asked for together
        kept = _CACHE.get(bool(noise))
        if not kept or kept[0] != stamp:
            kept = _CACHE[bool(noise)] = (stamp, _build(con, noise))
        return kept[1]


def _matching(con, q):
    """The ids of the messages that hold q, in their subject, text, sender or full body, whatever the case."""
    q = q.lower()
    return {r[0] for r in con.execute(
        "SELECT i.id, i.subject, i.text, i.from_name, m.body_text FROM chat_messages m JOIN items i ON i.id=m.item_id")
        if q in " ".join(x or "" for x in tuple(r)[1:]).lower()}


def listing(con, noise=False, q="", stamp=None):
    """The conversation list, newest first, without any message text. With q: those whose name or messages hold it."""
    g, q = groups(con, noise, stamp), (q or "").strip()
    out = g["list"]
    if q:
        hits = _matching(con, q)
        out = [c for c in out if q.lower() in c["title"].lower() or any(i["id"] in hits for i in c["items"])]
    return {"conversations": [{k: c[k] for k in ("key", "kind", "title", "person", "last", "newest", "count", "apps", "senders")} for c in out],
            "hidden": g["hidden"]}


def thread(con, key, noise=False, q="", app="", limit=PAGE, include=None, stamp=None):
    """The newest `limit` messages of one conversation, oldest first, in full with their files; `include` reaches back far
    enough to hold that message. `earlier` is how many are left. None when there is no such conversation."""
    c = groups(con, noise, stamp)["by_key"].get(key)
    if not c:
        return None
    items, q = [i for i in c["items"] if not app or i["source_id"] == app], (q or "").strip()
    if q and q.lower() not in c["title"].lower():
        hits = _matching(con, q)
        items = [i for i in items if i["id"] in hits]
    start = max(0, len(items) - max(1, min(int(limit or PAGE), MAX_PAGE)))
    if include:
        at = next((n for n, i in enumerate(items) if i["id"] == int(include)), None)
        if at is not None:
            start = min(start, max(0, at - 20))
    shown = items[start:]
    return {"key": key, "items": _full(con, shown), "earlier": start}


def _full(con, items):
    from . import file_review, links
    rows, files = {}, {}
    for n in range(0, len(items), 500):
        ids = [i["id"] for i in items[n:n + 500]]
        mark = ",".join("?" * len(ids))
        for r in con.execute("SELECT i.id, i.source_id, i.ts, i.from_name, i.url, COALESCE(i.noise, 0) AS noise, m.body_text AS body, m.links_json "
                             f"FROM items i JOIN chat_messages m ON m.item_id=i.id WHERE i.id IN ({mark})", ids):
            rows[r["id"]] = dict(r)
        for a in con.execute(f"SELECT id, item_id, name, content_type, size, url FROM chat_attachments WHERE item_id IN ({mark}) ORDER BY id", ids):
            files.setdefault(a["item_id"], []).append(dict(a))
    held = links.held(con) if files else set()   # SleePO holds the file's text
    done = file_review.summaries([a["id"] for xs in files.values() for a in xs]) if files else {}
    out = []
    for i in items:
        r = rows.get(i["id"])
        if not r:   # removed since the grouping
            continue
        r["ts"] = _utc(r["ts"])
        r["links"] = json.loads(r.pop("links_json") or "[]")
        r["attachments"] = [{**{k: a[k] for k in ("id", "name", "content_type", "size", "url")}, "read": links.is_held(held, a["url"]),
                             "review": done.get(a["id"])} for a in files.get(i["id"], [])]
        out.append({**r, "topic": i["topic"]})
    return out


def find(con, item_id, noise=False, stamp=None):
    """Which conversation a message is in: {key, item (the copy shown), noise (only there with noise shown)}, or None."""
    for n in ([True] if noise else [False, True]):
        at = groups(con, n, stamp)["where"].get(int(item_id))
        if at:
            return {"key": at[0], "item": at[1], "noise": n and not noise}
    return None
