"""Context budgets: one way to make a pack fit (review of 14 Dec 2026, DESIGN-MEMORY-REVIEW.md 4.6).

Packs were cut in different ways or not at all: the meeting brief had no cap (median 122,000 characters, at most 287,000),
the briefing cut from its end (where the strategy, the soul's rules and the user's own words sat), a live call kept the
first 40,000 characters of the brief's pack, a follow-up the first 80,000 of the transcript. Accuracy falls as input grows
and as near-duplicates pile up (Chroma, "context rot", 2025), so every pack now has a budget, and when over it the least
useful evidence goes first, from the end of its section (sections list their best lines first), never the material the
task is about and never the guidance.

fit(md, budget, keep, low) works on a Markdown pack: its sections are its headings ('#', '##', '###'); `keep` are heading
prefixes never trimmed (the email being answered, the invite); `low` are heading prefixes trimmed first, in the order
given (related-by-topic search hits, documents, the address book). Other sections are trimmed after those, the last one
first. A trimmed section says so in a line, so the model knows something was left out.
"""
import re

HEAD = re.compile(r"^#{1,3} ")
NOTE = "(shortened to fit: more of this section was left out)"


def _sections(md):
    """[(heading line or '', [lines])], in order."""
    out, head, buf = [], "", []
    for line in (md or "").split("\n"):
        if HEAD.match(line):
            out.append((head, buf))
            head, buf = line, []
        else:
            buf.append(line)
    out.append((head, buf))
    return [(h, b) for h, b in out if h or any(x.strip() for x in b)]


def _size(secs):
    return sum(len(h) + 1 + sum(len(x) + 1 for x in b) for h, b in secs)


def _name(h):
    return re.sub(r"^#{1,3} ", "", h or "").strip().lower()


def fit(md, budget, keep=(), low=()):
    """md cut to at most about `budget` characters, the least useful evidence first. Unchanged when it fits."""
    if not md or len(md) <= budget:
        return md
    secs = [(h, list(b)) for h, b in _sections(md)]
    keep = [k.lower() for k in keep]
    low = [k.lower() for k in low]

    def protected(h):
        n = _name(h)
        return not h or any(n.startswith(k) for k in keep)

    order = []   # which sections give up lines, first to last
    for k in low:
        order += [i for i, (h, _) in enumerate(secs) if _name(h).startswith(k) and not protected(h)]
    order += [i for i in reversed(range(len(secs))) if i not in order and not protected(secs[i][0])]
    cut = set()
    note = len(NOTE) + 1
    over = lambda extra=0: _size(secs) + note * (len(cut) + extra) > budget   # noqa: E731  (the notes count too)
    for i in order:
        h, b = secs[i]
        while b and over(0 if i in cut else 1):
            b.pop()
            cut.add(i)
        if not over():
            break
    lines = []
    for i, (h, b) in enumerate(secs):
        if h:
            lines.append(h)
        lines += b
        if i in cut:
            lines.append(NOTE if b else NOTE.replace("more of", "all of"))
    out = "\n".join(lines)
    return out if len(out) <= budget * 1.05 else out[:budget].rsplit("\n", 1)[0] + "\n" + NOTE   # the kept sections alone were over


def head_tail(text, budget, head=0.35):
    """A long text cut in the middle, not at the end: the start (who, what for) and the end (what was agreed) are kept.
    For transcripts, whose actions come last."""
    if not text or len(text) <= budget:
        return text
    a = int(budget * head)
    b = budget - a
    start = text[:a].rsplit("\n", 1)[0]
    end = text[-b:].split("\n", 1)[-1]
    return f"{start}\n\n[… {len(text) - len(start) - len(end):,} characters of the middle left out to fit …]\n\n{end}"


def _get(row, k):
    try:
        return row[k]
    except (KeyError, IndexError, TypeError):
        return None


def profile_block(con, p, n=1600, draft=False):
    """A person's profile for a pack: when it was last updated (profiles are notes kept by hand, often weeks old), their
    current work facts with the date each held from (assist/claims.py), then the profile itself, cut to n characters.
    One block for replies, new emails, chat replies and meeting briefs, which each had their own copy without dates
    (review of 14 Dec 2026, DESIGN-MEMORY-REVIEW.md 4.3). draft: for something written to people, only what may leave the
    user's own notes (assist/people_matters.py)."""
    out = []
    md = _get(p, "profile_md") or ""
    pid = _get(p, "id")
    if draft and md:
        from . import people_matters
        md = people_matters.profile_notes(con, pid, md)
    facts = []
    if pid:
        try:
            from . import claims
            cur = claims.current(con, "person", pid)
            facts = [claims.line(cur[a], w) for a, w in (("title", "title"), ("manager", "reports to"), ("org", "company")) if a in cur]
        except Exception:
            facts = []
    upd = (_get(p, "updated_at") or "")[:10]
    if md:
        out.append(f"(Profile notes, last updated {upd}: background, not checked facts)" if upd else "(Profile notes: background, not checked facts)")
    if facts:
        out.append("Work facts: " + "; ".join(f for f in facts if f))
    if md:
        body = re.sub(r"(?m)^#{1,3} ", "#### ", re.sub(r"^# .*\n", "", md))
        out.append(body if len(body) <= n else body[:n].rsplit(" ", 1)[0] + " …")
    return out
