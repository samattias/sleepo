"""What the assistant can do: Ask SleePO's tools, served to its Claude run by this process (24 Dec 2026).

Why: the assistant used to be a Claude session with a shell. Every lookup was a command (`assist.cli ask-search …`), so each
one started a Python process that read the search index again (4 seconds, gigabytes of memory), they ran one after the other,
and the run carried this folder's CLAUDE.md, written for whoever develops SleePO: 83,000 tokens before the question. Ten real
questions took 74 seconds and 17 steps on average. Now the run has no shell. It gets the tools below over MCP from the
process that started it: the lookups the reply writer uses (assist/lookup.py) on indexes already in memory, several at once,
and the few things it may make or ask for.

- Look: search, read, thread, person, company, calendar, files, tasks, bets, pipeline, sql, open_link, sharepoint, code, review.
  All read only: the database is opened read-only here, whatever a reader does.
- Make: make_file and copy_file, in the conversation's own workspace folder only (assist/chat_tools.py, assist/brand_docs.py).
- Ask: do_on_mac shows the user the steps and waits; nothing happens before they allow it (assist/desktop.py).
Nothing here sends, and nothing here changes SleePO: the assistant proposes that in its answer (```changes, assist/chat.py).
assist/guard.py lets the run call these names, Read, Write and Edit in its folder, and nothing else.

How it is served: one small HTTP listener on 127.0.0.1, on a free port, started with the first answer, in whichever process
answers (the server, a test, a script). It has its own threads, so a slow lookup never holds one of the app's. Each answer
opens a Run and gets a secret for a header; a call without a live secret is refused, and it ends with the answer. A call that
waits (do_on_mac, up to 25 minutes) or can take long answers as a stream that says it is alive every few seconds.
"""
import json
import logging
import os
import re
import secrets
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import db, lookup, profile
from .promptkit import USER

log = logging.getLogger("assist.toolbox")
NAME = "sleepo"            # the server's name: the model sees mcp__sleepo__search
READ = 24000               # characters one read gives the assistant
MOST = 60000               # characters any tool gives back
ALIVE = 8                  # seconds between signs of life on a call that takes long
LONGEST = 1900000          # ms a call may take: do_on_mac waits for the user (10 min) and then a download (15 min); without it Claude Code gives up after 5 silent minutes
SLOW = {"do_on_mac", "open_link", "sharepoint", "make_file", "code"}


# ------------------------------------------------------------------------------------------------ what the model is told
def _s(d, **k):
    return {"type": "string", "description": d, **k}


def _tool(name, about, props=None, need=(), act=False):
    return {"name": name, "description": about, "inputSchema": {"type": "object", "properties": props or {}, "required": list(need)},
            "annotations": {"title": name.replace("_", " "), "readOnlyHint": not act, "destructiveHint": False, "openWorldHint": False}}


KINDS = ["email", "chat", "meeting", "document", "attachment", "docs", "roadmap", "open item"]


def tools():
    """The tools as the model reads them (built on use: the user's name comes from the profile)."""
    me, his, co = USER.first, USER.his, USER.company
    return [
        _tool("search", f"Search everything SleePO holds: email, Teams and Slack, meetings (notes and what was said), files and attachments, {co}'s knowledge base "
              "and product docs, the roadmap, open items. Finds the words, and things said in other words; put an exact phrase in double quotes. Each result has a "
              f"reference, date, the passages that matched and its link. who narrows it to a person ({me} for what {me} wrote or said); who with no q gives the latest with them.",
              {"q": _s("what to look for: names, products, numbers, the words people would have used"), "who": _s("a person's name"),
               "kinds": {"type": "array", "items": {"type": "string", "enum": KINDS}, "description": "only these; docs = knowledge base and product docs"},
               "since": _s("YYYY-MM-DD"), "until": _s("YYYY-MM-DD")}),
        _tool("read", "One thing in full by its reference: e-123 email, c-123 message (with the chat around it), m-45 meeting (notes and transcript), ma-/ca-12 attachment, "
              "sp-/lf-/kb-12 document, task-57 task, l-7 open item, rm-PLT-077 roadmap entry, q-… an earlier conversation with you, a page's path (pd/docs/….md), a link of this app, or a file on this Mac "
              "by its path (~/Downloads/…; a folder lists what is in it). find gives the parts around those words: use it for workbooks, transcripts and long files.",
              {"ref": _s("the reference, link or path"), "find": _s("words to find in it"), "part": {"type": "integer", "description": "2 for the next stretch, and so on"}}, ["ref"]),
        _tool("thread", "A whole email thread, or the chat around a message, oldest first, each message in its own words.", {"ref": _s("e-123 or c-123")}, ["ref"]),
        _tool("person", f"Who someone is and how things stand with them: title, who they report to, address, what is open between them and {me}, next meetings, "
              f"what they last said, and SleePO's private notes. A first name or nickname is enough.", {"name": _s("the name")}, ["name"]),
        _tool("company", f"A company: what it is to {co}, its people, the {co} people involved, its Salesforce deals, the latest with it.", {"name": _s("the name or its initials")}, ["name"]),
        _tool("calendar", f"{me}'s calendar: 10 days back to 21 ahead unless you give dates. Each meeting with who is in it, {his} answer and its recording. free adds {his} free slots.",
              {"who": _s("only meetings with this person"), "q": _s("words in the title"), "since": _s("YYYY-MM-DD"), "until": _s("YYYY-MM-DD"), "free": {"type": "boolean"}}),
        _tool("files", "Files by name, by kind (excel, deck, word, pdf) and by who sent or owns them, newest first: this Mac, SharePoint and OneDrive, and what came with mail "
              "and messages. With nothing given, the newest files.", {"q": _s("words in the name, or the kind"), "who": _s("who sent or owns it"), "since": _s("YYYY-MM-DD")}),
        _tool("tasks", f"What {me} has to do. view: now (what needs {USER.him} now and today's meetings), next ({his} tasks, ranked), waiting (what others owe), "
              "open_items (replies owed, promises and waits found in mail, chat and meetings), suggested, done. id gives one task with its steps and drafts.",
              {"view": _s("which list", enum=["now", "next", "waiting", "open_items", "suggested", "done"]), "id": _s("task-57"), "who": _s("only what involves this person")}),
        _tool("bets", f"The initiatives {me} runs, by weight, with health and status, and the topics on {his} mind this week. name gives one in full.", {"name": _s("one initiative")}),
        _tool("pipeline", "Sales figures as the app shows them, in approximate USD. view: open (deals), won, lost, or retention (GRR, NRR, renewals due, next year's outlook).",
              {"view": _s("which", enum=["open", "won", "lost", "retention"]), "account": _s("a company"), "quarter": _s("Q1 2027"), "region": _s("NAM, EMEA…"),
               "kind": _s("which deals", enum=["New business", "Renewal", "Services"]), "limit": {"type": "integer"}}),
        _tool("sql", "One read-only SELECT on SleePO's SQLite database, for counts and lists the other tools do not give. Main tables: items (id, source_id, kind, ts, from_name, "
              "subject, text, thread, payload JSON), mail_messages (item_id, folder, from_name, from_address, to_json, cc_json, subject, received_at, sent_at, body_text), "
              "chat_messages (item_id, source_id, conversation_name, author, sent_at, body_text), meetings (id, title, starts_at, attendees JSON), people (id, name, title, manager_id), "
              "people_aliases (alias, person_id: their addresses), orgs, tasks (parent_id NULL = a task, else a step; owner NULL = the user), loops (open items), initiatives, "
              "documents, llm_calls. Salesforce deals are items with source_id 'salesforce'. Times are UTC. Leave out meetings with status 'personal'.", {"query": _s("SELECT …")}, ["query"]),
        _tool("open_link", f"What is behind a link: a Claude artifact or doc, an email, a Teams message, a SharePoint file SleePO holds, a web page or file (HTML, PDF, Office). It opens "
              f"links that are in SleePO's material or that {me} typed here, exactly as written there; it refuses links that act when opened. Try it before saying a link cannot be opened.",
              {"link": _s("the link")}, ["link"]),
        _tool("sharepoint", f"Search {co}'s SharePoint and OneDrive now, for a file SleePO does not hold or a link to download (about 10 seconds). folder lists a folder by name and every file in it, "
              "videos included.", {"words": _s("words in the document"), "type": _s("pptx, docx, xlsx, pdf"), "author": _s("a name"), "folder": _s("a folder's name: lists it")}),
        _tool("code", f"{co}'s source code, from the clones on this Mac. The last place to look: only when the knowledge base and product docs do not say how the product behaves, or {me} asks. "
              "do: repos (what is here, and how current), search (a regex), files (by path), ls (a folder), read (a file).",
              {"do": _s("which", enum=["repos", "search", "files", "ls", "read"]), "q": _s("the regex, or words in the path"), "repo": _s("the clone's name"),
               "path": _s("search: only paths like this; ls and read: the folder or file"), "lines": _s("read: 120-260")}, ["do"]),
        _tool("review", f"SleePO's review of a file someone shared with {me} in Teams or Slack: each comment, the edits kept, the reply guidance and the file's text by slide.",
              {"id": _s("ca-1060")}, ["id"]),
        _tool("copy_file", "Copy a file of this Mac into this conversation's folder, to work on the copy.", {"path": _s("~/Downloads/…")}, ["path"], act=True),
        _tool("make_file", f"Make a finished Word document, PowerPoint deck or Excel workbook in {co}'s look, in this conversation's folder: you give the content, SleePO styles it. "
              "content is the whole source: Markdown for docx and pptx, CSV or a JSON spec for xlsx. Leave content out to build again from the source after you edited it (Edit).",
              {"format": _s("which", enum=["docx", "pptx", "xlsx"]), "name": _s("the file's name, no extension"), "content": _s("the source"),
               "plain": {"type": "boolean", "description": "leave the brand out; only when asked"}}, ["format", "name"], act=True),
        _tool("do_on_mac", f"Do things on {me}'s Mac, each step allowed by {USER.him} first: the app shows the steps, this waits for the answer and says what was done. steps, in order: "
              '{"do":"folder","path"}, {"do":"copy","from":[…],"to":folder}, {"do":"move","from":[…],"to":folder}, {"do":"rename","path","name"}, {"do":"trash","path":[…]}, '
              '{"do":"download","url":a SharePoint or OneDrive file\'s own link,"to":folder,"name"}, {"do":"open","path": a file, folder or https link}, {"do":"show","path"}. Full paths.',
              {"why": _s("one line: what this is for"), "steps": {"type": "array", "items": {"type": "object"}}}, ["why", "steps"], act=True),
    ]


NAMES = ("search", "read", "thread", "person", "company", "calendar", "files", "tasks", "bets", "pipeline", "sql", "open_link", "sharepoint", "code", "review",
         "copy_file", "make_file", "do_on_mac")
FULL = tuple(f"mcp__{NAME}__{n}" for n in NAMES)


# ------------------------------------------------------------------------------------------------ one answer's use of them
class Run:
    """The tools of one answer: whose conversation it is, where it may write, and what it has been shown."""

    def __init__(self, workspace=None, thread=None, run=None):
        self.key = secrets.token_urlsafe(24)
        self.workspace, self.thread, self.run = str(workspace) if workspace else None, thread, run or ""
        self.shown, self.trail, self.whole, self.hide = {}, [], {}, None
        self.closed = False

    def config(self):
        """--mcp-config: where this run finds its tools."""
        return json.dumps({"mcpServers": {NAME: {"type": "http", "url": f"http://127.0.0.1:{_serve()}/", "headers": {"X-SleePO-Run": self.key}, "timeout": LONGEST}}})

    def desk(self, con):
        d = lookup.Desk(con, private=True, own=True, size=READ)
        d.shown, d.trail, d.whole, d._hide, d.here = self.shown, self.trail, self.whole, self.hide, self.thread
        return d

    def close(self):
        self.closed = True
        with _LOCK:
            _RUNS.pop(self.key, None)


_RUNS, _LOCK, _SERVER = {}, threading.Lock(), None


def open_run(workspace=None, thread=None, run=None):
    r = Run(workspace, thread, run)
    with _LOCK:
        _RUNS[r.key] = r
    return r


# ------------------------------------------------------------------------------------------------ doing one call
def call(run, name, a):
    """One tool call's text. A problem comes back as a sentence the model can act on."""
    fn = DO.get(name)
    if not fn:
        return f"There is no tool {name}."
    a = {k: v for k, v in (a or {}).items() if v not in (None, "", [])}
    from . import chat_tools, mcp_server
    con = mcp_server._connect()   # read-only, whatever the reader does
    chat_tools.HERE.workspace = run.workspace
    try:
        desk = run.desk(con)
        out = fn(run, desk, a)
        run.hide = desk._hide
    except Exception as e:
        log.warning("tool %s failed", name, exc_info=True)
        return f"That did not work ({type(e).__name__}: {str(e)[:200]}). Try another way."
    finally:
        chat_tools.HERE.workspace = None
        con.close()
    return _say(str(out or "Nothing found."))[:MOST]


def _say(text):
    """The readers' own hints name the commands of the terminal: say the tool instead."""
    for a, b in (("ask-sharepoint", "sharepoint"), ("ask-search", "search"), ("ask-read", "read"), ("ask-file", "read"), ("ask-open", "open_link"), ("ask-do", "do_on_mac"),
                 ("ask-code ", "code: "), ("ask-review", "review"), ("ask-copy", "copy_file"), ("ask-make", "make_file"), ("ask-sql", "sql")):
        text = text.replace(a, b)
    return text


def _look(do):
    return lambda run, desk, a: desk.run({**a, "do": do})


APP = re.compile(r"^(?:https?://(?:localhost|127\.0\.0\.1)(?::\d+)?/?)?#?(/[a-z].*)$")


def _ref(s, con):
    """(kind, reference) for what the model asks to read: a link of the app, a path on this Mac, or a reference as it is."""
    s = re.sub(r"^\[|\]$", "", (s or "").strip().strip("\"'"))
    s = re.sub(r"^doc:", "", s)
    m = APP.match(s)
    route = m.group(1) if m else ""
    path, _, q = route.partition("?")
    seg = [x for x in path.split("/") if x]
    if not seg or seg[0] not in ROUTES:
        return ("file", s) if s.startswith(("~", "/")) else ("memory", s) if re.match(r"(memory|briefs|drafts)/", s) else ("ref", s)
    arg = dict(urllib.parse.parse_qsl(q))
    last = urllib.parse.unquote("/".join(seg[1:])) or arg.get("open") or arg.get("item") or ""
    if seg[0] in ("inbox", "mail", "messages", "loops", "documents", "prep"):
        last = arg.get("open") or last
    pre = {"loops": "l-", "roadmap": "rm-", "tasks": "task-", "companies": "o-", "initiatives": "bet:", "topics": "topic:"}.get(seg[0], "")
    if seg[0] == "explore":
        last = last.partition("/")[2]
    if seg[0] == "meetings" and re.fullmatch(r"\d+", last):
        last = "m-" + last
    if seg[0] == "meetings" and not re.fullmatch(r"m-\d+", last):   # a calendar event, by its own id
        r = con.execute("SELECT id FROM items WHERE kind='event' AND external_id=?", (last,)).fetchone()
        last = f"ev-{r[0]}" if r else last
    return "ref", last if not last or last.startswith(pre) else pre + last


ROUTES = {"inbox", "mail", "messages", "meetings", "people", "companies", "initiatives", "topics", "tasks", "documents", "roadmap", "explore", "loops", "prep"}


def _read(run, desk, a):
    kind, ref = _ref(str(a.get("ref") or ""), desk.con)
    if kind == "file":
        return _file(desk, ref, a)
    if kind == "memory":
        return _page(desk, ref, a)
    if re.fullmatch(r"task-\d+", ref):
        return _tasks(run, desk, {"id": ref})
    if re.fullmatch(r"o-\d+", ref):
        r = desk.con.execute("SELECT name FROM orgs WHERE id=?", (int(ref[2:]),)).fetchone()
        return desk.company(r[0]) if r else f"No company {ref}."
    if ref.startswith("bet:") or re.fullmatch(r"i-\d+", ref):
        return _bets(run, desk, {"name": ref.replace("bet:", "")})
    if ref.startswith("topic:"):
        from . import initiative_work
        r = desk.con.execute("SELECT id FROM topics WHERE id=?", (ref[6:],)).fetchone()
        return initiative_work.topic_pack(desk.con, r[0])[0][:READ] if r else "No such topic."
    return desk.run({"do": "read", "ref": ref, "find": a.get("find"), "part": a.get("part")})


def _slice(text, a, name):
    """The part of a long text that was asked for: around the words to find, or the next stretch."""
    find, part = str(a.get("find") or ""), max(1, int(a.get("part") or 1))
    if find:
        got = lookup.table_rows(text, find, READ) or lookup.windows(text, find, READ)
        return got or f"(“{find}” is not in it. It has {len(text):,} characters and starts:)\n" + lookup.clip(text, 1500)
    s = (part - 1) * READ
    more = f"\n(characters {s + 1:,} to {min(len(text), s + READ):,} of {len(text):,}; use find for the words you need, or part {part + 1})" if len(text) > s + READ else ""
    return (text[s:s + READ] or f"(that is all of {name})") + more


def _file(desk, path, a):
    from . import chat_tools
    text = chat_tools.ask_file(path)
    p = Path(path).expanduser()
    desk.trail.append({"do": "read", "text": f"Read {p.name}"})
    if not p.is_file():
        return text
    desk._show(path, "document", p.name, "", "", "", text)
    return _slice(text, a, p.name)


def _page(desk, rel, a):
    """A page of SleePO's own memory, or a brief or draft it wrote (files of the user's own data folder)."""
    p = (db.ASSIST / rel).resolve()
    if not any(p == r or r in p.parents for r in ((db.ASSIST / d).resolve() for d in ("memory", "briefs", "drafts"))) or p.suffix != ".md" and not p.is_dir():
        return "Only pages under memory/, briefs/ and drafts/ are read this way."
    if p.is_dir():
        return "\n".join(sorted(x.relative_to(p).as_posix() for x in p.rglob("*.md"))[:300])
    if not p.exists():
        return f"There is no page {rel}."
    desk.trail.append({"do": "read", "text": f"Read {p.stem.replace('-', ' ')}"})
    return _slice(p.read_text(errors="ignore"), a, p.name)


def _tasks(run, desk, a):
    from . import mcp_server, tasks
    con, who = desk.con, str(a.get("who") or "")
    ref = lambda t: f"task-{t['id']}"
    if a.get("id"):
        n = re.sub(r"\D", "", str(a["id"]))
        out = mcp_server.t_tasks({"id": n})
        return re.sub(r"\bt-(\d+)", r"task-\1", out) + f"\nLink: #/tasks?open={n}"
    view = str(a.get("view") or "now")
    if view == "open_items":
        return mcp_server.t_open_items({"person": who, "limit": 60})
    if view == "now":
        return _now(run, desk)
    td = tasks.listing(con, closed_days=30, write=False)
    live = [t for t in td["tasks"] if t["status"] in ("open", "snoozed")]
    rows = {"suggested": td["suggestions"], "done": [t for t in td["tasks"] if t["status"] in ("done", "dropped")], "waiting": [t for t in live if t["waiting"]]}.get(view, live)
    if who:
        _, names = desk._named(who)
        keys = names | {who.lower()}
        rows = [t for t in rows if any(k in json.dumps([t["title"], t.get("owner"), [(s["title"], s.get("owner")) for s in t.get("subtasks") or []]], ensure_ascii=False).lower() for k in keys)]
    head = f"{USER.first}'s tasks ({view}{', with ' + who if who else ''}): {len(rows)}. One in full: tasks with id. A task opens at #/tasks?open=<number>."
    return "\n".join([head] + [f"{i}. {tasks.line(t, ref(t))}" for i, t in enumerate(rows[:60], 1)])


def _now(run, desk):
    """What needs the user now: the first page's short list, the meetings still to come today, and how much there is behind it."""
    from datetime import datetime
    from . import actions_view, mcp_server, prep
    con = desk.con
    a = actions_view.build(con)
    now = datetime.now(profile.HERE)
    evs = [e for e in prep.upcoming(con, 1) if mcp_server._dt(e["start"]).astimezone(profile.HERE).date() == now.date()]
    L = [now.strftime("%A %d %B %Y, %H:%M"), "", f"Meetings still to come today ({len(evs)}):" if evs else "No more meetings today."]
    L += [mcp_server._event_line(e) for e in evs]
    L += ["", "What needs you now, most important first (the Actions page):" if a["top"] else "Nothing needs you right now (the Actions page is empty)."]
    for r in a["top"]:
        L.append(f"- {r['title']}" + (f" · {r['who']}" if r.get("who") else "") + (f" · {', '.join(r['tags'])}" if r.get("tags") else "") + (f" · #{r['open']}" if r.get("open") else "")
                 + (f"\n  {lookup.clip(lookup.flat(r['line']), 260)}" if r.get("line") else ""))
    c = {**a["reactive"], **a["proactive"]}
    L += ["", "Behind it: " + ", ".join(f"{len(v)} {n}" for k, n in (("emails", "emails that need a response"), ("messages", "messages"), ("followups", "follow-ups from meetings"),
                                                                      ("promises", "promises"), ("send", "recommended emails"), ("next", "suggested next steps")) for v in [c.get(k) or []] if v) + "."]
    for r in a["reactive"]["emails"][:12]:
        L.append(f"- needs a response: {r['title']} · {r['who']} · {lookup._day(r['ts'])}" + (" · draft ready" if r.get("ready") else "") + f" · #{r['open']}")
    return "\n".join(L)


def _bets(run, desk, a):
    from . import mcp_server, topics
    if a.get("name"):
        return mcp_server.t_initiatives({"name": str(a["name"])})
    out = [mcp_server.t_initiatives({}).replace("detail: initiatives with name", "one in full: bets with name; a page is #/initiatives/<slug>")]
    try:
        got = topics.listing(desk.con)["topics"][:12]
    except Exception:
        got = []
    if got:
        out += ["", f"On {USER.first}'s mind these days (Top of mind):"]
        out += [f"- {t['title']}" + (f" · {t.get('initiative') or t.get('area_name') or ''}" if t.get("initiative") or t.get("area_name") else "") + f" · #/topics/{t['id']}\n  {lookup.clip(lookup.flat(t.get('summary')), 300)}"
                + (f" On {USER.first}: {lookup.clip(lookup.flat(t['ask']), 160)}" if t.get("ask") else "") for t in got]
    return "\n".join(out)


def _pipeline(run, desk, a):
    from . import mcp_server
    view = str(a.get("view") or "open")
    if view == "retention":
        return _retention(desk.con, a)
    return mcp_server.t_pipeline({"status": view, **{k: str(a[k]) for k in ("account", "quarter", "region", "kind") if a.get(k)}, "limit": a.get("limit") or 25}) + "\nThe page: #/pipeline"


def _retention(con, a):
    from . import renewals
    d = renewals.summary(con)
    usd = lambda v: f"${(v or 0) / 1000:,.0f}K"
    pct = lambda v: "n/a" if v is None else f"{v:.1%}"
    acct, region, qtr = (str(a.get(k) or "").strip().lower() for k in ("account", "region", "quarter"))
    L = [f"Retention from Salesforce renewals, approximate USD, pulled {d['pulled']}; closed since {d['since']}. The page: #/retention",
         f"Contracts today: {usd(d['base_now']['arr'])} ARR, {d['base_now']['contracts']} contracts, {d['base_now']['accounts']} accounts.",
         f"“Adjusted” treats a lost renewal replaced by a deal at the same account within {d['repaper_days']} days as a likely re-paper."]
    for basis in ("recorded", "adjusted"):
        b = d["bases"][basis]
        x, co, n = b["actual"], b["company"], b["next_year"]
        L += ["", f"{basis.capitalize()} basis:",
              f"- {d['year']} renewals so far: {x['won']} won, {x['lost']} lost of {x['n']} ({usd(x['prior'])} up for renewal): GRR {pct(x['grr'])}, NRR {pct(x['nrr'])}, renewal rate {pct(x['renewal_rate'])}, logo retention {pct(x.get('logo_retention'))}",
              f"- whole company, from {usd(co['base_start'])} on 1 January: GRR {pct(co['grr'])}, NRR {pct(co['nrr'])}; full-year outlook GRR {pct(co['fy']['grr'])}, NRR {pct(co['fy']['nrr'])}",
              f"- {n['year']} outlook: {n['n']} renewals worth {usd(n['prior'])}, company GRR {pct(n['company_grr'])}, NRR {pct(n['company_nrr'])}"]
        if basis == "adjusted":
            for key in ("by_region", "by_quarter", "by_band"):
                L.append(f"- {key.replace('_', ' ')}: " + "; ".join(f"{r['key']} GRR {pct(r['grr'])} NRR {pct(r['nrr'])} ({r['won']}/{r['n']} won, {usd(r['prior'])})" for r in x[key]))
    keep = lambda r: (not acct or acct in r["account"].lower()) and (not region or region == r["region"].lower()) and (not qtr or qtr == (r["quarter"] or "").lower())
    lim = min(100, int(a.get("limit") or 15))
    up = [r for r in d["upcoming"] if keep(r)]
    lost = sorted((r for r in d["closed"] if r["outcome"] == "lost" and keep(r)), key=lambda r: -r["prior_usd"])
    L += ["", f"Renewals to come{' (' + ', '.join(x for x in (acct, region, qtr) if x) + ')' if acct or region or qtr else ''}: {len(up)}, the largest {min(lim, len(up))}:"]
    L += [f"- {r['account']} · {r['region']} · closes {r['close_date']}{' (overdue)' if r['overdue'] else ''} · {usd(r['prior_usd'])} now, {usd(r['value_usd'])} quoted · {r['stage']}" for r in up[:lim]]
    L += ["", f"Lost this year: {len(lost)}, the largest {min(lim, len(lost))}:"]
    L += [f"- {r['account']} · {r['region']} · {r['close_date']} · {usd(r['prior_usd'])}" + (" · replaced by another deal (likely a re-paper)" if r.get("replaced_by") else "") for r in lost[:lim]]
    return "\n".join(L)


def _sql(run, desk, a):
    from . import chat
    return chat.ask_sql(str(a.get("query") or ""))


def _open_link(run, desk, a):
    from . import open_link
    raw = str(a.get("link") or "")
    if _ref(raw, desk.con)[0] == "ref" and APP.match(raw.strip()):
        return _read(run, desk, {"ref": raw})
    return open_link.open_link(raw)


def _sharepoint(run, desk, a):
    from . import sp_index
    if a.get("folder") and not a.get("words"):
        return sp_index.folder_lookup(str(a["folder"]))
    return sp_index.lookup(str(a.get("words") or ""), fileType=str(a.get("type") or "").lstrip("."), author=a.get("author"), folderName=a.get("folder"))


def _code(run, desk, a):
    from . import codebase
    do, q, repo, path = (str(a.get(k) or "") for k in ("do", "q", "repo", "path"))
    argv = {"repos": ["repos"], "search": ["search", q, *(["--repo", repo] if repo else []), *(["--path", path] if path else [])], "files": ["files", q or path, *(["--repo", repo] if repo else [])],
            "ls": ["ls", repo, path], "read": ["read", repo, path, str(a.get("lines") or "1-400")]}.get(do)
    return codebase.ask(argv) if argv else "do is one of repos, search, files, ls, read."


def _review(run, desk, a):
    from . import file_review
    n = re.sub(r"\D", "", str(a.get("id") or ""))
    return file_review.as_text(desk.con, int(n)) if n else "Give the attachment's reference, such as ca-1060."


def _copy(run, desk, a):
    from . import chat_tools
    return chat_tools.ask_copy(str(a.get("path") or ""))


def _make(run, desk, a):
    """Write the source and build the file from it in one step; without content, build again from the source as it now is."""
    from . import chat_tools
    from .claude_open import _safe
    ws, fmt = chat_tools.workspace(), str(a.get("format") or "").lower().lstrip(".")
    if not ws:
        return "This conversation has no folder to write in."
    name = _safe(re.sub(r"\.(docx|pptx|xlsx|md|csv|json)$", "", str(a.get("name") or "Document").strip(), flags=re.I)).strip(". ") or "Document"
    text = a.get("content")
    if text is not None:
        text = text if isinstance(text, str) else json.dumps(text, ensure_ascii=False, indent=1)
        ext = "md" if fmt != "xlsx" else "json" if text.lstrip().startswith(("{", "[")) else "csv"
        for old in ("md", "json", "csv"):   # one source per file: a workbook that went from CSV to JSON keeps no stale source
            if fmt == "xlsx" and old != "md" and old != ext:
                (ws / f"{name}.{old}").unlink(missing_ok=True)
        (ws / f"{name}.{ext}").write_text(text)
    src = next((ws / f"{name}.{e}" for e in (("json", "csv", "tsv") if fmt == "xlsx" else ("md", "html", "txt")) if (ws / f"{name}.{e}").exists()), None)
    if not src:
        return f"There is no source for “{name}” yet: give its content."
    return chat_tools.ask_make(str(src), fmt, plain=bool(a.get("plain"))) + f" Its source is {src.name}: to revise, Read and Edit it, then call make_file again without content."


def _mac(run, desk, a):
    from . import desktop
    plan = {"why": str(a.get("why") or ""), "steps": a.get("steps") or []}
    if isinstance(plan["steps"], str):
        plan["steps"] = json.loads(plan["steps"])
    return desktop.ask(json.dumps(plan, ensure_ascii=False), env={"ASSIST_CHAT_THREAD": run.thread, "ASSIST_CHAT_RUN": run.run})[0]


DO = {"search": _look("search"), "read": _read, "thread": lambda run, desk, a: desk.thread(_ref(str(a.get("ref") or ""), desk.con)[1]), "person": _look("person"), "company": _look("company"),
      "calendar": _look("calendar"), "files": _look("files"), "tasks": _tasks, "bets": _bets, "pipeline": _pipeline, "sql": _sql, "open_link": _open_link,
      "sharepoint": _sharepoint, "code": _code, "review": _review, "copy_file": _copy, "make_file": _make, "do_on_mac": _mac}


# ------------------------------------------------------------------------------------------------ what the user sees while it works
def _q(s, n=60):
    s = lookup.flat(str(s or ""))
    return f"“{s[:n].rstrip()}{'…' if len(s) > n else ''}”"


def _title(run, ref):
    """What a reference is called, for a step: from what was shown already, else from the database."""
    from . import mcp_server
    if ref in run.shown:
        return run.shown[ref]["title"]
    con = mcp_server._connect()
    try:
        d = lookup.Desk(con, private=True, own=True)
        if re.fullmatch(r"\d+", ref):
            r = con.execute("SELECT id, kind FROM items WHERE id=?", (int(ref),)).fetchone()
            ref = (d.ref_of(r) if r else None) or ref
        if re.fullmatch(r"p-\d+", ref):
            r = con.execute("SELECT name FROM people WHERE id=?", (int(ref[2:]),)).fetchone()
            return r[0] if r else ""
        if re.fullmatch(r"task-\d+", ref):
            r = con.execute("SELECT title FROM tasks WHERE id=?", (int(ref[5:]),)).fetchone()
            return r[0] if r else ""
        return (d._content(ref, brief=True) or {}).get("title") or ""
    except Exception:
        return ""
    finally:
        con.close()


def _words(rx):
    """A code search's pattern as words: "(?i)[Tt]okens?_?per_?credit|rate card" is "tokens per credit, rate card"."""
    out = []
    for part in re.split(r"\|", re.sub(r"\(\?[a-zA-Z:]+\)?", "", str(rx or ""))):
        t = re.sub(r"\[(\w)\w\]", r"\1", part)
        t = re.sub(r"\\[bBsSdDwW][*+?]?|\.[*+]|\[[^\]]*\][*+?]?|_\??|[\\^$()*+?{}\"]", " ", t)
        t = " ".join(t.split()).lower()
        if len(t) > 2 and t not in out:
            out.append(t)
    return ", ".join(out[:3]) or "a pattern"


def label(run, name, a):
    """One step in the user's words, shown while it runs."""
    a = {k: v for k, v in (a or {}).items() if v not in (None, "", [])}
    who = f" with {a['who']}" if a.get("who") else ""
    if name == "search":
        kinds = a.get("kinds") if isinstance(a.get("kinds"), list) else []
        where = f" in {' and '.join(WHERE.get(k, k) for k in kinds[:2])}" if kinds else ""
        return f"Searching{where} for {_q(a['q'])}{who}" if a.get("q") else f"Looking at the latest{who}"
    if name in ("read", "thread"):
        kind, ref = "ref", str(a.get("ref") or "")
        try:
            from . import mcp_server
            con = mcp_server._connect()
            try:
                kind, ref = _ref(ref, con)
            finally:
                con.close()
        except Exception:
            pass
        what = os.path.basename(ref.rstrip("/")) if kind != "ref" else re.sub(r"^Transcript · ", "", _title(run, ref))
        verb = "Reading the whole thread" if name == "thread" else "Reading"
        return f"{verb} {_q(what, 70)}" + (f" for {_q(a['find'], 40)}" if a.get("find") else "") if what else verb + ("" if name == "thread" else " it in full")
    if name in ("person", "company"):
        return f"Looking up {a.get('name') or 'someone'}"
    if name == "calendar":
        return "Checking your calendar" + (who or (f" for {_q(a['q'], 40)}" if a.get("q") else ""))
    if name == "files":
        return f"Looking for files{' named ' + _q(a['q'], 40) if a.get('q') else ''}{' from ' + str(a['who']) if a.get('who') else ''}"
    if name == "tasks":
        return {"now": "Checking what needs you now", "waiting": "Checking what others owe you", "open_items": "Checking what is open"}.get(a.get("view") or "now", "Checking your tasks") + who
    if name == "bets":
        return f"Reading where {a['name']} stands" if a.get("name") else "Looking at your initiatives"
    if name == "pipeline":
        return "Checking retention" if a.get("view") == "retention" else "Checking the pipeline" + (f" for {a['account']}" if a.get("account") else "")
    if name == "sql":
        return "Counting in the database"
    if name == "open_link":
        m = re.search(r"https?://([^/\s\"']+)", str(a.get("link") or ""))
        return "Opening the Claude artifact" if m and m.group(1).endswith("claude.ai") else f"Opening a link: {m.group(1)}" if m else "Opening the link"
    if name == "sharepoint":
        return f"Searching SharePoint for {_q(a.get('words') or a.get('folder') or a.get('author') or 'files')}"
    if name == "code":
        return f"Searching the code for {_q(_words(a.get('q')))}" if a.get("do") == "search" else f"Reading code: {os.path.basename(str(a.get('path') or '')) or 'a file'}" if a.get("do") == "read" else "Looking through the code"
    return {"review": "Reading the file's review", "copy_file": f"Copying {os.path.basename(str(a.get('path') or '')) or 'a file'} into its folder", "do_on_mac": "Asking you to allow steps on your Mac",
            "make_file": {"xlsx": "Making an Excel workbook", "pptx": "Making a PowerPoint deck"}.get(a.get("format"), "Making a Word document") + (f": {a['name']}" if a.get("name") else "")}.get(name, f"Using {name}")


WHERE = {"email": "email", "chat": "Teams and Slack", "meeting": "meetings", "document": "documents", "attachment": "attachments", "docs": "the docs", "roadmap": "the roadmap", "open item": "open items"}


# ------------------------------------------------------------------------------------------------ serving them (MCP over HTTP)
PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")


def handle(run, msg):
    """One JSON-RPC message's answer, or None for a notification."""
    if not isinstance(msg, dict) or "method" not in msg:
        return None
    mid, method, p = msg.get("id"), msg["method"], msg.get("params") or {}
    if mid is None:
        return None
    ok = lambda r: {"jsonrpc": "2.0", "id": mid, "result": r}
    if method == "initialize":
        v = p.get("protocolVersion")
        return ok({"protocolVersion": v if v in PROTOCOLS else PROTOCOLS[0], "capabilities": {"tools": {}}, "serverInfo": {"name": NAME, "version": "1"}})
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": tools()})
    if method == "tools/call":
        t0 = time.time()
        text = call(run, str(p.get("name") or ""), p.get("arguments"))
        log.info("tool %s %.2fs %d chars", p.get("name"), time.time() - t0, len(text))
        return ok({"content": [{"type": "text", "text": text}], "isError": text.startswith("That did not work (")})
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"No method {method}"}}


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 3600

    def log_message(self, *a):
        pass

    def _send(self, code, body=b"", kind="application/json"):
        self.send_response(code)
        if body:
            self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self):
        self._send(405)

    do_DELETE = do_OPTIONS = do_PUT = do_GET

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        raw = self.rfile.read(min(n, 4_000_000))   # read in any case, so the connection stays in step
        with _LOCK:
            run = _RUNS.get(self.headers.get("X-SleePO-Run") or "")
        if not run:
            return self._send(403)
        try:
            msg = json.loads(raw)
        except ValueError:
            return self._send(400)
        many = msg if isinstance(msg, list) else [msg]
        if any(isinstance(m, dict) and m.get("method") == "tools/call" and (m.get("params") or {}).get("name") in SLOW for m in many):
            return self._stream(run, many)
        out = [r for r in (handle(run, m) for m in many) if r is not None]
        if not out:
            return self._send(202)
        self._send(200, json.dumps(out if isinstance(msg, list) else out[0], ensure_ascii=False).encode())

    def _stream(self, run, many):
        """A call that can take long: the answer as an event stream, so that the wait never looks like a dead connection."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.close_connection = True
        self.end_headers()
        done, out = threading.Event(), []

        def work():
            try:
                out.extend(r for r in (handle(run, m) for m in many) if r is not None)
            finally:
                done.set()
        threading.Thread(target=work, daemon=True).start()
        token = next((t for t in (((m.get("params") or {}).get("_meta") or {}).get("progressToken") for m in many if isinstance(m, dict)) if t is not None), None)
        n = 0
        try:
            while not done.wait(ALIVE):
                n += 1
                self.wfile.write(b": working\n\n" if token is None else b"event: message\ndata: " + json.dumps(
                    {"jsonrpc": "2.0", "method": "notifications/progress", "params": {"progressToken": token, "progress": n}}).encode() + b"\n\n")
                self.wfile.flush()
            for r in out:
                self.wfile.write(b"event: message\ndata: " + json.dumps(r, ensure_ascii=False).encode() + b"\n\n")
            self.wfile.flush()
        except OSError:   # the answer was stopped
            pass


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):   # a connection the run dropped is not news
        pass


def _serve():
    """The listener's port; started on first use."""
    global _SERVER
    with _LOCK:
        if _SERVER is None:
            _SERVER = _Server(("127.0.0.1", 0), _Handler)
            threading.Thread(target=_SERVER.serve_forever, name="toolbox", daemon=True).start()
        return _SERVER.server_address[1]


_WARMED = False


def warm():
    """Load the search index and the small model in the background, once, so the first lookup of the day is as quick as the rest:
    called when the assistant opens (routes/chat.py), while the question is being typed."""
    global _WARMED
    if _WARMED:
        return
    _WARMED = True

    def go():
        try:
            from . import mcp_server, retrieve
            _serve()
            con = mcp_server._connect()
            try:
                retrieve.records(con, "warm up", k=1)
            finally:
                con.close()
        except Exception:
            log.info("the search index could not be loaded ahead", exc_info=True)
    threading.Thread(target=go, name="toolbox-warm", daemon=True).start()
