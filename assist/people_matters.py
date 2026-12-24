"""What was said about somebody's job, health or pay stays with the people it was said to (24 Dec 2026).

A draft goes to somebody. An email or a chat about such a matter (sick leave, a dismissal, pay, a skills review, something
told in confidence) may feed a draft only when everyone the draft goes to was on it; a meeting's notes lose the parts about one
unless they were all there, and what is named after one is left out. Mail carries no label for this (1 of 1,096 sent emails had
one), so until then a draft's lookups could read about a hundred such emails and only the prompt kept them out.

Used by everything that writes to other people: assist/lookup.py (Desk), replies.py, new_mail.py, chat_reply.py, feedback.py. What
only the user reads (Ask SleePO, briefs, briefings) is not screened.
"""
import functools
import json
import re

from . import mailtext, profile

WORDS = re.compile(r"(?<!\w)(?:"
                   # the job
                   r"interim manager|roles? clarity|skills? (?:assessment|gap analysis)|(?:performance|salary|compensation|pay|disciplinary) (?:review|conversation|meeting|hearing)|(?:compensation|bonus|commission|pay) (?:plan|package|letter|statement)s?|"
                   r"performance (?:improvement plan|concerns?)|disciplinary|dismissals?|resign(?:ation|ed|ing|s)|made redundant|redundancies|lay-?offs?|laid off|"
                   r"severance|settlement agreement|garden(?:ing)? leave|termination (?:letter|meeting)|terminat(?:ion|e|ing) (?:of )?(?:his |her |their |your |the )?employment|"
                   r"(?:\w['’]s?|his|her|their) (?:termination|departure|dismissal)|leaving the company|(?:last|final) (?:working )?day (?:with|at|will|is)|employment (?:contract|lawyer|tribunal)s?|"
                   r"grievances?|harassment|whistle-?blow\w*|HR (?:matter|investigation|case|complaint)|"
                   # pay
                   r"(?<!average )(?<!analyst )(?<!typical )(?<!loaded )(?<!median )salar(?:y|ies)(?! (?:(?:cost|band|benchmark|range|rate|survey)s?\b|for an? ))|pay (?:rise|increase)s?|"   # not a cost model's
                   # health and family
                   r"(?:sick|medical|parental|maternity|paternity|compassionate) leave|burn-?out|hospitali[sz]ed|surgery|pregnan(?:t|cy)|bereavement|mental health|"
                   # French and German
                   r"rupture conventionnelle|licenciements?|entretien préalable|arrêts? (?:de travail|maladie)|congé (?:maternité|paternité|parental|maladie)|salaires?|prud['’]?hommes|"
                   r"krankgeschrieben|Krankmeldung|Elternzeit|Mutterschutz|Gehalt(?:serhöhung)?|Abfindung|Aufhebungsvertrag"
                   r")(?!\w)", re.I)
# told in confidence: about a person or not (a budget, a deal), it is for those it was told to
CONFIDENCE = re.compile(r"(?<!\w)(?:"
                        r"strictly confidential|in (?:strict )?confidence|(?:keep|stays?) (?:(?:this|it|that|all of this) )?(?:strictly |just )?(?:between (?:us|you|the)|confidential|private|to yourself)|for your eyes only|"
                        r"(?:do not|don['’]t|not to|never|please avoid) shar(?:e|ing) (?:(?:this|it|these|the) )?(?:\w+ ){0,2}(?:with (?:any(?:one|body)|others?)|further|beyond|outside|internally|yet)|not yet (?:been )?(?:announced|public)|not for (?:sharing|circulation|distribution)"
                        r")(?!\w)", re.I)
CONFIDENTIAL = re.compile(r"\b(?:confidential|confidentiel(?:le)?s?|vertraulich)\b", re.I)   # in an email's subject
# a meeting m whose notes may feed a draft: not personal, and not kept as an HR matter
MEETING_OK = "COALESCE(m.status,'') != 'personal' AND NOT EXISTS (SELECT 1 FROM items n WHERE n.id=m.note_item_id AND n.retention IN ('hr_legal','people','private'))"
# what is said about a person rather than about the work: how they are judged, what is planned for them, what they are paid. It
# counts in the user's notes on somebody, and in a line that names somebody (or says he, she, them)
JUDGED = re.compile(r"(?<!\w)(?:"
                    r"roles? (?:(?:is|was|will be) )?(?:under review|kept|reassess\w*|in question|at risk|clarity)|under review|reassess\w*|(?:role|contract)/(?:role|contract)|contract renewal|"
                    r"(?:negotiated|planned|early|managed|his|her|their|\w+['’]s) exit|exit (?:package|plan for|targeted|terms|date|agreement)|performance (?:and exit|feedback|management|issues? with)|poor performance|"
                    r"departures?|offboard\w*|(?:is|was|are|be) leaving|leaving (?:the (?:company|team|business)|formally|us|for (?!the )|(?:at the )?end of|on \d)|(?:has|have) (?:resigned|left the)|restructur\w+|re-?organi[sz]\w+|"
                    r"fired|firing|let (?:him|her|them) go|let go|dismiss(?:ed|ing)?(?! as\b)|on notice|compromise agreement|"
                    r"legal(?:ly)? (?:is )?(?:engaged|advice|counsel|risk|case|strategy|stance|action|threat)|law ?suits?|lawyers?|litigation|"
                    r"compensation|bonus(?:es)?|retention (?:bonus|risk|plan)|paid (?:below|above|less|more)|below market|(?:his|her|their|\w+['’]s?|for|a) promotion|promoted? (?:to|him|her|them)|demot\w+|commission dispute|total comp|OTE|"
                    r"potential (?:\w+ ){0,2}(?:hire|candidate)|candidate for|as an? (?:\w+ )?(?:hire|candidate)|(?:strong|good|right) (?:candidate|fit for)|\w+['’]s (?:application|candidacy)|"
                    r"replac(?:e|es|ing) (?:him|her|them)|(?:his|her|their|\w+['’]s?|\w+) replacement|replacement for|backfill\w*|job[- ]?(?:hunt|search)\w*|actively looking(?= elsewhere|[;,.]|$)|looking for (?:a (?:new )?job|another job|other jobs)|"
                    r"not (?:(?:fully|really|yet) )?(?:engag\w+|contribut\w+|respond\w*|deliver\w*|perform\w*|cooperat\w+|trust\w*|aligned with)|disengag\w+|no (?:visible |real |clear )?output|no assigned work|"
                    r"lack(?:s|ing)? (?:of )?(?:\w+ ){0,3}(?:ownership|initiative|skills?|experience|confidence|engagement|leadership|context|depth|rigou?r|discipline)|keeps? pushing back|push(?:es|ed|ing)? back on (?:the )?decision|resist\w*|"
                    r"defensive|difficult to work|unreliable|weak(?:ness(?:es)?|est)?|cynical|nearly left|close to leaving|needs reminders|burn(?:ed|t) out|"
                    r"morale|(?:team|his|her|their) (?:motivation|atmosphere)|loose cannon|trust issues?|(?:lost|loses|losing) trust|frustrated|frustrations?|isolated|not being heard|mis-?aligned|tensions? (?:with|between)|conflict (?:with|between)|hurting|toxic|"
                    r"concern(?:s|ed)? (?:about|with|over) (?:him|her|them|his|her|their)|skills? gaps?|angling|limbo|"
                    r"creates? (?:\w+ )?pressure|(?-i:HR)|(?:his|her|their|\w+['’]s) quarterly reviews?"
                    r")(?!\w)", re.I)
HEARSAY = re.compile(r"\b(?:described as|judged|seen as|regarded as|comes across|reputation|declin(?:ed|es)|no reply)\b|\b[Pp]er (?-i:[A-ZÀ-Ý])\w+", re.I)   # in those notes only
TITLE = re.compile(r"\b(?:hiring|recruit\w+|(?:job|PM|manager|director|engineer|new) (?:interview|candidate|role)|compensation|restructur\w+|re-?org\w*|offboard\w*|legal strategy|people (?:matters?|topics?|review)|"
                   r"(?:team|\w+) performance (?:review|management)|team (?:changes|assessment|morale))\b", re.I)   # a meeting named so is about people throughout
ORDINARY = re.compile(r"(?:legal|law|litig|under review|reassess|restructur|re-?organi|compensation|conflict|tension|replacement|frustrat|concern|not |no |exit|promotion|risk|creates?|keeps? |push|resist|isolated|hurting|burn|mis-?align|(?:strong|good|right) )", re.I)   # in mail, business too
SOMEBODY = r"he|she|him|her|his|hers"
LISTS = re.compile(r"^#{1,6} .*\b(?:next steps?|actions?|action items|to-?dos?|decisions|follow[- ]?ups?|agenda|summary|overview|prochaines étapes|nächste Schritte)\b", re.I)   # each line stands alone
AROUND = 6   # how many turns before and after such words leave a transcript with them


def about(text):
    t = (text or "").replace("_", " ")   # "Ada_Lee_Compensation_Plan.pdf" too
    return bool(WORDS.search(t) or CONFIDENCE.search(t))


def _items(lines):
    """Lines in the pieces they are read in: a bullet with what is indented under it, or a paragraph's line."""
    out = []
    for x in lines:
        if out and x.strip() and out[-1][0].strip() and len(x) - len(x.lstrip()) > len(out[-1][0]) - len(out[-1][0].lstrip()):
            out[-1].append(x)
        else:
            out.append([x])
    return out


def _headed(names):
    """A heading may name the team instead of a person ("Team restructuring")."""
    return re.compile(names.pattern + r"|(?<!\w)(?i:teams?|staff|people|engineers?|engineering)(?!\w)") if names else None


def judges(text, names=None, mail=False):
    """A line that says how somebody does, what is planned for them or what they are paid. names: a pattern of the people the
    user knows; without it, any line with such words counts (the user's own notes on one person). mail: emails and chats say
    "our lawyers" or "under review" about business, so those words do not count there."""
    return any((names is None or names.search(x)) and any(not (mail and ORDINARY.match(m.group(0))) for m in JUDGED.finditer(x))
               or names is not None and _instead(names).search(x) for x in (text or "").splitlines())


@functools.lru_cache(maxsize=8)
def _instead(names):
    """Replacing, keeping or hiring somebody named: "could replace or supplement Ben", "modelling the Ben hire"."""
    who = "(?:" + names.pattern.replace(rf"|(?i:{SOMEBODY})", "") + ")"
    return re.compile(rf"(?<!\w)(?i:replac(?:e|es|ing)|promot(?:e|es|ing)|dismiss(?:es|ing)?|terminat(?:e|es|ing)|sidelin(?:e|es|ing))\s+(?:(?:or|and) \w+ )?{who}|{who} hire(?!\w)")


def without(text, names=None):
    """Notes without what they say about such a matter: a section about one goes; in the others the lines about one."""
    text = text or ""
    if not about(text) and not (names and judges(text, names)):
        return text
    parts = re.split(r"(?m)^(?=#{1,6} )", text)
    if len(parts) == 1:
        parts = re.split(r"(?<=\n)(?=\s*\n)", text)
        if len(parts) == 1:
            parts = text.splitlines(True)
    out, headed = [], _headed(names)
    for p in parts:
        head, _, rest = p.partition("\n")
        if not head.startswith("#"):
            head, rest = "", p
        items = _items(rest.splitlines(True))
        bad = [bool(about(it[0]) or names and judges(it[0], names)) for it in items]
        lines, gone = (sum(bool(x.strip()) for it, b in zip(items, bad) if b or not only for x in it) for only in (False, True))
        named = head and (about(head) or names and judges(head, headed)) and ("," not in head or any(bad))   # "Budget, pay rises and the deck" is about more
        if gone * (6 if named and "," in head else 3) > lines > 0 and gone and not LISTS.search(head) or named and "," not in head:
            continue
        keep = [x for it, b in zip(items, bad) if not b for x in it if not about(x) and not (names and judges(x, names))]
        if "".join(keep).strip() or not rest.strip():
            out.append((head + "\n" if head else "") + "".join(keep))
    return re.sub(r"\n{3,}", "\n\n", "".join(out)).strip()


def trimmed(text):
    """A paragraph without its sentences about such a matter."""
    return text if not about(text) else " ".join(s for s in re.split(r"(?<=[.!?;])\s+", text) if not about(s))


def profile_notes(con, pid, md):
    """The user's notes on a person as a draft may use them: what they do, and what was said with them there. What others said
    of them, how they are judged and what is planned for them stays with the user, as does everything from a meeting they
    were not in: the draft may be to that very person."""
    with_them, notes, out = Screen(con, [pid]), None, []
    for line in (md or "").splitlines():
        if line.strip() and not line.startswith("#"):
            if about(line) or JUDGED.search(line) or HEARSAY.search(line):
                continue
            m = re.search(r"notes\.granola\.ai/[dt]/([0-9a-f-]{36})", line)
            if m:
                if notes is None:
                    notes = {k: r[0] for r in con.execute("SELECT id, url FROM items WHERE kind='note' AND url IS NOT NULL") for k in re.findall(r"[0-9a-f-]{36}", r[1])}
                if m.group(1) not in notes or not with_them.there(notes[m.group(1)]):
                    continue
        out.append(line)
    return re.sub(r"(?m)^#{1,6} [^\n]*\n+(?=#|\Z)", "", "\n".join(out).strip() + "\n").strip()   # no heading over nothing


def without_turns(turns, names=None):
    """A transcript's turns without the stretches about such a matter."""
    out = {j for i, t in enumerate(turns) for n in [AROUND if about(t) else 2 if names and judges(t, names) else None] if n is not None for j in range(i - n, i + n + 1)}
    return [t for i, t in enumerate(turns) if i not in out]


class Screen:
    """What a draft may not draw on, for the people it goes to (addresses, names or person ids; the user is left out). With
    nobody named, every such matter is kept out."""

    def __init__(self, con, readers=()):
        self.con, self._ids, self._memo, self._names = con, {}, {}, None
        self.readers = {self._key(x) for x in readers if x and not (isinstance(x, str) and (profile.ADDRESS.search(x) or profile.is_me(x)))}

    @property
    def names(self):
        """Everyone the user knows, by full or first name, and "he", "she"."""
        if self._names is None:
            full = {r[0] for r in self.con.execute("SELECT name FROM people WHERE is_me=0") if len(r[0]) > 2}
            who = sorted({re.escape(x) for n in full for x in (n, n.split()[0]) if len(x) > 2}, key=len, reverse=True)
            self._names = re.compile(r"(?<!\w)(?:" + "|".join(who + [f"(?i:{SOMEBODY})"]) + r")(?!\w)")
        return self._names

    def _key(self, x):
        """A person's id when SleePO knows them (they may use two addresses), else the address or name as given."""
        if isinstance(x, int):
            return x
        k = x.strip().lower()
        if k not in self._ids:
            r = self.con.execute("SELECT person_id FROM people_aliases WHERE alias=?", (k,)).fetchone() or \
                self.con.execute("SELECT id FROM people WHERE lower(name)=?", (k,)).fetchone()
            self._ids[k] = r[0] if r else k
        return self._ids[k]

    def there(self, iid):
        """Everyone the draft goes to was on this email, in this chat or at this meeting."""
        if not self.readers:
            return False
        m = self.con.execute("SELECT from_address, to_json, cc_json FROM mail_messages WHERE item_id=?", (iid,)).fetchone()
        if m:
            on = {self._key(a) for a in [m["from_address"]] + [x.get("address") for c in ("to_json", "cc_json") for x in json.loads(m[c] or "[]")] if a}
        else:
            on = {r[0] for r in self.con.execute("SELECT entity_id FROM mentions WHERE ref_type='item' AND ref_id=? AND entity_type='person' AND COALESCE(verdict,'') != 'rejected' "
                                                 "AND role IN ('author','dm','member','attendee','invitee','speaker')", (iid,))}
        return self.readers <= on

    def hides(self, iid, throughout=False):
        """An email or chat about such a matter, or a meeting, event or file named after one, that not all of them have seen.
        throughout: only when all of it is (told in confidence, or named so): then what came out of it is private too, while
        an email that also mentions somebody's pay may have asked for a price list."""
        if iid not in self._memo:
            r = self.con.execute("SELECT i.kind, i.subject, i.text, m.body_text AS mail, c.body_text AS chat FROM items i LEFT JOIN mail_messages m ON m.item_id=i.id "
                                 "LEFT JOIN chat_messages c ON c.item_id=i.id WHERE i.id=?", (iid,)).fetchone()
            title, said = (r["subject"] or "", "") if r else ("", "")
            if r and r["kind"] in ("mail", "sent"):
                said = mailtext.readable(r["mail"] or r["text"])
            elif r and r["kind"] in ("chat", "channel"):
                said = r["chat"] or r["text"] or ""
            named = r and r["kind"] in ("note", "event") and TITLE.search(title)
            named = bool(named or r and r["kind"] in ("mail", "sent") and CONFIDENTIAL.search(title) or CONFIDENCE.search(said))
            some = named or about(f"{title}\n{said}") or judges(said, self.names, mail=True)
            self._memo[iid] = (False, False) if not some or self.there(iid) else (True, named)
        return self._memo[iid][throughout]

    def open(self, title, items=()):
        """An open item, task or step this draft may name: its words are not about such a matter, nor is it from an email, chat or
        meeting (items) that is throughout; or all of them were there."""
        items = [i for i in items if i]
        return not any(self.hides(i, throughout=True) for i in items) and (not (about(title) or judges(title, self.names)) or bool(items) and all(self.there(i) for i in items))

    def sources(self, fact, fid):
        """The emails, messages and meetings a register item comes from."""
        return [fid] if fact in ("mail", "chat") else [r[0] for r in self.con.execute("SELECT item_id FROM fact_sources WHERE fact_type=? AND fact_id=? AND item_id IS NOT NULL", (fact, fid))]

    def register(self, items):
        """Open items (assist/loops.py) this draft may name."""
        return [l for l in items if self.open(f"{l['title']}\n{l['detail'] or ''}", self.sources(l["fact_type"], l["fact_id"]))]

    def tasks(self, items):
        """Tasks (assist/tasks.py) this draft may name, each with only the steps it may."""
        from . import loops

        def ok(t):
            got = [x for x in t.get("sources") or [] if isinstance(x, dict)]
            facts = [loops.fact(self.con, f"l-{n}") for n in {t.get("loop_id"), *(x.get("loop_id") for x in got)} if n]
            return self.open(f"{t['title']}\n{t.get('done_when') or ''}", [x.get("item_id") for x in got] + [i for f in facts if f for i in self.sources(*f)])
        return [{**t, "subtasks": [s for s in t.get("subtasks") or [] if ok(s)]} for t in items if ok(t)]

    def item(self, ref):
        """The item a search result's reference stands for (e-12, c-34, m-5…), or None."""
        m = re.fullmatch(r"(e|c|ev|sp|lf|m|ma|ca)-(\d+)", str(ref or ""))
        if not m:
            return None
        k, n = m.group(1), int(m.group(2))
        sql = {"m": "SELECT note_item_id FROM meetings WHERE id=?", "ma": "SELECT item_id FROM mail_attachments WHERE id=?", "ca": "SELECT item_id FROM chat_attachments WHERE id=?"}.get(k)
        r = self.con.execute(sql, (n,)).fetchone() if sql else (n,)
        return r[0] if r else None

    def notes(self, note_item_id, text):
        """A meeting's notes as this draft may use them."""
        if not text or (note_item_id and self.there(note_item_id)):
            return text
        return "" if note_item_id and self.hides(note_item_id) else without(text, self.names)

    def hit(self, h):
        """A search hit that must not be used: about such a matter by its item, or by the words that would be quoted."""
        from . import loops
        iid, fact, said = self.item(h.get("ref")), loops.fact(self.con, h.get("ref")), f"{h.get('title') or ''}\n{h.get('snippet') or ''}"
        if fact:
            return not self.open(said, self.sources(*fact))
        if iid and self.hides(iid):
            return True
        return h.get("kind") not in ("email", "chat") and bool(about(said) or judges(said, self.names)) and not (iid and self.there(iid))

    def lines(self, lines):
        """Lines of open items, tasks or hits, without the ones about such a matter."""
        return [x for x in lines if not about(x) and not judges(x, self.names)]
