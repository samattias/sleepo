"""What the assistant knows before it looks anything up (Ask SleePO, 24 Dec 2026).

- background(con): who the user is, what they work towards, the initiatives and where each stands, the people close to them,
  the words used here, how they write and work, and the soul pages. It goes into the system prompt, the same text for every
  question of a conversation, so it is read from the cache after the first. Until 24 Dec 2026 an answer started with this
  folder's CLAUDE.md, 76,000 tokens written for whoever develops SleePO, and was told to go and read these pages itself:
  most answers never did, and a draft's voice and strategy came from luck.
- start(con, question): for a question that comes with nothing on screen, the people it names and what a first search finds,
  so the simplest questions need no lookup and the rest start one round ahead.
- given(folder): the context files a conversation was started with (an email with its thread, a meeting, an initiative), in
  the question itself instead of a file to go and read.
- now(con): the date and time, and the meetings still to come today.

All of it is read from what the user and their organisation set up; with none of it (a new installation) the sections are
left out, and nothing here names anyone.
"""
import re
from datetime import datetime
from pathlib import Path

from . import db, profile, soul
from .promptkit import USER, untrusted

GIVEN = 60000        # characters of context files that ride with a question; the rest stays in the file
PEOPLE = 26          # people close to the user, listed with title and address
TERM = 170           # characters of a term's meaning


# ------------------------------------------------------------------------------------------------ the background
def _page(rel, skip=(), tables=True):
    """A memory page as its reader needs it: no frontmatter, title, unfilled lines, notes to the user or `skip` sections."""
    parts = []
    for h, b in soul.sections(soul.read(rel)):
        if h.startswith((*soul.SKIP, *skip)):
            continue
        body = "\n".join(x for x in b.splitlines() if tables or not x.lstrip().startswith("|")).strip()
        if body:
            parts.append((f"## {h}\n" if h else "") + body)
    return "\n\n".join(parts)


def _cut(s, n):
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0].rstrip(".,;:") + "…"


def _terms():
    """The glossary as one line a term: the first table whose first column is Term."""
    p = db.ASSIST / "memory/glossary.md"
    out, on = [], False
    for line in (p.read_text(errors="ignore") if p.exists() else "").splitlines():
        if not line.startswith("|"):
            on = on and bool(line.strip())
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and cells[0].lower() == "term":
            on = True
        elif on and len(cells) > 1 and not set(cells[0]) <= set("-: ") and cells[0]:
            m = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", cells[1])
            out.append(f"- {cells[0]}: {_cut(m, TERM)}")
    return "\n".join(out)


def _bets(con):
    """The initiatives by weight, each with its health and what comes next, dated."""
    from . import initiatives
    try:
        rows = initiatives.portfolio(con)
    except Exception:
        return ""
    out = []
    for r in rows:
        last = r["last_update"] or {}
        out.append(f"- {r['name']} [{r['slug']}], weight {r['weight']}" + (f", {r['health'].replace('_', ' ')}" if r["health"] else "") + "."
                   + (f" {_cut(last['status'], 300)} (as of {last['approved_at'][:10]})" if last.get("status") else f" Goal: {_cut(r['goal'], 200)}" if r["goal"] else "")
                   + (f" Next: {_cut(r['milestone'], 200)}" if r["milestone"] else ""))
    return (f"{USER.first}'s initiatives by weight, with where SleePO last put them (look up bets for the detail):\n" + "\n".join(out)) if out else ""


def _people(con):
    """The people the user works with most closely: who they are to them, and the address to write to."""
    from . import dynamics
    order = {"manager": 0, "report": 1, "peer": 2, "team": 3, "colleague": 4, "external": 5}
    rows = []
    try:
        circle = dynamics.circle(con)
    except Exception:
        circle = {}
    for pid, rel in circle.items():
        p = con.execute("SELECT id, name, title, role FROM people WHERE id=? AND COALESCE(is_me,0)=0 AND COALESCE(active,1)=1", (pid,)).fetchone()
        if not p:
            continue
        a = con.execute("SELECT alias FROM people_aliases WHERE person_id=? AND alias LIKE '%@%' ORDER BY (alias LIKE ?) DESC, length(alias) LIMIT 1",
                        (pid, f"%{(p['name'] or '').split()[-1].lower()}%")).fetchone()
        rows.append((order.get(rel, 6), p["name"], f"- {p['name']}, {p['title'] or p['role'] or 'no title known'} ({dynamics.label(rel, USER.first)})" + (f" · {a[0]}" if a else "")))
    return "\n".join(r[2] for r in sorted(rows)[:PEOPLE])


def _soul(name, wanted=None):
    t, _ = soul.text(name, wanted)
    return re.sub(r"^### ", "## ", t, flags=re.M)


CARRY = [(name, wanted) for key, _, name, wanted, _ in soul.USES if key == "chat"]   # one map of who reads what: soul.USES


def background(con):
    """The sections above as one text, headings and all."""
    me = profile.get()
    who = _page("memory/context/me.md") or f"{USER.name}, {USER.role} at {USER.company}." + (f" Reports to {me['manager']}." if me.get("manager") else "")
    titles = soul.titles()
    parts = [(f"Who {USER.first} is", who),
             (f"What {USER.first} is working towards", "\n\n".join(x for x in (_page("memory/context/strategy.md", skip=("Bets now",), tables=False), _bets(con)) if x)),
             (f"The people closest to {USER.first}", _people(con)),
             (f"Words used at {USER.company}", _terms()),
             (f"How {USER.first} writes and works", _page("memory/context/preferences.md", skip=("Briefs", "Meeting prep")))]
    for name, wanted in CARRY:
        have = [w for w in wanted if soul.section(name, w)] if wanted else None
        parts.append((titles[name], _soul(name, have) if have or not wanted else ""))
    return "\n\n".join(f"# {h}\n{t.strip()}" for h, t in parts if t and t.strip())


# ------------------------------------------------------------------------------------------------ with the question
def now(con, meetings=True):
    """One line: the date and time where the user is, and the meetings still to come today."""
    t = datetime.now(profile.HERE)
    line = f"It is {t.strftime('%A')} {t.day} {t.strftime('%B %Y, %H:%M')}."
    if not meetings:
        return line
    from . import prep
    try:
        evs = [e for e in prep.upcoming(con, 1) if datetime.fromisoformat(e["start"]).astimezone(profile.HERE).date() == t.date()]
    except Exception:
        return line
    say = lambda e: f"{datetime.fromisoformat(e['start']).astimezone(profile.HERE).strftime('%H:%M')} {e['subject']}" + (f" ({', '.join(e['attendees'][:4])})" if e["attendees"] else "")
    return line + (" Meetings still to come today: " + "; ".join(say(e) for e in evs[:8]) + "." if evs else " No more meetings today.")


def given(folder):
    """The context files in a conversation's folder ("Page context.md", "Reply context.md", …) as blocks for the question."""
    out, left = [], GIVEN
    for f in sorted(Path(folder).glob("* context.md")) if folder and Path(folder).is_dir() else []:
        text = f.read_text(errors="ignore").strip()
        if not text or left < 2000:
            continue
        cut = text[:left]
        left -= len(cut)
        out.append(untrusted("material", cut + (f"\n(the first {len(cut):,} of {len(text):,} characters; the rest is in {f}, with Read)" if len(text) > len(cut) else ""),
                             f'file="{f.name}"'))
    return "\n\n".join(out)


NAME = re.compile(r"[A-ZÀ-Þ][\w'’-]+(?:\s+[A-ZÀ-Þ][\w'’-]+)?")
SKIP_NAMES = {"i", "the", "what", "who", "when", "where", "why", "how", "can", "could", "please", "do", "does", "is", "are", "did", "write", "draft", "make", "give", "show", "find", "see",
              "tell", "check", "look", "email", "teams", "slack", "excel", "word", "powerpoint", "hi", "hello", "thanks", "add", "create", "review", "summarise", "summarize", "prepare"}


def _named(con, question):
    """People the question names: a person's own line, once each, at most four."""
    from . import relevance
    seen, out = set(), []
    words = [m.group(0) for m in NAME.finditer(question)]
    words += [w for w in re.findall(r"[a-zà-ÿ]{3,}", question) if w not in SKIP_NAMES] if not words else []
    for w in words:
        for cand in (w, *w.split()) if " " in w else (w,):
            if cand.lower() in SKIP_NAMES:
                continue
            p = relevance.resolve(con, cand)
            if p and p["id"] not in seen and not profile.is_me(p["name"]) and p["name"].lower().split()[0].startswith(cand.lower().split()[0][:4]):
                seen.add(p["id"])
                out.append(p)
                break
        if len(out) >= 4:
            break
    return out


def start(con, desk, question, chip=None):
    """What SleePO found by itself for the first question of a conversation: the earlier conversations on what is on screen
    (chip), or, with nothing on screen, the people the question names and the first hits for its words. `desk` is the run's
    own (assist/toolbox.py), so what is shown here counts as shown. "" when there is nothing to show."""
    q = " ".join((question or "").split())
    if chip:
        from . import said
        before = []
        for d in said.about(con, chip["kind"], chip["ref"], exclude=desk.here):
            before.append(said.lines(d))
            desk._show(f"q-{d['id']}", "conversation", d["title"], d["at"], USER.name, "", before[-1])
        return untrusted("earlier_conversations", "\n".join(before), 'note="what was said with SleePO about this before; it may have moved on since"') if before else ""
    if len(q) < 4:
        return ""
    parts = []
    people = _named(con, q)
    for p in people:
        t = desk.person(p["name"])
        head = t.split("\nLatest with them:")[0].split(f"\nBetween them and {USER.first}")[0]
        parts.append(head[:1500])
    hits = desk.search(q[:300], k=7)
    if hits.startswith("["):
        parts.append("First search results:\n" + hits[:7000])
    desk.trail.clear()   # not steps the assistant took
    if not parts:
        return ""
    return untrusted("first_look", "\n\n".join(parts), 'note="what SleePO found with the words of the question; a start, not the answer"')
