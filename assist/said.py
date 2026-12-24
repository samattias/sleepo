"""What the user already said to SleePO about something: in Ask SleePO, and under drafts (24 Dec 2026).

Why: a conversation started from the same email in the afternoon knew nothing of the morning's, and the reply to a thread's next
message ignored what the user had asked for in the last one ("push back hard on this", "leave the discount out"): 50 of 298
recommended replies answered a thread the user had already talked through with SleePO. Their own words are the best evidence
there is of what they want.

about(): the conversations on one thing (an email's whole thread, a chat, a meeting…). matching(): those on some words.
Both read chat_threads and chat_turns only, newest first, never a deleted conversation. Nothing is stored."""
import json
import re

from .promptkit import USER

QUICK = re.compile(r"^\W*(?:write a new one|shorter|clearer|warmer|more direct|revise|draft the reply|propose a task|yes|no|ok(?:ay)?|thanks?|thank you|go ahead|perfect|great)\W*$", re.I)


def _clean(text):
    from .chat import FOLLOWUPS   # the buttons and cards under an answer
    return re.sub(r"\s+", " ", FOLLOWUPS.sub("", text or "")).strip()


def _day(at):
    from .lookup import _when
    return _when(at)


def _things(con, kind, ref):
    """The (kind, ref) pairs that are the same thing: every email of a thread, every message of a chat."""
    ref = str(ref)
    if kind == "email" and ref.isdigit():
        from . import threads
        return {("email", str(r["item_id"])) for r in threads.rows(con, int(ref), days=None)} | {("email", ref)}
    if kind == "message" and ref.isdigit():
        m = con.execute("SELECT source_id, conversation_id FROM chat_messages WHERE item_id=?", (int(ref),)).fetchone()
        if m and m["conversation_id"]:
            return {("message", str(r[0])) for r in con.execute("SELECT item_id FROM chat_messages WHERE source_id=? AND conversation_id=?", tuple(m))}
    return {(kind, ref)}


def _all(con, exclude=None, until=None):
    """Every conversation with the user's turns and the last answer: {id, title, at, of: (kind, ref) or None, said: [(at, text)], answer}."""
    out = {}
    for r in con.execute("SELECT t.id, COALESCE(NULLIF(t.summary, ''), t.title) AS title, t.draft_of, u.role, u.text, u.created_at, u.ctx_json FROM chat_threads t "
                         "JOIN chat_turns u ON u.thread_id=t.id WHERE t.deleted_at IS NULL AND t.id != ? AND u.created_at <= ? ORDER BY u.id", (exclude or "", until or "9")):
        d = out.setdefault(r["id"], {"id": r["id"], "title": r["title"] or "", "at": "", "of": None, "said": [], "answer": ""})
        if (r["draft_of"] or "").startswith("reply:"):
            d["of"] = ("email", r["draft_of"][6:])
        if r["ctx_json"] and not d["of"]:
            try:
                c = json.loads(r["ctx_json"]) or {}
                d["of"] = (c.get("kind"), str(c.get("ref")))
            except ValueError:
                pass
        if r["role"] == "user":
            d["said"].append((r["created_at"], _clean(r["text"])))
            d["at"] = r["created_at"]
        else:
            d["answer"] = _clean(r["text"])
    return [d for d in out.values() if d["said"]]


def about(con, kind, ref, exclude=None, until=None, k=3):
    """The conversations on this thing, newest first."""
    same = _things(con, kind, ref)
    return sorted((d for d in _all(con, exclude, until) if d["of"] in same), key=lambda d: d["at"], reverse=True)[:k]


def matching(con, q, exclude=None, until=None, k=2):
    """The conversations the words of q are about, newest first among the best. A word most conversations use says nothing; one
    match on a common word is no match."""
    from .lookup import words_of
    phrases, ws = words_of(q)
    ws = list(dict.fromkeys(w.lower() for w in phrases + ws if len(w) > 2 and w.lower() != USER.first.lower()))
    if not ws:
        return []
    rows = _all(con, exclude, until)
    texts = [(d, " ".join([d["title"], *[t for _, t in d["said"]]]).lower(), d["answer"].lower()) for d in rows]
    weight = {}
    for w in ws:
        n = sum(1 for _, s, a in texts if w in s or w in a)
        weight[w] = 0.0 if not n else 1.0 / (1 + n / 6)
    got = []
    for d, s, a in texts:
        own, any_ = [w for w in ws if w in s], [w for w in ws if w in s or w in a]
        score = sum(weight[w] * (1.0 if w in own else 0.4) for w in any_)
        if own and len(any_) >= min(2, len(ws)) and score >= 0.35 * sum(weight.values()):
            got.append((score, d))
    best = max((x for x, _ in got), default=0)
    return sorted((d for x, d in got if x >= 0.6 * best), key=lambda d: d["at"], reverse=True)[:k]


def lines(d, said=4, answer=420):
    """One conversation in a few lines: what the user said, and what the last answer opened with."""
    words = [(a, t) for a, t in d["said"] if t and not QUICK.match(t)] or d["said"][:1]
    more = len(words) - said
    out = [f"[q-{d['id']}] Conversation with SleePO · {d['title'][:110]} · {_day(d['at'])}"]
    out += [f"   {USER.first} said: “{t[:360]}{'…' if len(t) > 360 else ''}”" for _, t in (words[:1] + words[-(said - 1):] if more > 0 else words)]
    if answer and d["answer"]:
        out.append(f"   SleePO's last answer: {d['answer'][:answer]}{'…' if len(d['answer']) > answer else ''}")
    return "\n".join(out)


def for_draft(con, item_id, until=None):
    """What the user said to SleePO about an email's thread, for the next reply in it: only their own words, never on a matter
    about people; "" when there is nothing."""
    from .action_context import SENSITIVE
    out, seen = [], set()
    for d in about(con, "email", item_id, until=until, k=4):
        if SENSITIVE.search(d["title"]):
            continue
        if d["of"] == ("email", str(item_id)):   # this very email: what was asked under its draft goes with the draft (assist/draft_chat.py)
            continue
        for at, t in d["said"]:
            if t and t.lower() not in seen and not QUICK.match(t) and not SENSITIVE.search(t):
                seen.add(t.lower())
                out.append((at, t))
    return "\n".join(f"- {_day(at)}: “{t[:420]}{'…' if len(t) > 420 else ''}”" for at, t in sorted(out)[-8:])
