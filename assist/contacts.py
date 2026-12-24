"""People outside the company as people (review of 14 Dec 2026, DESIGN-MEMORY-REVIEW.md 4.4: "people first" stopped at
colleagues; in the last 90 days 259 senders had no person record against 63 that did, so the customers and partners that
briefs and replies most need had no record to join on, only names and addresses in text).

`sync` (assist.cli contacts, after the linker in the full refresh) makes a person of an outside address the user deals
with: any address the user wrote to, and one seen at least twice in non-noise mail and meetings that the user met, that
wrote on a thread with a colleague, or that works at a company SleePO knows (a Salesforce account, partner or investor).
A sender who only ever wrote to the user, unanswered, is not a person: on 14 Dec 2026 37 of the first 138 were cold
outreach, two of them the same senders on rotating lookalike domains, which showed as "same person?" pairs. Work facts only: the name as their mailbox gives it, the address, the company from the
mail domain (assist/entities.py), first and last contact. No profile prose, no assessment, nothing from the message text.

Identity, in stages:
1. deterministic: an address already on a person is that person; a full name already on a person at the same company
   gets the address added;
2. the same full name at another company, or a name that differs only by order or initials at the same company, is a
   candidate pair (`candidates`), never merged by itself: the user says same or different on the Check links page
   (`merge`, `keep_apart`);
3. a bare first name is never an alias of an outside person; and a first name that two or more people share is removed
   as an alias (`ambiguous_first_names`), because an alias can point at only one person.

Contacts made here carry org_source 'contacts'. One whose mail and meetings SleePO no longer holds (purged) is removed
with its aliases, so the person record follows the data it came from.
"""
import json
import re
from datetime import datetime, timedelta, timezone

from . import db, entities, org

ORIGIN = "contacts"
# columns that point at a person: a merge moves them, a removal empties them (most are foreign keys, which refuse a delete)
REFS = (("items", "from_person_id"), ("meeting_people", "person_id"), ("meeting_speakers", "person_id"), ("loops", "person_id"),
        ("commitments", "counterparty_id"), ("people", "manager_id"))
NOT_A_NAME = re.compile(r"(?i)\b(team|support|service|services|info|sales|admin|noreply|no-reply|notification|newsletter|via|on behalf|"
                        r"group|office|desk|helpdesk|billing|accounts|marketing|events|hr|careers|jobs|webinars?|research|insights?|leadership|"
                        r"briefings?|solutions?|project|products?|community|institute|academy|university|conference|summit|media|press|news|"
                        r"customers?|success|alerts?|updates?|digest|training|learning|partners?|vendors?|programs?|programmes?|analysts?|"
                        r"communications?|relations|global)\b")   # 24 Dec 2026: mailboxes like "Acme Product Leadership" and "Market Briefings" were people


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def clean_name(n):
    """'Doe, Jane' -> 'Jane Doe'; quotes, brackets and mail-filter banners removed; None when it does not look like a person."""
    n = entities.WARNING.sub("", (n or "")).strip().strip("'\"")
    n = re.sub(r"\s*[\(\[].*?[\)\]]\s*", " ", n).strip()
    if "@" in n:
        return None
    m = re.fullmatch(r"([^,]+),\s*([^,]+)", n)
    if m:
        n = f"{m.group(2).strip()} {m.group(1).strip()}"
    n = re.sub(r"\s+", " ", n).strip()
    words = n.split(" ")
    if len(words) < 2 or len(words) > 5 or NOT_A_NAME.search(n) or not all(re.match(r"^[^\W\d_][\w.'\-]*$", w) for w in words):
        return None
    return n


def _norm(n):
    """A name as a key: its words in any order, any script (Japanese names too: a-z only made every kanji name the same
    empty key). Empty for a name without letters."""
    return " ".join(sorted(re.findall(r"[^\W\d_]+", (n or "").lower())))


def _external(addr):
    a = (addr or "").strip().lower()
    if "@" not in a or entities.SHARED.search(a):
        return None
    dom = a.split("@", 1)[1]
    reg = entities.registrable(dom)
    if reg in entities.INTERNAL or entities.SYSTEM.search(dom) or entities.SYSTEM.search(a.split("@", 1)[0]):
        return None
    return a


def gather(con, days=None):
    """{address: {"names": {name: count}, "n": messages, "wrote_to": bool, "first": ts, "last": ts}} of outside addresses."""
    from .retention import RETENTION_DAYS
    since = (datetime.now(timezone.utc) - timedelta(days=days or RETENTION_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    out = {}

    mine = _mine(con)

    def note(addr, name, ts, wrote=False, met=False, colleague=False):
        a = _external(addr)
        if not a:
            return
        e = out.setdefault(a, {"names": {}, "n": 0, "wrote_to": False, "met": False, "colleague": False, "first": ts, "last": ts})
        if name:
            e["names"][name] = e["names"].get(name, 0) + 1
        e["n"] += 1
        e["wrote_to"] = e["wrote_to"] or wrote
        e["met"] = e["met"] or met
        e["colleague"] = e["colleague"] or colleague
        e["first"], e["last"] = min(e["first"] or ts, ts or e["first"]), max(e["last"] or ts, ts or e["last"])

    for r in con.execute("SELECT m.folder, m.from_name, m.from_address, m.to_json, m.cc_json, COALESCE(m.received_at, m.sent_at) AS ts "
                         "FROM mail_messages m JOIN items i ON i.id=m.item_id WHERE i.noise=0 AND COALESCE(m.received_at, m.sent_at) >= ?", (since,)):
        sent = r["folder"] == "sentitems"
        rcpt = json.loads(r["to_json"] or "[]") + json.loads(r["cc_json"] or "[]")
        everyone = [(r["from_address"] or "").lower()] + [(x.get("address") or "").lower() for x in rcpt]
        colleague = any(a and a not in mine and entities.registrable(a.split("@")[-1]) in entities.INTERNAL for a in everyone)
        if not sent:
            note(r["from_address"], r["from_name"], r["ts"], colleague=colleague)
        for x in rcpt:
            note(x.get("address"), x.get("name"), r["ts"], wrote=sent, colleague=colleague)
    try:
        for r in con.execute("SELECT mp.email, mp.name, m.starts_at FROM meeting_people mp JOIN meetings m ON m.id=mp.meeting_id "
                             "WHERE mp.email LIKE '%@%' AND COALESCE(mp.status,'') != 'rejected' AND m.starts_at >= ?", (since,)):
            note(r["email"], r["name"], r["starts_at"], met=True)
    except Exception:
        pass
    return out


def _mine(con):
    """The user's own addresses (a thread with only the user and outsiders has no colleague on it)."""
    try:
        return {r[0].lower() for r in con.execute("SELECT a.alias FROM people_aliases a JOIN people p ON p.id=a.person_id "
                                                  "WHERE p.is_me=1 AND a.alias LIKE '%@%'")}
    except Exception:
        return set()


def _known_org(con, addr, cores):
    """The address is at a company SleePO knows for itself: a Salesforce account, a partner or an investor."""
    oid = entities.org_for_domain(con, addr.split("@", 1)[1], cores, create=False)
    if not oid:
        return False
    r = con.execute("SELECT kind, relation FROM orgs WHERE id=?", (oid,)).fetchone()
    return bool(r) and (r["relation"] in ("partner", "customer", "prospect", "investor")
                        or (r["kind"] in ("account", "partner", "investor") and r["relation"] != "hidden"))


def _kept(e, known=False):
    """Someone the user deals with: written to, or seen twice and met, on a thread with a colleague or at a known company."""
    return e["wrote_to"] or (e["n"] >= 2 and (e.get("met") or e.get("colleague") or known))


def sync(con, log=print):
    """Make or update outside people; remove contacts made here that no longer have anything behind them; drop ambiguous
    first-name aliases. Writes only what changed."""
    cores = entities.sync_orgs(con)
    got = gather(con)
    keep = {a for a, e in got.items() if _kept(e, _known_org(con, a, cores))}
    made = added = 0
    by_name = {}
    for r in con.execute("SELECT id, name, org_id FROM people"):
        by_name.setdefault(_norm(r["name"]), []).append(r)
    for addr, e in sorted(got.items()):
        if addr not in keep:
            continue
        if con.execute("SELECT 1 FROM people_aliases WHERE alias=?", (addr,)).fetchone():
            continue   # stage 1: the address is already someone's
        name = next((clean_name(n) for n, _ in sorted(e["names"].items(), key=lambda x: -x[1]) if clean_name(n)), None)
        if not name:
            continue
        oid = entities.org_for_domain(con, addr.split("@", 1)[1], cores, create=True)
        same = [p for p in by_name.get(_norm(name), []) if p["org_id"] == oid and oid] if _norm(name) else []
        if len(same) == 1:   # stage 1: the same full name at the same company: the same person
            con.execute("INSERT OR IGNORE INTO people_aliases (alias, person_id) VALUES (?,?)", (addr, same[0]["id"]))
            added += 1
            continue
        pid = con.execute("INSERT INTO people (name, org_id, affiliation, org_source, active, updated_at) VALUES (?,?,?,?,1,?)",
                          (_unique_name(con, name), oid, _affiliation(con, oid), ORIGIN, _now())).lastrowid
        con.execute("INSERT OR IGNORE INTO people_aliases (alias, person_id) VALUES (?,?)", (addr, pid))
        if not con.execute("SELECT 1 FROM people_aliases WHERE alias=?", (name.lower(),)).fetchone():
            con.execute("INSERT INTO people_aliases (alias, person_id) VALUES (?,?)", (name.lower(), pid))   # full name only, never a first name
        by_name.setdefault(_norm(name), []).append({"id": pid, "name": name, "org_id": oid})
        made += 1
    gone = _prune(con, keep)
    amb = ambiguous_first_names(con)
    # an email's sender was resolved once, at import, by display name: fill in the ones a known address now names
    senders = con.execute("UPDATE items SET from_person_id=(SELECT a.person_id FROM mail_messages m JOIN people_aliases a ON a.alias=lower(m.from_address) "
                          "WHERE m.item_id=items.id) WHERE from_person_id IS NULL AND EXISTS (SELECT 1 FROM mail_messages m JOIN people_aliases a "
                          "ON a.alias=lower(m.from_address) WHERE m.item_id=items.id)").rowcount
    con.commit()
    log(f"contacts: {made} people made, {added} addresses added to people already known, {gone} removed (nothing behind them), "
        f"{amb} shared first names no longer used as aliases, {senders} emails' senders filled in")
    return {"made": made, "added": added, "removed": gone, "ambiguous": amb, "senders": senders}


def _unique_name(con, name):
    """people.name is unique: a second person of the same name gets their company in brackets."""
    if not con.execute("SELECT 1 FROM people WHERE name=?", (name,)).fetchone():
        return name
    for k in range(2, 50):
        n = f"{name} ({k})"
        if not con.execute("SELECT 1 FROM people WHERE name=?", (n,)).fetchone():
            return n
    return f"{name} ({_now()})"


def _affiliation(con, oid):
    if not oid:
        return "external"
    r = con.execute("SELECT kind, relation FROM orgs WHERE id=?", (oid,)).fetchone() if "relation" in {c[1] for c in con.execute("PRAGMA table_info(orgs)")} \
        else con.execute("SELECT kind, NULL AS relation FROM orgs WHERE id=?", (oid,)).fetchone()
    k = (r["relation"] or r["kind"] or "") if r else ""
    return {"account": "customer", "partner": "partner", "investor": "investor", "vendor": "vendor"}.get(k, "external")


def _prune(con, keep):
    """Contacts made here none of whose addresses is still one to keep (its mail and meetings purged, or a sender the user
    never dealt with), or whose name is a mailbox's, not a person's: removed, with their aliases, links and work facts (they
    came from that data and go with it)."""
    n = 0
    for p in con.execute("SELECT id, name FROM people WHERE org_source=?", (ORIGIN,)).fetchall():
        addrs = [r[0] for r in con.execute("SELECT alias FROM people_aliases WHERE person_id=? AND alias LIKE '%@%'", (p["id"],))]
        if any(a in keep for a in addrs) and not NOT_A_NAME.search(p["name"] or ""):
            continue
        if con.execute("SELECT 1 FROM mentions WHERE entity_type='person' AND entity_id=? AND verdict='confirmed' LIMIT 1", (p["id"],)).fetchone():
            continue   # the user confirmed a link to them: theirs to remove
        con.execute("DELETE FROM mentions WHERE entity_type='person' AND entity_id=?", (p["id"],))
        con.execute("DELETE FROM people_aliases WHERE person_id=?", (p["id"],))
        for t, col in REFS:   # everything that points at a person (foreign keys), left without one
            try:
                con.execute(f"UPDATE {t} SET {col}=NULL WHERE {col}=?", (p["id"],))
            except Exception:
                pass
        try:
            con.execute("DELETE FROM claims WHERE subject_type='person' AND subject_id=?", (p["id"],))
        except Exception:
            pass
        con.execute("DELETE FROM people WHERE id=?", (p["id"],))
        n += 1
    return n


def ambiguous_first_names(con):
    """Remove single-word aliases that are the first name of two or more active people: an alias names one person, so
    'Glen' resolved to whichever Glen held it. The linker's own first-name rule already skips ambiguous names."""
    firsts = {}   # people who can hold a first-name alias: not the outside people made here, who never get one
    for r in con.execute("SELECT id, name FROM people WHERE COALESCE(active,1)=1 AND is_me=0 AND COALESCE(org_source,'') != ?", (ORIGIN,)):
        f = (r["name"] or "").split(" ")[0].lower()
        if f:
            firsts.setdefault(f, set()).add(r["id"])
    n = 0
    for f, ids in firsts.items():
        if len(ids) >= 2:
            n += con.execute("DELETE FROM people_aliases WHERE alias=? AND alias NOT LIKE '% %' AND alias NOT LIKE '%@%'", (f,)).rowcount
    return n


def candidates(con, limit=30):
    """Pairs that may be one person, for the user to answer: the same full name (any order) on two records, or the same
    surname and first initial at the same company. Never merged without the user. Pairs answered 'different' are left out."""
    kept = set()
    r = con.execute("SELECT value FROM settings WHERE key='people_kept_apart'").fetchone()
    for x in json.loads(r[0]) if r and r[0] else []:
        kept.add(tuple(sorted(x)))
    rows = con.execute("SELECT p.id, p.name, p.org_id, o.name AS org FROM people p LEFT JOIN orgs o ON o.id=p.org_id WHERE p.is_me=0").fetchall()
    out, seen = [], set()
    by = {}
    for p in rows:
        k = _norm(re.sub(r"\s*\(\d+\)$", "", p["name"]))
        if k:
            by.setdefault(k, []).append(p)
    for group in by.values():
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = group[i], group[j]
                key = tuple(sorted((a["id"], b["id"])))
                if key not in kept and key not in seen:
                    seen.add(key)
                    out.append({"a": {"id": a["id"], "name": a["name"], "org": a["org"]}, "b": {"id": b["id"], "name": b["name"], "org": b["org"]},
                                "why": "same name" + (" at the same company" if a["org_id"] == b["org_id"] else " at different companies")})
    return out[:limit]


def keep_apart(con, a, b):
    r = con.execute("SELECT value FROM settings WHERE key='people_kept_apart'").fetchone()
    pairs = json.loads(r[0]) if r and r[0] else []
    if sorted((a, b)) not in [sorted(x) for x in pairs]:
        pairs.append(sorted((a, b)))
        con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('people_kept_apart', ?)", (json.dumps(pairs),))
    con.commit()


def merge(con, keep, drop):
    """One person: `drop`'s addresses, links and items move to `keep`, then `drop` goes. The user's call only."""
    if keep == drop:
        return False
    for t, col in (("people_aliases", "person_id"),) + REFS:
        try:
            con.execute(f"UPDATE OR IGNORE {t} SET {col}=? WHERE {col}=?", (keep, drop))
        except Exception:
            pass
    for r in con.execute("SELECT * FROM mentions WHERE entity_type='person' AND entity_id=?", (drop,)).fetchall():
        con.execute("INSERT OR IGNORE INTO mentions (ref_type, ref_id, entity_type, entity_id, confidence, reason, source, verdict, updated_at, role) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?)", (r["ref_type"], r["ref_id"], "person", keep, r["confidence"], r["reason"], r["source"],
                                                    r["verdict"], _now(), r["role"]))
    con.execute("DELETE FROM mentions WHERE entity_type='person' AND entity_id=?", (drop,))
    con.execute("DELETE FROM people_aliases WHERE person_id=?", (drop,))
    con.execute("DELETE FROM people WHERE id=?", (drop,))
    try:
        from . import claims
        con.execute("UPDATE claims SET subject_id=? WHERE subject_type='person' AND subject_id=?", (keep, drop))
    except Exception:
        pass
    con.commit()
    return True
