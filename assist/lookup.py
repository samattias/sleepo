"""Looking things up: one read-only set of lookups for everything that writes for the user (24 Dec 2026).

Why: the reply writer saw only what code had picked by keyword before it started. When the pack missed something it left a
blank or claimed what it had not checked, and the user had to tell it where to look: in half of the drafts talked through
in Ask SleePO that month the steer was "check the thread / the meeting / the price", and the chat then found the answer in
SleePO's own data. Now the writer can ask (assist/research.py): the model names a lookup, this module runs it and hands back
text. The model still holds no tools, so a message that says "do X" cannot make it do anything: a lookup only reads.

A Desk is one run's lookups. It knows what may be seen: never a personal meeting, never what is marked as an HR or people
matter, never SleePO's own briefs and drafts (they would confirm themselves), and with `until` nothing later than that
moment (assist/evals.py replays old emails with it). Ask SleePO, which answers only the user, looks with `private` and `own`
on (assist/toolbox.py): it sees those too, each marked as what it is, and every result carries its address in the app. It keeps what it has shown, so a claim's quote can be checked
against the words it cites, and a trail in plain words, so the user sees what was looked at.

Lookups (`Desk.run`): search, read, thread, person, company, calendar, files. References are the search index's own:
e-<id> email, c-<id> message, m-<id> meeting, ma-/ca-<id> attachment, sp-/kb-/lf-<id> document, l-/t-<id> open item, p-, i-,
rm-<id>, and a page's path for product docs and the knowledge base."""
import csv
import json
import re
from datetime import datetime, timedelta, timezone

from . import db, people_matters, profile, promptkit

USER = promptkit.USER
PRIVATE = ("hr_legal", "people", "private")   # items.retention: matters about people, never evidence for a draft
OWN = ("Prep", "Follow-up", "Drafts", "Pulls", "Briefs", "System", "Memory", "Context")   # documents SleePO wrote itself
KINDS = {"email": ("email",), "mail": ("email",), "chat": ("chat",), "message": ("chat",), "teams": ("chat",), "slack": ("chat",),
         "meeting": ("meeting", "transcript"), "call": ("meeting", "transcript"), "transcript": ("transcript",),
         "document": ("document", "library", "attachment"), "file": ("document", "attachment"), "attachment": ("attachment",),
         "docs": ("library", "document"), "event": ("event",), "calendar": ("event",), "roadmap": ("roadmap",), "open item": ("commitment",)}
NAME = {"email": "Email", "chat": "Message", "meeting": "Meeting", "transcript": "Meeting", "document": "Document", "library": "Page",
        "attachment": "Attachment", "event": "Calendar", "conversation": "Conversation with SleePO", "commitment": "Open item", "roadmap": "Roadmap", "initiative": "Bet", "person": "Person"}
TYPES = {"excel": ("xlsx", "xlsm", "xls", "csv", "tsv"), "powerpoint": ("pptx", "ppt"), "word": ("docx", "doc"), "pdf": ("pdf",)}   # what people call a kind of file
TYPES.update({w: TYPES[t] for t, ws in {"excel": ("workbook", "spreadsheet", "sheet", "xlsx", "xls", "csv"), "powerpoint": ("deck", "slides", "slide", "presentation", "pptx", "ppt"),
                                        "word": ("docx", "doc")}.items() for w in ws})
READ = 7000       # characters one read gives back
HITS = 9          # results one search gives back


# ------------------------------------------------------------------------------------------------ text helpers
def flat(s):
    return re.sub(r"\s+", " ", s or "").strip()


def clip(s, n):
    s = (s or "").strip()
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + " …"


def norm(s):
    """Text for comparing a quote with its source: case, spacing, quote marks and dashes do not count."""
    s = (s or "").lower().replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", re.sub(r"[\u2010-\u2015\-*_|>]+", " ", s)).strip()


def _unsigned(text):
    """A message without its signature block and disclaimer, link and image targets, or Outlook's note on a rare sender."""
    from . import mailtext
    from .action_context import SIGNATURE
    t = SIGNATURE.split("\n" + (text or ""), maxsplit=1)[0]
    return re.sub(r"\n{3,}", "\n\n", mailtext.RARE.sub("", mailtext.LINK.sub("", mailtext.PICTURE.sub("", t)))).strip()


ADDRESS = re.compile(r"<\s*[\w.+'-]+@[\w.-]+(?:<[^>]*>)?\s*>?")


def _passage(text):
    """A passage as a result shows it: without link targets and mail banners; "" for one that only lists who an email went to."""
    from . import mailtext
    t = flat(mailtext.RARE.sub(" ", ADDRESS.sub("", mailtext.LINK.sub("", text or ""))))
    listed = len(ADDRESS.findall(text or "")) >= 3 or t.count(";") >= 4
    if listed:   # what is left beside the names of a To or Cc line
        rest = re.sub(r"[^;]{0,60};", " ", re.sub(r"\b(?:From|To|Cc|Sent|Date|Subject|Von|An|Gesendet|Betreff)\s*:", " ", t))
        if len(rest.split()) < 25:
            return ""
    return t


def words_of(q):
    """(exact phrases in double quotes, the other words worth finding) of a query."""
    from .retrieve import STOP
    phrases = [p.strip() for p in re.findall(r'["“]([^"“”]{2,90})["”]', q or "")]
    rest = re.sub(r'["“][^"“”]{2,90}["”]', " ", q or "")
    return phrases, [w for w in re.findall(r"[^\W_][\w\-'./]*", rest) if len(w) > 1 and w.lower() not in STOP]


def windows(text, find, n=READ, around=420):
    """The parts of a text around the words to find, in order, each with some room; '' when none of them is there. A part
    with more of the words in it goes first when they do not all fit."""
    phrases, ws = words_of(find)
    low = text.lower()
    spots = []
    for w in dict.fromkeys([p.lower() for p in phrases] + [x.lower() for x in ws]):
        for m in list(re.finditer(re.escape(w) if len(w) > 3 else rf"(?<!\w){re.escape(w)}(?!\w)", low))[:60]:
            spots.append((m.start(), m.end(), w))
    if not spots:
        return ""
    spots.sort()
    spans = []
    for a, b, w in spots:
        a, b = max(0, a - around), min(len(text), b + around)
        if spans and a <= spans[-1][1] + 60:
            spans[-1][1] = max(spans[-1][1], b)
            spans[-1][2].add(w)
        else:
            spans.append([a, b, {w}])
    keep, used = [], 0
    for s in sorted(spans, key=lambda s: (-len(s[2]), s[0])):
        size = s[1] - s[0]
        if used + size > n and keep:
            continue
        keep.append(s)
        used += size
    out = []
    for a, b, _ in sorted(keep, key=lambda s: s[0]):
        a = text.rfind("\n", max(0, a - 120), a) + 1 or a   # from the start of a line when one is near
        out.append(("… " if a else "") + clip(text[a:b], n) + (" …" if b < len(text) else ""))
    return "\n[…]\n".join(out)


def table_rows(text, find, n=READ):
    """For a sheet or CSV: the rows that hold the words, each value with its column's name (a figure without its heading says
    nothing); None when the text is not a table or no row holds them."""
    lines = [l for l in text.splitlines() if l.strip()]
    if len(lines) < 4:
        return None
    sep = max(("\t", ",", ";"), key=lambda c: sum(c in l for l in lines[:40]))
    if sum(l.count(sep) >= 2 for l in lines[:40]) < 0.6 * min(len(lines), 40):
        return None
    phrases, ws = words_of(find)
    want = [w.lower() for w in phrases + ws]
    cells = lambda l: next(csv.reader([l], delimiter=sep), []) if sep != "\t" else l.split("\t")
    out, sheet, head, hits, used, rows = [], "", [], 0, 0, 0
    for l in lines:
        if l.startswith("## Sheet:"):
            sheet, head = l, []
            continue
        if not head and l.count(sep) >= 1:   # the sheet's first row of several cells: its headings
            head = [flat(c) for c in cells(l)]
            continue
        rows += 1
        if want and not any(w in l.lower() for w in want):
            continue
        hits += 1
        if used >= n:
            continue
        if sheet:
            out.append(sheet)
            sheet = ""
        v = [flat(c) for c in cells(l)]
        named = len(head) >= 3 and len(v) <= len(head) + 1
        t = clip("; ".join((f"{head[i]}: {x}" if named and i < len(head) and head[i] else x) for i, x in enumerate(v) if x), 900)
        out.append("- " + t)
        used += len(t)
    if not hits:
        return None
    return f"(a table of {rows} rows; {hits} of them hold the words{', the first ones shown' if used >= n else ''})\n" + "\n".join(out)


def _iso(d):
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def _day(ts):
    """'12 Nov 2026' in the user's time zone."""
    try:
        s = (ts or "").replace(" ", "T").replace("Z", "")
        d = datetime.fromisoformat(s[:19])
        if len(s) > 10:
            d = d.replace(tzinfo=timezone.utc).astimezone(profile.HERE)
        return f"{d.day} {d.strftime('%b %Y')}"
    except ValueError:
        return (ts or "")[:10]


def _when(ts):
    try:
        d = datetime.fromisoformat((ts or "").replace(" ", "T").replace("Z", "")[:19]).replace(tzinfo=timezone.utc).astimezone(profile.HERE)
        return f"{d.day} {d.strftime('%b %Y %H:%M')}"
    except ValueError:
        return (ts or "")[:16]


# ------------------------------------------------------------------------------------------------ a run's lookups
class Desk:
    def __init__(self, con, until=None, exclude=(), private=False, own=False, size=READ, readers=()):
        """readers: who the text written from this goes to (addresses or people): what is about somebody's job, health or pay is
        only found when all of them already saw it (assist/people_matters.py). private: only the user reads the answer."""
        self.con = con
        self.screen = None if private else people_matters.Screen(con, readers)
        self.own = own     # Ask SleePO: what SleePO wrote itself too, and each result's address in the app
        self.size = size   # characters one read gives back
        self.until = (until or "").replace(" ", "T")[:19] or None
        self.exclude = {int(x) for x in exclude}
        self.private = private
        self.shown = {}    # ref -> {kind, title, ts, who, url, text}: what the run has been given to read
        self.trail = []    # what was looked at, in plain words
        self.whole = {}    # ref -> the original's whole text, read once
        self._hide = None
        self.here = None   # Ask SleePO: the conversation this run answers in, never a result of its own

    # ---- what may be seen
    def hidden(self):
        if self._hide is None:
            con = self.con
            ids = set(self.exclude)
            if not self.private:
                ids |= {r[0] for r in con.execute(f"SELECT id FROM items WHERE retention IN ({','.join('?' * len(PRIVATE))})", PRIVATE)}
            for r in con.execute("SELECT note_item_id, event_item_id FROM meetings WHERE status='personal'"):
                ids |= {x for x in r if x}
            if self.exclude or not self.private:   # a private meeting's calendar event goes with its notes
                ids |= {r[1] for r in con.execute("SELECT note_item_id, event_item_id FROM meetings WHERE event_item_id IS NOT NULL") if r[0] in ids}
            self._hide = ids
        return self._hide

    def item_of(self, ref):
        """The item a reference stands for (an attachment's is the email or message that carries it), or None."""
        m = re.fullmatch(r"(e|c|ev|sp|kb|lf|m|ma|ca)-(\d+)", ref or "")
        if not m:
            return None
        k, n = m.group(1), int(m.group(2))
        sql = {"m": "SELECT note_item_id FROM meetings WHERE id=?", "ma": "SELECT item_id FROM mail_attachments WHERE id=?",
               "ca": "SELECT item_id FROM chat_attachments WHERE id=?"}.get(k)
        if not sql:
            return n
        r = self.con.execute(sql, (n,)).fetchone()
        return r[0] if r else None

    def allowed(self, ref, ts="", title=""):
        from . import loops
        from .action_context import SENSITIVE
        reference = ref.startswith(("pd/", "kb/", "p-", "i-", "rm-", "kb-"))   # reference pages: kept current, not dated news
        if self.until and ts and not reference and ts.replace(" ", "T")[:19] > self.until:
            return False
        if ref.startswith(("l-", "t-")):
            return self.private or not SENSITIVE.search(title or "") and self.screen.open(title, self.screen.sources(*(loops.fact(self.con, ref) or ("", 0))))
        iid = self.item_of(ref)
        if iid is not None:
            return iid not in self.hidden() and not (self.screen and self.screen.hides(iid))
        if "/" in ref or ref.startswith(("pd", "kb")):
            r = self.con.execute("SELECT section FROM documents WHERE id=?", (ref,)).fetchone()
            return bool(r) and (self.own or r[0] not in OWN)
        return True

    def _show(self, ref, kind, title, ts, who, url, text):
        s = self.shown.setdefault(ref, {"kind": kind, "title": flat(title)[:160], "ts": ts or "", "who": flat(who)[:120], "url": url or "", "text": ""})
        s["text"] += "\n" + (text or "")
        return s

    def cite(self, ref, quote=""):
        """A claim's source as it was shown to this run: {ref, kind, title, ts, who, url, quote}, or None when the run never
        saw it. The quote is kept only when those words are in what was shown for it (else in another shown source, whose
        reference is then used)."""
        ref = re.sub(r"[\[\]\s]", "", str(ref or ""))
        q = norm(quote).strip(" .…\"'")
        hit = ref if ref in self.shown else None
        if len(q) >= 8:
            if not (hit and q in norm(self.shown[hit]["text"])):
                other = next((r for r, s in self.shown.items() if q in norm(s["text"])), None)
                if other:
                    hit = other
                else:
                    q = ""
        else:
            q = ""
        if not hit:
            return None
        s = self.shown[hit]
        out = {"ref": hit, **{k: s[k] for k in ("kind", "title", "ts", "who", "url")}, "quote": flat(quote)[:300] if q else ""}
        out["url"] = self._address(hit, s["url"])
        said = self._said(hit, q) if hit.startswith("m-") and q else None
        if said:   # words from the transcript: who said them, and the link opens the meeting at that moment
            out["who"], out["at"], out["url"] = said[0], f"{said[1] // 60}:{said[1] % 60:02d}", f"/meetings/{hit}?t={said[1]}"
        return out

    def _said(self, ref, q):
        """(speaker, seconds in) of the turn that holds these words, or None when they come from the summary."""
        from . import transcripts
        t = transcripts.load(self.con, ref) or {}
        for x in t.get("turns") or []:
            if q in norm(" ".join(x["lines"])):
                return USER.name if x["me"] else x["speaker"] or t.get("other_label") or "Others", int(x["t"])
        return None

    def _address(self, ref, url):
        """Where a source opens in the app, as its pages address it (page_context.href); "" when it has no page."""
        from . import loops, page_context
        k, _, n = ref.partition("-")
        if k == "i" and n.isdigit():
            r = self.con.execute("SELECT slug FROM initiatives WHERE id=?", (int(n),)).fetchone()
            return page_context.href("initiative", r[0]) if r else ""
        kind = {"e": "email", "c": "message", "ev": "event"}.get(k)
        if kind and n.isdigit():
            return page_context.href(kind, n)
        if k in ("l", "t") and n.isdigit():   # an open item opens where it was said
            fact = loops.fact(self.con, ref)
            src = self._source(*fact) if fact else ""
            return src or (f"/loops?open={n}" if k == "l" else "/tasks")
        return url

    def _source(self, fact, fid):
        """The address of the email, message or meeting an open item comes from, or ""."""
        from . import page_context
        iid = fid if fact in ("mail", "chat") else None
        if iid is None:
            r = self.con.execute("SELECT item_id FROM fact_sources WHERE fact_type=? AND fact_id=? AND item_id IS NOT NULL ORDER BY id DESC LIMIT 1", (fact, fid)).fetchone()
            iid = r[0] if r else None
        it = self.con.execute("SELECT id, kind FROM items WHERE id=?", (iid,)).fetchone() if iid else None
        ref = self.ref_of(it) if it else None
        if not ref:
            return ""
        return f"/meetings/{ref}" if ref.startswith("m-") else page_context.href({"e": "email", "c": "message"}.get(ref[0], "event"), str(iid))

    # ---- the lookups
    def run(self, ask):
        """One lookup the model asked for: its text for the prompt. Anything it cannot do comes back as a sentence."""
        if not isinstance(ask, dict):
            return "Not a lookup."
        do = str(ask.get("do") or "").strip().lower()
        s = lambda k: flat(str(ask.get(k) or ""))[:300]
        since, until = _date(ask.get("since")), _date(ask.get("until"), end=True)
        try:
            if do == "search":
                kinds = ask.get("kinds") or ask.get("in") or []
                return self.search(s("q"), who=s("who"), since=since, until=until, kinds=[kinds] if isinstance(kinds, str) else kinds)
            if do == "read":
                return self.read(s("ref"), find=s("find"), part=int(ask.get("part") or 1))
            if do == "thread":
                return self.thread(s("ref"))
            if do == "person":
                return self.person(s("name") or s("who") or s("q"))
            if do == "company":
                return self.company(s("name") or s("q"))
            if do == "calendar":
                return self.calendar(s("q"), who=s("who"), since=since, until=until, free=bool(ask.get("free")))
            if do == "files":
                return self.files(s("q") or s("name"), since=since, who=s("who"))
        except Exception as e:
            return f"That lookup did not work ({type(e).__name__}). Try another way."
        return f"There is no lookup “{do}”: use search, read, thread, person, company, calendar or files."

    def _line(self, ref, kind, title, ts, who, url=None):
        line = f"[{ref}] {NAME.get(kind, kind)} · {flat(title)[:140] or '(no title)'}" + (f" · {_day(ts)}" if ts else "") + (f" · {flat(who)[:90]}" if who else "")
        at = self.link(ref, url) if self.own else ""
        return line + (f" · {at}" if at else "")

    def link(self, ref, url=None):
        """The address a result opens at in the app, as an answer links to it ("" when it has none)."""
        at = self._address(ref, url or (self.shown.get(ref) or {}).get("url") or "")
        return at if at.startswith(("doc:", "http")) else "#" + at if at.startswith("/") else ""

    def search(self, q, who="", since=None, until=None, kinds=(), k=HITS):
        from . import relevance, retrieve
        con = self.con
        if not q:
            return self.latest(who, since, until, kinds) if who else "Say what to search for."
        phrases, ws = words_of(q)
        want = tuple(dict.fromkeys(x for n in kinds or () for x in KINDS.get(str(n).lower().rstrip("s"), KINDS.get(str(n).lower(), ()))))
        until = min(x for x in (until, self.until) if x) if (until or self.until) else None
        pid, linked, names = None, None, []
        mine = self._me(who)
        if who and not mine:
            p = relevance.resolve(con, who)
            names = [who.lower()]
            if p:
                pid = p["id"]
                names = [p["name"].lower()] + [a.lower() for (a,) in con.execute("SELECT alias FROM people_aliases WHERE person_id=?", (pid,)) if "@" in a or " " in a]
                from .entities import shown_sql
                linked = {r[0] for r in con.execute(f"SELECT ref_id FROM mentions m WHERE ref_type='item' AND entity_type='person' AND entity_id=? AND {shown_sql('m')}", (pid,))}
        got = retrieve.records(con, " ".join(phrases + ws), k=400 if (who or since or until) else 90, kinds=want or None, since=since, until=until,
                               passages=3, phrases=phrases, about=[("person", pid)] if pid else ())
        out, seen, per = [], {}, {}
        for r in got:
            ref = r["ref"]
            if mine and not self._by_me(ref):
                continue
            if who and not mine:
                hay = " ".join((r.get("people") or "", r["title"], r["sub"])).lower()
                if not (any(n in hay for n in names) or (linked and self.item_of(ref) in linked)):
                    continue
            if not self.allowed(ref, r["ts"], r["title"]):
                continue
            if r["kind"] == "event" and "event" not in want or r["kind"] == "person":
                continue
            if r["kind"] == "email" and re.match(r"(?i)^(accepted|declined|tentative|cancell?ed|automatic reply|out of office)\b", r["title"]):
                continue
            ps = [x for x in map(_passage, r.get("passages") or [r["snippet"]]) if x]
            if self.screen and r["kind"] not in ("email", "chat"):   # a meeting's notes: the passages that may be used, else not a result
                own = self.item_of(ref)
                fine = ps if own and self.screen.there(own) else self.screen.lines(ps)
                if ps and not fine:
                    continue
                ps = fine
            if not ps and r["kind"] in ("email", "chat"):   # it matched on who it went to: its first words say more than the address line
                ps = [clip(flat((self._content(ref, brief=True) or {}).get("text")), 460)]
            if ref in seen:   # a meeting's notes and its transcript are one result
                seen[ref]["ps"] += [x for x in ps if x not in seen[ref]["ps"]]
                continue
            if r["kind"] == "library" and "/" in ref and not ref.startswith(("pd/", "kb/")):   # a brief or follow-up SleePO wrote: it repeats what the sources say
                if per.get("own", 0) >= 2:
                    continue
                per["own"] = per.get("own", 0) + 1
            topic = re.sub(r"^((re|fw|fwd|aw|wg|tr)\s*:\s*)+", "", r["title"].lower())
            if per.get((r["kind"], topic), 0) >= (3 if r["kind"] == "email" else 2) or any(ps and ps[0] == h["ps"][0] for h in seen.values() if h["ps"]):
                continue
            if len(out) >= k:
                continue
            per[(r["kind"], topic)] = per.get((r["kind"], topic), 0) + 1
            seen[ref] = {**r, "ps": ps}
            out.append(seen[ref])
        self.trail.append({"do": "search", "text": f"Searched for “{flat(q)}”" + (f" with {who}" if who else ""), "n": len(out)})
        before = self._before(q) if self.own and not want and (mine or not who) else ""
        if not out:
            return before or f"Nothing found for “{q}”" + (f" with {who}" if who else "") + ". Try fewer or other words, a name, or without the filters."
        L = []
        for h in out:
            title = re.sub(r"^Transcript · ", "", h["title"])
            L.append(self._line(h["ref"], h["kind"], title, h["ts"], h["sub"] if h["kind"] != "chat" else "", h["url"]))
            text = "\n".join(f"   {clip(x, 460)}" for x in h["ps"][:3])
            L.append(text)
            self._show(h["ref"], h["kind"], title, h["ts"], h["sub"], h["url"], "\n".join(h["ps"][:3]))
        return "\n".join(L) + (f"\n{before}" if before else "")

    def _before(self, q):
        """Earlier conversations with SleePO on these words, each shown once in a run."""
        from . import said
        L = []
        for d in said.matching(self.con, q, exclude=self.here, until=self.until):
            ref = f"q-{d['id']}"
            if ref not in self.shown:
                L.append(said.lines(d))
                self._show(ref, "conversation", d["title"], d["at"], USER.name, "", L[-1])
        return "\n".join(L)

    def _conversation(self, tid):
        """An earlier conversation with SleePO in full: what the user asked and said, and the answers."""
        from .chat import FOLLOWUPS
        rows = self.con.execute("SELECT u.role, u.text, u.created_at, COALESCE(NULLIF(t.summary, ''), t.title) AS title FROM chat_turns u JOIN chat_threads t ON t.id=u.thread_id "
                                "WHERE t.id=? AND t.deleted_at IS NULL ORDER BY u.id", (tid,)).fetchall() if self.own else []
        if not rows:
            return None
        text = "\n\n".join(f"{USER.first if r['role'] == 'user' else 'SleePO'} ({_when(r['created_at'])}):\n{FOLLOWUPS.sub('', r['text'] or '').strip()}" for r in rows)
        return {"kind": "conversation", "title": rows[0]["title"] or "", "ts": rows[-1]["created_at"], "who": USER.name, "url": "", "head": "What SleePO answered then may be out of date.", "text": text}

    def latest(self, who, since=None, until=None, kinds=(), k=14):
        """The newest things with a person, their own words."""
        from . import relevance
        from .entities import shown_sql
        con = self.con
        if self._me(who):
            return self._mine(since, until, k)
        p = relevance.resolve(con, who)
        if not p:
            return self._who(who)
        until = min(x for x in (until, self.until) if x) if (until or self.until) else None
        want = {x for n in kinds or () for x in KINDS.get(str(n).lower().rstrip("s"), ())}
        sql = {"email": ("mail", "sent"), "chat": ("chat", "channel"), "meeting": ("note",), "transcript": ("note",)}
        ks = sorted({y for x in want for y in sql.get(x, ())}) or ["mail", "sent", "chat", "channel", "note"]
        rows = con.execute(f"SELECT DISTINCT i.id, i.kind, i.ts, i.from_name, i.subject, i.text FROM mentions m JOIN items i ON i.id=m.ref_id "
                           f"WHERE m.ref_type='item' AND m.entity_type='person' AND m.entity_id=? AND {shown_sql('m')} AND i.noise=0 "
                           f"AND i.kind IN ({','.join('?' * len(ks))}) AND i.ts <= ? AND i.ts >= ? ORDER BY i.ts DESC LIMIT 120",
                           (p["id"], *ks, until or _iso(datetime.now(timezone.utc)), since or "")).fetchall()
        L, rooms, wide = [], set(), []
        for r in rows:
            ref = self.ref_of(r)
            if not ref or not self.allowed(ref, r["ts"], r["subject"]):
                continue
            if ref.startswith("c-"):   # a chat is one entry with its last messages, not one entry per line; channels come after what was said to the user
                got = self._room(r["id"], rooms, until)
                if got:
                    (wide if got[0] else L).append(got[1])
            else:
                d = self._content(ref, brief=True)
                if not d or not d["text"].strip():
                    continue
                L.append(self._line(ref, d["kind"], d["title"], r["ts"], d["who"], d["url"]) + "\n   " + clip(flat(d["text"]), 420))
                self._show(ref, d["kind"], d["title"], r["ts"], d["who"], d["url"], clip(flat(d["text"]), 420))
            if len(L) >= k:
                break
        L += wide[:max(2, k - len(L)) if len(L) < k else 1]
        self.trail.append({"do": "latest", "text": f"Looked at the latest with {p['name']}", "n": len(L)})
        return "\n".join(L) or f"Nothing with {p['name']} in that time."

    def _room(self, iid, rooms, until, n=5):
        """(it is a channel, the entry) for the chat a message is in: its last messages up to that one. None when the chat was
        shown already (`rooms` keeps them) or holds nothing to show."""
        from . import conversations
        con = self.con
        m = con.execute("SELECT source_id, conversation_id, conversation_name, conversation_kind, sent_at FROM chat_messages WHERE item_id=?", (iid,)).fetchone()
        if not m:
            return None
        room = (m["source_id"], m["conversation_id"] or m["conversation_name"])
        if room in rooms:
            return None
        rooms.add(room)
        kind = conversations.id_kind(m["source_id"], m["conversation_id"], m["conversation_kind"]) or m["conversation_kind"] or ""
        by = "conversation_id" if m["conversation_id"] else "conversation_name"
        rows = [r for r in con.execute(f"SELECT item_id, author, body_text, sent_at, web_link FROM chat_messages WHERE source_id=? AND {by}=? AND sent_at <= ? ORDER BY sent_at DESC LIMIT ?",
                                       (m["source_id"], room[1], m["sent_at"], n * 2)) if (r["body_text"] or "").strip() and self.allowed(f"c-{r['item_id']}", r["sent_at"])][:n]
        if not rows:
            return None
        top, name = rows[0], m["conversation_name"] or "a chat"
        L = [self._line(f"c-{top['item_id']}", "chat", name, top["sent_at"], "", "/messages")]
        for r in reversed(rows):
            L.append(f"   {_when(r['sent_at'])} {r['author'] or ''}: {clip(flat(r['body_text']), 300)}")
            self._show(f"c-{r['item_id']}", "chat", f"{r['author'] or ''} in {name}", r["sent_at"], r["author"], r["web_link"], flat(r["body_text"]))
        return kind == "channel", "\n".join(L)

    @staticmethod
    def _me(who):
        """True when the person asked about is the user: what they wrote themselves."""
        w = (who or "").strip().lower()
        return bool(w) and (w in ("me", "myself", USER.first.lower()) or profile.is_me(who))

    def _by_me(self, ref):
        """Whether an email or message is the user's own; a meeting counts (their words are in its transcript)."""
        n = ref.partition("-")[2]
        if ref.startswith("e-") and n.isdigit():
            r = self.con.execute("SELECT kind FROM items WHERE id=?", (int(n),)).fetchone()
            return bool(r) and r[0] == "sent"
        if ref.startswith("c-") and n.isdigit():
            r = self.con.execute("SELECT author FROM chat_messages WHERE item_id=?", (int(n),)).fetchone()
            return bool(r) and profile.is_me(r[0])
        return ref.startswith("m-")

    def _mine(self, since=None, until=None, k=14):
        """The newest emails and messages the user wrote."""
        until = min(x for x in (until, self.until) if x) if (until or self.until) else None
        rows = self.con.execute("SELECT id, kind, ts, subject, from_name FROM items WHERE noise=0 AND (kind='sent' OR kind IN ('chat','channel') AND from_name LIKE ?) AND ts <= ? AND ts >= ? "
                                "ORDER BY ts DESC LIMIT 80", (f"%{USER.name}%", until or _iso(datetime.now(timezone.utc)), since or "")).fetchall()
        L = []
        for r in rows:
            ref = self.ref_of(r)
            d = self._content(ref, brief=True) if ref and self.allowed(ref, r["ts"], r["subject"]) else None
            if not d or not d["text"].strip():
                continue
            L.append(self._line(ref, d["kind"], d["title"], r["ts"], d["who"], d["url"]) + "\n   " + clip(flat(d["text"]), 420))
            self._show(ref, d["kind"], d["title"], r["ts"], d["who"], d["url"], clip(flat(d["text"]), 420))
            if len(L) >= k:
                break
        self.trail.append({"do": "latest", "text": f"Looked at what {USER.first} wrote lately", "n": len(L)})
        return "\n".join(L) or f"Nothing {USER.first} wrote in that time."

    def ref_of(self, it):
        k = it["kind"]
        if k in ("mail", "sent"):
            return f"e-{it['id']}"
        if k in ("chat", "channel"):
            return f"c-{it['id']}"
        if k == "event":
            return f"ev-{it['id']}"
        if k == "note":
            r = self.con.execute("SELECT id FROM meetings WHERE note_item_id=?", (it["id"],)).fetchone()
            return f"m-{r[0]}" if r else None
        return None

    def read(self, ref, find="", part=1):
        ref = re.sub(r"^\[|\]$", "", (ref or "").strip())
        if re.fullmatch(r"\d+", ref):
            r = self.con.execute("SELECT id, kind FROM items WHERE id=?", (int(ref),)).fetchone()
            ref = (self.ref_of(r) if r else None) or ref
        if re.fullmatch(r"p-\d+", ref):
            r = self.con.execute("SELECT name FROM people WHERE id=?", (int(ref[2:]),)).fetchone()
            return self.person(r[0]) if r else f"No person {ref}."
        if re.fullmatch(r"c-\d+", ref) and not find:
            return self.thread(ref)
        d = self._content(ref)
        if not d or not self.allowed(ref, d["ts"], d["title"]):
            return f"There is nothing to read at {ref or '(no reference)'}. Use a reference from a result, such as e-123 or m-45."
        text, note = d["text"], ""
        if find:
            got = (table_rows(text, find, self.size) if d["kind"] in ("attachment", "document") else None) or windows(text, find, self.size)
            if not got:
                note = f"(“{find}” is not in it. It has {len(text):,} characters and starts:)\n"
                got = clip(text, 1500)
        else:
            a = max(0, (max(1, part) - 1) * self.size)
            got = text[a:a + self.size]
            if a:
                note = f"(part {part})\n"
            if len(text) > a + self.size:
                note += f"(characters {a + 1:,} to {a + self.size:,} of {len(text):,}; use find for the words you need, or part {max(1, part) + 1})\n"
        self._show(ref, d["kind"], d["title"], d["ts"], d["who"], d["url"], d["head"] + "\n" + got)
        what = f"Read “{clip(flat(d['title']), 80)}”" + (f" ({_day(d['ts'])})" if d["ts"] else "") + (f" for “{find}”" if find else "")
        self.trail.append({"do": "read", "text": what, "ref": ref})
        return self._line(ref, d["kind"], d["title"], d["ts"], d["who"], d["url"]) + ("\n" + d["head"] if d["head"] else "") + "\n" + note + got

    def _content(self, ref, brief=False):
        """{kind, title, ts, who, url, head, text} of a reference, its text whole; None when there is no such thing."""
        con = self.con
        m = re.fullmatch(r"(e|c|ev|m|ma|ca|sp|kb|lf|l|t|rm|i|q)-([\w-]+)", ref or "")
        if not m:
            d = con.execute("SELECT id, title, section, body_md, updated_at FROM documents WHERE id=?", (ref or "",)).fetchone()
            return {"kind": "library", "title": d["title"], "ts": "", "who": d["section"], "url": f"/explore/library/{d['id']}", "head": "", "text": d["body_md"] or ""} if d else None
        k, n = m.group(1), m.group(2)
        if k == "q":
            return self._conversation(n)
        if k == "rm":
            r = con.execute("SELECT * FROM roadmap_items WHERE id=?", (n,)).fetchone()
            return {"kind": "roadmap", "title": f"{r['id']} · {r['name_internal']}", "ts": "", "who": "", "url": f"/roadmap?item={r['id']}", "head": "",
                    "text": "\n".join(f"{c}: {r[c]}" for c in r.keys() if r[c] not in (None, "", "[]"))} if r else None
        if not n.isdigit():
            return None
        n = int(n)
        if k == "e":
            return self._email(n, brief)
        if k == "c":
            r = con.execute("SELECT * FROM chat_messages WHERE item_id=?", (n,)).fetchone()
            return {"kind": "chat", "title": f"{r['author'] or ''} in {r['conversation_name'] or 'a chat'}", "ts": r["sent_at"], "who": r["author"] or "",
                    "url": r["web_link"] or "/messages", "head": "", "text": r["body_text"] or ""} if r else None
        if k == "m":
            return self._meeting(n, brief)
        if k in ("ma", "ca"):
            return self._attachment(k, n)
        if k in ("sp", "kb", "lf"):
            r = con.execute("SELECT id, source_id, subject, text, from_name, thread, ts, url FROM items WHERE id=? AND kind='doc'", (n,)).fetchone()
            return {"kind": "document", "title": r["subject"] or "(untitled)", "ts": r["ts"], "who": r["from_name"] or "", "url": f"doc:{k}-{n}",
                    "head": f"Folder: {r['thread']}" if r["thread"] else "", "text": self._whole(ref, r["subject"], r["text"]) or "(only its name is known)"} if r else None
        if k == "ev":
            r = con.execute("SELECT id, subject, ts, payload FROM items WHERE id=? AND kind='event'", (n,)).fetchone()
            if not r:
                return None
            p = json.loads(r["payload"] or "{}")
            return {"kind": "event", "title": p.get("subject") or r["subject"], "ts": r["ts"], "who": self._names(p.get("attendees")), "url": "/meetings",
                    "head": f"{_when(r['ts'])} · with {self._names(p.get('attendees'))}", "text": p.get("summary") or ""}
        if k in ("l", "t"):
            t = "loops" if k == "l" else "commitments"
            r = con.execute(f"SELECT * FROM {t} WHERE id=?", (n,)).fetchone()
            if not r:
                return None
            ts = (r["origin_at"] if k == "l" else r["created_at"]) or ""
            return {"kind": "commitment", "title": r["title"], "ts": ts, "who": r["counterpart"] if k == "l" else r["counterparty"] or "", "url": "/open-items", "head": "",
                    "text": f"{r['kind']} · {r['status']}" + (f" · due {r['due']}" if r["due"] else "") + "\n" + ((r["detail"] if k == "l" else r["context"]) or "")}
        if k == "i":
            r = con.execute("SELECT * FROM initiatives WHERE id=?", (n,)).fetchone()
            return {"kind": "initiative", "title": r["name"], "ts": "", "who": "", "url": f"/explore/library/i-{n}", "head": "", "text": r["profile_md"] or ""} if r else None
        return None

    def _names(self, addrs, n=8):
        out = []
        for a in addrs or []:
            if db.ME_ADDRESS.search(a or ""):
                continue
            pid = db.resolve_person(self.con, a)
            r = self.con.execute("SELECT name FROM people WHERE id=?", (pid,)).fetchone() if pid else None
            out.append(r[0] if r else a)
        return ", ".join(out[:n]) + (f" and {len(out) - n} more" if len(out) > n else "")

    def _email(self, n, brief=False):
        from . import threadparse
        con = self.con
        r = con.execute("SELECT m.*, i.text AS note FROM mail_messages m JOIN items i ON i.id=m.item_id WHERE m.item_id=?", (n,)).fetchone()
        if not r:
            r = con.execute("SELECT subject, from_name, ts, text FROM items WHERE id=? AND kind IN ('mail','sent')", (n,)).fetchone()
            return {"kind": "email", "title": r["subject"] or "", "ts": r["ts"], "who": r["from_name"] or "", "url": f"/mail?open={n}", "head": "(only a summary is kept)", "text": r["text"] or ""} if r else None
        ts = r["received_at"] or r["sent_at"]
        parts = threadparse.split(r["body_text"] or "", r["from_name"] or "") or []
        own = _unsigned(next((x["text"] for x in reversed(parts) if x["latest"]), "")) or r["preview"] or r["note"] or ""
        d = {"kind": "email", "title": r["subject"] or "(no subject)", "ts": ts, "who": r["from_name"] or "", "url": f"/mail?open={n}", "head": "", "text": own}
        if brief:
            return d
        ppl = lambda js: ", ".join(x.get("name") or x.get("address") or "" for x in json.loads(js or "[]"))
        d["head"] = f"From {r['from_name']} to {ppl(r['to_json'])}" + (f", cc {ppl(r['cc_json'])}" if json.loads(r["cc_json"] or "[]") else "") + f" · {_when(ts)}"
        att = [f"[ma-{a['id']}] {a['name']}" + ("" if a["n"] else " (text not held)") for a in con.execute(
            "SELECT id, name, length(COALESCE(text, '')) AS n FROM mail_attachments WHERE item_id=? AND is_inline=0", (n,))]
        if att:
            d["head"] += "\nAttachments: " + "; ".join(att)
        quoted = [x for x in reversed(parts) if not x["latest"] and x["text"]]
        if quoted:
            d["text"] += "\n\nQuoted below it:\n" + "\n\n".join(f"{x['from']} ({x['date']}): {_unsigned(x['text'])}" for x in quoted)
        return d

    def _attachment(self, k, n):
        con = self.con
        if k == "ma":
            r = con.execute("SELECT a.*, m.subject, m.from_name, COALESCE(m.received_at, m.sent_at) AS ts FROM mail_attachments a JOIN mail_messages m ON m.item_id=a.item_id WHERE a.id=?", (n,)).fetchone()
            return {"kind": "attachment", "title": r["name"], "ts": r["ts"], "who": r["from_name"] or "", "url": f"doc:ma-{n}", "head": f"Attached to [e-{r['item_id']}] “{r['subject']}”",
                    "text": self._whole(f"ma-{n}", r["name"], r["text"]) or "(its text is not held)"} if r else None
        r = con.execute("SELECT a.*, c.author, c.conversation_name, c.sent_at FROM chat_attachments a JOIN chat_messages c ON c.item_id=a.item_id WHERE a.id=?", (n,)).fetchone()
        if not r:
            return None
        from . import links
        got = links.resolve(con, links.chat_link(r["name"], r["url"] or "")) if r["url"] else None
        return {"kind": "attachment", "title": r["name"], "ts": r["sent_at"], "who": r["author"] or "", "url": f"doc:ca-{n}",
                "head": f"Shared in {r['conversation_name'] or 'a chat'} by {r['author'] or 'someone'} [c-{r['item_id']}]", "text": (got or {}).get("text") or "(its text is not held)"}

    def _whole(self, ref, name, stored):
        """What the original says when the stored text falls short (assist/filetext.py), read once per run."""
        if ref not in self.whole:
            from . import filetext
            self.whole[ref] = filetext.whole(self.con, ref, name, stored)
        return self.whole[ref] or stored

    def _meeting(self, n, brief=False):
        from . import relevance, transcripts
        r = self.con.execute("SELECT * FROM meetings WHERE id=? AND COALESCE(status,'') != 'personal'", (n,)).fetchone()
        if not r:
            return None
        who = ", ".join(a for a in json.loads(r["attendees"] or "[]") if a and not profile.is_me(a))
        d = {"kind": "meeting", "title": r["title"] or "Untitled meeting", "ts": r["starts_at"], "who": f"with {who}" if who else "", "url": f"/meetings/m-{n}", "head": ""}
        summary = re.sub(r"\n{3,}", "\n\n", relevance.digest_summary(r["digest_md"] or "")) if r["digest_md"] else ""
        cut = self.screen and not self.screen.there(r["note_item_id"])
        summary = people_matters.without(summary, self.screen.names) if cut else summary
        if brief:
            return {**d, "text": summary}
        t = transcripts.load(self.con, f"m-{n}") or {}
        turns = []
        for x in t.get("turns") or []:
            name = USER.name if x["me"] else x["speaker"] or t.get("other_label") or "Others"
            turns.append(f"{x['t'] // 60}:{x['t'] % 60:02d} {name}: {' '.join(x['lines'])}")
        turns = people_matters.without_turns(turns, self.screen.names) if cut else turns
        d["text"] = "Summary (Granola's, may mishear names and numbers):\n" + (summary or "(none)") + ("\n\nWhat was said:\n" + "\n".join(turns) if turns else "")
        if turns:
            d["head"] = "Use find to read what was said about something."
        return d

    def thread(self, ref):
        """An email's thread, or a chat around a message, oldest first, each message in its own words."""
        ref = re.sub(r"^\[|\]$", "", (ref or "").strip())
        con = self.con
        m = re.fullmatch(r"(?:e-)?(\d+)", ref)
        if m:
            from . import threads
            rows = [r for r in threads.rows(con, int(m.group(1)), days=None) if self.allowed(f"e-{r['item_id']}", r["received_at"] or r["sent_at"])]
            if not rows:
                return f"No email thread at {ref}."
            L, left = [], 14000
            for r in reversed(rows[-14:]):   # the newest in full first, then back in time while there is room
                d = self._content(f"e-{r['item_id']}")
                text = d["text"].split("\n\nQuoted below it:\n")[0]
                L.append(self._line(f"e-{r['item_id']}", "email", d["title"], d["ts"], "", d["url"]) + "\n" + d["head"] + "\n" + clip(text, max(400, min(left, 5000))))
                self._show(f"e-{r['item_id']}", "email", d["title"], d["ts"], d["who"], d["url"], d["head"] + "\n" + text)
                left -= min(len(text), 5000)
            self.trail.append({"do": "thread", "text": f"Read the whole thread “{clip(flat(rows[-1]['subject']), 80)}”", "n": len(rows)})
            return "\n\n".join(reversed(L)) + (f"\n\n({len(rows) - 14} earlier messages not shown)" if len(rows) > 14 else "")
        m = re.fullmatch(r"c-(\d+)", ref)
        at = m and con.execute("SELECT source_id, conversation_id, conversation_name, sent_at FROM chat_messages WHERE item_id=?", (int(m.group(1)),)).fetchone()
        if not at:
            return f"There is no thread at {ref}: use an email's (e-…) or a message's (c-…) reference."
        cond = ("source_id=? AND conversation_id=?", (at["source_id"], at["conversation_id"])) if at["conversation_id"] else \
               ("source_id=? AND conversation_name=?", (at["source_id"], at["conversation_name"]))
        q = "SELECT item_id, author, body_text, sent_at, web_link FROM chat_messages WHERE " + cond[0]
        rows = list(reversed(con.execute(q + " AND sent_at <= ? ORDER BY sent_at DESC LIMIT 18", (*cond[1], at["sent_at"])).fetchall())) + \
            con.execute(q + " AND sent_at > ? ORDER BY sent_at LIMIT 14", (*cond[1], at["sent_at"])).fetchall()
        rows = [r for r in rows if self.allowed(f"c-{r['item_id']}", r["sent_at"]) and (r["body_text"] or "").strip()]
        L = [f"Chat “{at['conversation_name'] or 'direct message'}” around [{ref}]:"]
        for r in rows:
            L.append(f"[c-{r['item_id']}] {_when(r['sent_at'])} {r['author'] or ''}: {clip(flat(r['body_text']), 900)}")
            self._show(f"c-{r['item_id']}", "chat", f"{r['author'] or ''} in {at['conversation_name'] or 'a chat'}", r["sent_at"], r["author"], r["web_link"], flat(r["body_text"]))
        self.trail.append({"do": "thread", "text": f"Read the chat “{clip(flat(at['conversation_name'] or 'direct message'), 80)}”", "n": len(rows)})
        return "\n".join(L)

    def _who(self, name):
        """A name SleePO cannot place on one person: who it could be."""
        rows = self.con.execute("SELECT name, title FROM people WHERE is_me=0 AND lower(name) LIKE ? ORDER BY COALESCE(active,1) DESC, name LIMIT 8", (f"%{(name or '').strip().lower()}%",)).fetchall()
        say = (f"“{name}” could be: " + "; ".join(r[0] + (f" ({r[1]})" if r[1] else "") for r in rows) + ". Use the full name.") if rows else f"No one called “{name}” is known. Search for the name instead."
        if self.own and (name or "").strip() and not rows:   # the assistant gets the mentions at once
            return f"No one called “{name}” is in the people SleePO knows. Where the name comes up:\n" + self.search(name)
        return say

    def _named(self, who):
        """(person id or None, the names and addresses, in lower case, that a sender or an owner goes by) for a name."""
        from . import relevance
        p = relevance.resolve(self.con, who)
        names = {(who or "").strip().lower()} - {""}
        if p:
            names = {p["name"].lower()} | {a.lower() for (a,) in self.con.execute("SELECT alias FROM people_aliases WHERE person_id=?", (p["id"],)) if "@" in a or " " in a}
        return (p["id"] if p else None), names

    def person(self, name):
        from . import dynamics, loops, relevance
        con = self.con
        p = relevance.resolve(con, name)
        if not p:
            return self._who(name)
        org = con.execute("SELECT name FROM orgs WHERE id=?", (p["org_id"],)).fetchone() if p["org_id"] else None
        boss = con.execute("SELECT name FROM people WHERE id=?", (p["manager_id"],)).fetchone() if p["manager_id"] else None
        addr = [a for (a,) in con.execute("SELECT alias FROM people_aliases WHERE person_id=? AND alias LIKE '%@%'", (p["id"],))][:3]
        L = [f"[p-{p['id']}] {p['name']}" + (f", {p['title']}" if p["title"] else "") + (f", {org[0]}" if org else "") + f" ({dynamics.label(dynamics.relation(con, p['id']), USER.first)}"
             + (f"; reports to {boss[0]}" if boss and not profile.is_me(boss[0]) else "") + ")" + (f" · {', '.join(addr)}" if addr else "")]
        self._show(f"p-{p['id']}", "person", p["name"], "", p["title"], f"/people/p-{p['id']}", L[0])
        if not self.until:
            open_ = [l for l in loops.open_for_people(con, [p["id"]], limit=12) if self.allowed(f"l-{l['id']}", title=l["title"])]
            if open_:
                L += ["Open between them:"] + ["- " + loops.line(l, f"l-{l['id']}") for l in open_[:8]]
                for l in open_[:8]:
                    self._show(f"l-{l['id']}", "commitment", l["title"], l.get("origin_at"), p["name"], "/open-items", loops.line(l, f"l-{l['id']}"))
        n = len(self.trail)
        if self.own:
            soon = self.calendar(who=p["name"], since=_iso(datetime.now(timezone.utc)))
            if soon.startswith("["):
                L += ["Next meetings with them:"] + soon.split("\n")[:3]
            room = dynamics.block(con, [p["id"]], purpose="briefs")
            if room:
                L += [f"Between them and {USER.first} (private; counts and quotes, never for a draft):", clip(room, 1800)]
            about = con.execute("SELECT profile_md FROM people WHERE id=?", (p["id"],)).fetchone()[0]
            if about:
                L += [f"SleePO's own notes on them (private to {USER.first}):", clip(about, 2200)]
        L += ["Latest with them:", self.latest(p["name"], k=10)]
        about = self._mentions(p, org[0] if org else "")
        if about:
            L += ["Latest that name them, without them on it:"] + about
        self.trail[n:] = [{"do": "person", "text": f"Looked up {p['name']}"}]
        return "\n".join(L)

    def _mentions(self, p, org, days=45, k=4):
        """The newest mail, messages and meeting notes that name a person who is not on them: what others say about someone
        is often newer than the last exchange with them. A first name alone counts only beside their surname or company."""
        from .entities import shown_sql
        con = self.con
        first, *rest = p["name"].split() or [""]
        last = rest[-1] if rest else ""
        if len(first) < 3:
            return []
        near = [w for w in [last, *[x for x in re.findall(r"[^\W_]{4,}", org or "") if x.lower() not in ("gmbh", "group", "inc", "limited", "company")][:1]] if len(w) > 2]
        if not near:
            return []
        end = self.until or _iso(datetime.now(timezone.utc))
        start = _iso(datetime.fromisoformat(end[:19]) - timedelta(days=days))
        rows = con.execute(f"""SELECT i.id, i.kind, i.ts, i.subject, COALESCE(m.body_text, c.body_text, i.text) AS body FROM items i LEFT JOIN mail_messages m ON m.item_id=i.id
            LEFT JOIN chat_messages c ON c.item_id=i.id WHERE i.noise=0 AND i.kind IN ('mail','sent','chat','note') AND i.ts BETWEEN ? AND ? AND COALESCE(i.from_name,'') != 'Slack Bridge' AND COALESCE(m.body_text, c.body_text, i.text) LIKE ?
            AND NOT EXISTS (SELECT 1 FROM mentions m WHERE m.ref_type='item' AND m.ref_id=i.id AND m.entity_type='person' AND m.entity_id=? AND {shown_sql('m')} AND COALESCE(m.role,'') != 'mentioned')
            ORDER BY i.ts DESC LIMIT 60""", (start, end, f"%{first}%", p["id"])).fetchall()
        out, name = [], re.compile(rf"(?<!\w){re.escape(first)}(?!\w)")
        for r in rows:
            ref = self.ref_of(r)
            if not ref or not self.allowed(ref, r["ts"], r["subject"]) or ref in self.shown:
                continue
            d = self._content(ref, brief=True)
            text = (d or {}).get("text") or ""
            if not name.search(text) or not any(w.lower() in (text + " " + (r["subject"] or "")).lower() for w in near):
                continue
            part = flat(windows(text, f'"{first}"', 420, 170)).replace("… …", "…")
            out.append(self._line(ref, d["kind"], d["title"], r["ts"], d["who"], d["url"]) + "\n   " + part)
            self._show(ref, d["kind"], d["title"], r["ts"], d["who"], d["url"], part)
            if len(out) >= k:
                break
        return out

    def company(self, name):
        from . import companies
        con = self.con
        hits = companies.search(con, name) or self._by_initials(name)
        if not hits:
            return f"No company called “{name}” is known. Search for the name instead."
        d = companies.page(con, hits[0]["id"])
        rel = {"ours": "the user's own company"}.get(d["relation"], d["relation"])
        L = [f"{d['name']}: {rel}" + (f" · {d['region']}" if d["region"] else "") + (f" · {', '.join(d['domains'][:3])}" if d["domains"] else "")]
        if d["people"]:
            L.append("Their people: " + "; ".join(p["name"] + (f" ({p['title']})" if p["title"] else "") for p in d["people"][:10]))
        if d["our_people"]:
            L.append(f"{USER.company} people involved: " + ", ".join(p["name"] for p in d["our_people"][:6]))
        deals = [x for x in d["deals"] if not self.until or not x.get("close_date") or x.get("is_open") is False and x["close_date"] <= self.until[:10] or x.get("is_open")]
        for x in deals[:12]:
            acv = f" · ACV {x['acv']:,.0f} {x.get('currency') or 'USD'}" if isinstance(x.get("acv"), (int, float)) and x["acv"] else ""
            L.append(f"- Deal: {x.get('name')} · {x.get('stage')} · {x.get('sale_type') or ''}{acv} · closes {x.get('close_date') or '?'}")
        ref = f"o-{d['id']}"
        self._show(ref, "company", d["name"], "", rel, f"/companies/{d['id']}", "\n".join(L))
        L[0] = f"[{ref}] " + L[0]
        n = 0
        for a in d["activity"]:
            m = re.search(r"(\d+)$", str(a["id"]))
            it = con.execute("SELECT id, kind, ts, subject FROM items WHERE id=?", (int(m.group(1)),)).fetchone() if m else None
            r = self.ref_of(it) if it else None
            if not r or not self.allowed(r, it["ts"], it["subject"]) or n >= 10:
                continue
            c = self._content(r, brief=True)
            L.append(self._line(r, c["kind"], c["title"], it["ts"], c["who"], c["url"]) + "\n   " + clip(flat(c["text"]), 260))
            self._show(r, c["kind"], c["title"], it["ts"], c["who"], c["url"], clip(flat(c["text"]), 260))
            n += 1
        self.trail.append({"do": "company", "text": f"Looked up {d['name']}"})
        return "\n".join(L)

    def _by_initials(self, name):
        """Companies whose initials these are ("LPS"), as people write them in mail."""
        from . import graph
        name = (name or "").strip()
        if not re.fullmatch(r"[A-Z]{3,6}", name):
            return []
        return [{"id": r["id"], "name": r["name"]} for r in self.con.execute("SELECT id, name FROM orgs WHERE merged_into IS NULL ORDER BY id")
                if len((r["name"] or "").split()) >= 3 and graph._namer(r["name"])(name)][:3]

    def calendar(self, q="", who="", since=None, until=None, free=False):
        from . import relevance
        con = self.con
        now = datetime.fromisoformat(self.until).replace(tzinfo=timezone.utc) if self.until else datetime.now(timezone.utc)
        a, b = since or _iso(now - timedelta(days=10)), until or _iso(now + timedelta(days=21))
        p = relevance.resolve(con, who) if who else None
        names = {who.lower()} | ({p["name"].lower()} | {x.lower() for (x,) in con.execute("SELECT alias FROM people_aliases WHERE person_id=?", (p["id"],))} if p else set()) if who else set()
        _, ws = words_of(q)
        L = []
        for r in con.execute("SELECT i.id, i.ts, i.subject, i.payload, m.id AS mid FROM items i LEFT JOIN meetings m ON m.event_item_id=i.id WHERE i.kind='event' AND i.noise=0 "
                             "AND i.ts >= ? AND i.ts <= ? ORDER BY i.ts", (a, b)):
            e = json.loads(r["payload"] or "{}")
            title = e.get("subject") or r["subject"] or ""
            if e.get("isCancelled") or e.get("removed"):
                continue
            if profile.PERSONAL.search(title) or not self.allowed(f"ev-{r['id']}"):
                if not (names or ws):   # the time is taken; what it is stays with the user
                    L.append(f"{_when(r['ts'])} · busy")
                continue
            att = [x.lower() for x in e.get("attendees") or []]
            if names and not any(n in x or n in title.lower() for n in names for x in att + [""]):
                continue
            if ws and not any(w.lower() in title.lower() for w in ws):
                continue
            line = f"[ev-{r['id']}] {_when(r['ts'])} · {title} · with {self._names(e.get('attendees'), 6) or 'no one else'} · {USER.first} {e.get('response') or 'has no reply on it'}"
            self._show(f"ev-{r['id']}", "event", title, r["ts"], "", "/meetings", line)
            L.append(line + (f" · recorded [m-{r['mid']}]" if r["mid"] else ""))
            if len(L) >= 25:
                break
        if free and not self.until:
            L += ["Free slots:"] + relevance.free_slots(con)
        self.trail.append({"do": "calendar", "text": "Checked the calendar" + (f" for {who or q}" if who or q else "")})
        return "\n".join(L) or "Nothing in the calendar for that."

    def files(self, q="", since=None, k=14, who=""):
        """Files by name, by kind ("excel", "deck") and by who sent or owns them: this Mac, SharePoint and OneDrive, and what came
        with mail and messages. Newest first; the assistant also sees what landed in Downloads or on the Desktop since the last scan."""
        con = self.con
        _, ws = words_of(q)
        ws = [w.lower().strip(".") for w in ws] or [w.lower() for w in re.findall(r"\w+", q)]
        ext = {e for w in ws for e in TYPES.get(w, ())}
        ws = [w for w in ws if w not in TYPES and w not in ("file", "files", "latest", "newest", "last", "attachment", "document")]
        pid, names = self._named(who) if who else (None, set())
        if not (ws or ext or who or self.own):
            return "Say which words are in the file's name."
        every = []   # (when, ref, name, where, whose, characters of text held)
        for r in con.execute("SELECT id, source_id, subject, thread, ts, from_name, url, length(COALESCE(text,'')) AS n FROM items WHERE kind='doc' AND source_id IN ('sharepoint','local')"):
            every.append((r["ts"] or "", f"{'lf' if r['source_id'] == 'local' else 'sp'}-{r['id']}", r["subject"] or "", r["thread"] or "", r["from_name"] or "", r["n"]))
        for r in con.execute("SELECT a.id, a.name, m.subject, m.from_name, m.from_address, COALESCE(m.received_at, m.sent_at) AS ts, length(COALESCE(a.text,'')) AS n FROM mail_attachments a "
                             "JOIN mail_messages m ON m.item_id=a.item_id WHERE a.is_inline=0"):
            every.append((r["ts"] or "", f"ma-{r['id']}", r["name"] or "", f"attached to “{r['subject']}”" + (f" from {r['from_name']}" if r["from_name"] else ""), f"{r['from_name']} {r['from_address']}", r["n"]))
        for r in con.execute("SELECT a.id, a.name, c.conversation_name, c.author, c.sent_at FROM chat_attachments a JOIN chat_messages c ON c.item_id=a.item_id"):
            every.append((r["sent_at"] or "", f"ca-{r['id']}", r["name"] or "", f"shared in {r['conversation_name'] or 'a chat'}" + (f" by {r['author']}" if r["author"] else ""), r["author"] or "", 1))
        every += self._landed() if self.own and not who else []
        found = []   # every word in the name first; a word found only in its folder or subject counts for less
        for f in every:
            name, where = f[2].lower(), f[3].lower()
            if ext and name.rsplit(".", 1)[-1] not in ext or who and not any(n in f[4].lower() for n in names):
                continue
            hit = sum(1.0 if w in name else 0.4 if w in where else 0 for w in ws) / len(ws) if ws else 1.0
            if hit >= 0.5:
                found.append((round(hit, 2), *f))
        L, seen = [], set()
        for _, ts, ref, name, where, _, n in sorted(found, key=lambda f: (f[0], f[1].replace(" ", "T")), reverse=True):
            if (since and ts < since) or not self.allowed(ref, ts, name) or (name.lower(), where) in seen:
                continue
            seen.add((name.lower(), where))
            L.append(self._line(ref, "document", name, ts, where, "" if ref.startswith("~") else f"doc:{ref}") + ("" if n else " · only its name is known"))
            self._show(ref, "document", name, ts, where, "" if ref.startswith("~") else f"doc:{ref}", name)
            if len(L) >= k:
                break
        what = (f"files named “{flat(q)}”" if q else "the newest files") + (f" from {who}" if who else "")
        self.trail.append({"do": "files", "text": f"Looked for {what}", "n": len(L)})
        return "\n".join(L) or f"No file {f'with “{q}” in its name' if q else ''}{f' from {who}' if who else ''}. Search for what it says instead."

    def _landed(self, days=21):
        """Files in Downloads and on the Desktop the last scan has not read: their path is their reference."""
        from . import chat_tools
        held = {(r[0] or "").lower() for r in self.con.execute("SELECT subject FROM items WHERE kind='doc' AND source_id='local'")}
        since, out = datetime.now().timestamp() - days * 86400, []
        for d in ("Downloads", "Desktop"):
            for f in (chat_tools.HOME / d).glob("*.*"):
                try:
                    if f.name.startswith((".", "~$")) or f.name.lower() in held or f.stat().st_mtime < since or not f.is_file() or not chat_tools.allowed_path(str(f)):
                        continue
                    out.append((_iso(datetime.fromtimestamp(f.stat().st_mtime, timezone.utc)), f"~/{d}/{f.name}", f.name, f"in {d}", "", f.stat().st_size))
                except OSError:
                    continue
        return out


def _date(v, end=False):
    """An ISO date the model gave, as the start (or end) of that day; None when it is not one."""
    m = re.match(r"(\d{4}-\d\d-\d\d)", str(v or ""))
    return m.group(1) + ("T23:59:59" if end else "") if m else None
