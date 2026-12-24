"""Builds SleePO's live demo (24 Dec 2026): the real app in the visitor's browser, on an invented company.

  python scripts/demo/build.py --write        let SleePO do its own work on company.py once (about 150 Claude runs, $13,
                                              signed in as whoever builds it) and keep what it wrote in state.json;
                                              --folder DIR goes on where a build that stopped left off
  python scripts/demo/build.py --out FOLDER   put state.json into a new SleePO, record what its pages show and write the demo
                                              there: the built front end, page.js and data.json (no model, under a minute)

Why this way: the demo is the product itself, not a copy of it. Its pages are the app's own build, its words are SleePO's own work
on the invented mail, meetings and files, and a page that changes changes here with the next release.

Sealed: everything runs in a temporary folder with its own home, database, data folder and company file, set before the app is
imported, so nothing of this Mac's SleePO is read or written. Only Claude runs with the real home folder, where its sign-in is.
"""
import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent.parent
sys.path[:0] = [str(APP), str(HERE)]
import clock      # noqa: E402
import company    # noqa: E402

STATE = HERE / "state.json"
REAL_TIME, REAL_HOME = time.time, os.path.expanduser("~")
WARM_UP = timedelta(minutes=4)   # the writing starts this long before the moment the demo shows, at a tenth of real speed
# not kept: indexes (built again), what only a server that runs needs, and what a run leaves behind
SKIP = re.compile(r"^(sqlite_|search_|passages|llm_calls|schema_|usage)|_fts(_|$)")
# while it writes, SleePO's own page says this, so every run knows it: Claude Code adds a date, an address and folders by itself
NOTE = ("- **It is {today}, and {me} is the only person it works for.** Claude Code adds lines of its own about the computer it runs on (another date, "
        "an email address, a user name, folders). They belong to nobody here: never use them and never mention them.\n")


def seal(tmp, at, speed, claude=False):
    """This process becomes a new Mac at the invented company, before anything of the app is imported."""
    home, db_dir = tmp / "home", tmp / "home" / "Library" / "Application Support" / "Assist"
    data = home / "SleePO"
    for d in (db_dir, data, home / ".assist", home / "Downloads", tmp / "site"):
        d.mkdir(parents=True, exist_ok=True)
    venv = Path(REAL_HOME) / ".assist" / "venv"
    if venv.exists() and not (home / ".assist" / "venv").exists():
        (home / ".assist" / "venv").symlink_to(venv)   # the app starts its own steps with this Python
    (tmp / "site" / "sitecustomize.py").write_text(f"import sys\nsys.path.insert(0, {str(HERE)!r})\nimport clock\nclock.from_env()\n")
    os.environ.update({"HOME": str(home), "ASSIST_HOME": str(data), "ASSIST_DB": str(db_dir / "assist.db"), "ASSIST_ORG_PACK": str(data / "org" / "pack.json"),
                       "ASSIST_KEYCHAIN_ACCOUNT": "sleepo-demo-build", "ASSIST_RELOAD_TRIGGER": str(tmp / "reload"), "TZ": "Europe/London",
                       "PYTHONPATH": f"{tmp / 'site'}:{APP}", "DEMO_AT": str(at.timestamp()), "DEMO_SPEED": str(speed), "DEMO_BEGAN": str(REAL_TIME())})
    for k in ("ASSIST_DEMO", "ASSIST_PORT", "ASSIST_CAPTURE"):
        os.environ.pop(k, None)
    time.tzset()
    clock.install(at, speed)
    if claude:
        os.environ["DEMO_REAL_HOME"] = REAL_HOME
        clock.claude_at_home()
    shutil.copytree(APP / "templates" / "data", data, dirs_exist_ok=True)
    company.write_files(data, home / "Granola Export")
    then = (company.NOW - timedelta(days=4)).timestamp()   # pages show when a file changed
    for f in data.rglob("*"):
        os.utime(f, (then, then))
    return data


def alone():
    """While the pages are recorded, no program runs and nothing is reached: what they show is the invented company's alone, the
    same whoever's Mac builds it (24 Dec 2026: the Agents page showed a Claude run of the builder's own SleePO). Returns the
    list of what was asked for."""
    import io
    import socket
    import subprocess
    asked = []

    class Nothing:
        """A program that ended at once, with nothing to say."""

        def __init__(self, args, *a, **kw):
            asked.append(" ".join(map(str, args)) if isinstance(args, (list, tuple)) else str(args))
            words = bool(kw.get("text") or kw.get("universal_newlines") or kw.get("encoding"))
            self.args, self.pid, self.returncode, self.none = args, 10 ** 7, 1, "" if words else b""   # no process has that number
            self.stdin, self.stdout, self.stderr = [io.StringIO() if words else io.BytesIO() for _ in range(3)]

        def communicate(self, *a, **kw):
            return self.none, self.none

        def wait(self, *a, **kw):
            return 1
        poll = wait

        def kill(self):
            pass
        terminate = kill

    def run(args, *a, check=False, **kw):
        p = Nothing(args, **kw)
        if check:
            raise subprocess.CalledProcessError(1, args, p.none, p.none)
        return subprocess.CompletedProcess(args, 1, p.none, p.none)

    def closed(real):
        def connect(sock, address):
            if sock.family == socket.AF_UNIX:   # the test client's own wiring
                return real(sock, address)
            asked.append(f"network: {address}")
            raise ConnectionRefusedError("the demo reaches nothing while it is recorded")
        return connect
    subprocess.Popen, subprocess.run = Nothing, run
    socket.socket.connect, socket.socket.connect_ex = closed(socket.socket.connect), closed(socket.socket.connect_ex)
    return asked


def new_database():
    from assist import db
    con = db.connect()
    db.migrate(con)
    con.commit()
    return con


# ------------------------------------------------------------------------------------------------ --write: SleePO's own work
class Steps:
    """The work, step by step: calls side by side, each with its own connection. A step that is done is remembered in the working
    folder, so a build that stopped goes on from there."""

    def __init__(self, folder):
        self.file, self.began = folder / "done.json", REAL_TIME()
        self.done = json.loads(self.file.read_text()) if self.file.exists() else []

    def __call__(self, name, *calls, at_once=5):
        from assist import db
        if name in self.done:
            return
        t = REAL_TIME()

        def one(f):
            c = db.connect()
            try:
                f(c)
                c.commit()
            finally:
                c.close()
        with ThreadPoolExecutor(at_once) as ex:
            list(ex.map(one, calls))   # a failure stops the build
        self.done.append(name)
        self.file.write_text(json.dumps(self.done))
        print(f"{REAL_TIME() - self.began:5.0f}s  {name} ({len(calls)} in {REAL_TIME() - t:.0f}s)", flush=True)


def client(**kw):
    """The app itself, asked the way its own pages ask it."""
    from fastapi.testclient import TestClient
    from assist import api, db
    at = f"http://localhost:{db.PORT}"
    return TestClient(api.app, base_url=at, headers={"origin": at}, **kw)


def index(c):
    from assist import retrieve, search
    search.build(c)
    retrieve.sync(c, log=lambda *a: None)


def write(folder=None):
    tmp = Path(folder or tempfile.mkdtemp(prefix="sleepo-demo-")).resolve()
    print("working in", tmp, flush=True)
    data = seal(tmp, company.NOW - WARM_UP, 0.1, claude=True)
    page = data / "memory" / "context" / "assistant-soul.md"
    page.write_text(page.read_text().replace("## Who it is\n", "## Who it is\n" + NOTE.format(today=f"{company.NOW:%A %-d %B %Y}", me=company.ME), 1))
    from assist import db, entities, followup, initiatives, loops, new_mail, next_action, person_summary, positions, prepgen, replies, room_actions, speakers, tasks, topics
    con = new_database()
    kept = tmp / "ids.json"
    ids = json.loads(kept.read_text()) if kept.exists() else company.fill(con)
    con.commit()
    kept.write_text(json.dumps(ids))
    positions.ensure_schema(con)
    con.commit()
    step, quiet = Steps(tmp), (lambda *a, **k: None)
    said, link = list(ids["meeting"].values()), (lambda c: entities.link(c, full=True, log=quiet))
    step("linked", link)
    step("transcripts read", lambda c: speakers.sync(c, log=quiet))
    step("indexed", index)
    step("who said what, promises", *[lambda c, m=m: speakers.points(c, meeting_ids=[m], log=print) for m in said], lambda c: loops.extract(c, hours=24 * 8, log=print), at_once=6)
    step("open items", lambda c: loops.sync(c, log=print), link, at_once=1)
    step("where people stand, statuses", lambda c: (positions.from_meetings(c, days=21, limit=12, log=print), positions.from_messages(c, days=14, log=print)),
         *[lambda c, s=b["slug"]: initiatives.draft_update(c, s) for b in company.BETS], at_once=6)
    step("top of mind", lambda c: topics.run(c, log=print))
    step("tasks", lambda c: tasks.sync(c, log=print), index, at_once=1)
    waiting = [m["id"] for m in replies.predraft_candidates(con, 20)]
    soon = [e[0] for e in company.EVENTS if e[0].startswith("w2") and e[2] in ("11-30", "12-01") and e[0] != "w2-standup"]
    step("drafts, briefs, follow-ups", *[lambda c, i=i: replies.predraft_one(c, i, db.ASSIST) for i in waiting],
         *[lambda c, e=e: prepgen.write(c, e, log=print) for e in soon], *[lambda c, m=m: followup.write(c, m, log=quiet) for m in said], at_once=6)
    step("suggestions", lambda c: room_actions.suggest(c, log=quiet), lambda c: tasks.suggest(c, log=print), lambda c: new_mail.recommend(c, log=print), at_once=1)

    def summary(c, pid):
        rec = person_summary.write_now(c, pid)
        if rec:
            person_summary.JOBS.write_file(person_summary._latest_path(pid), rec)
    step("next actions, people", lambda c: next_action.refresh(c, only_stale=False, workers=4, log=print),
         *[lambda c, p=p: summary(c, p) for n, p in ids["person"].items() if n != company.ME], at_once=5)
    step("indexed again", index)
    page_was = (APP / "templates" / "data" / "memory" / "context" / "assistant-soul.md").read_text()
    play(step, tmp, ids)
    page.write_text(page_was)
    keep(con, tmp, ids)
    print(f"written in {REAL_TIME() - step.began:.0f}s; the working folder stays at {tmp}")


# ---- the actions a visitor can try: the page's own requests, sent to the app once, and what came back
ASKS = [   # a question, and the thing on screen it is asked about; from the fifth on, the app's own buttons and suggestions, word for word
    ("What needs me today, most important first?", None),
    ("Where do Ruth and Elena stand on the discount ceiling, and what should I propose on Thursday?", None),
    ("Is splitting Halcyon's cut-over safe to offer? What could go wrong?", ("email", "m-04")),
    ("Write Marcus a Teams message: we go with the split cut-over for Halcyon. Ask what he needs from me.", ("message", "Marcus Feld 11-30 09:40")),
    ("What have I promised people that is due this week or overdue, and what is the quickest way to close each?", None),
    ("What is open between me and Priya Raman? Group it into what I owe, what they owe me and what is waiting on a decision.", None),
    ("Is Flowpilot AI assistant on track? What has moved in the last two weeks, what is stuck, and what should I do about it?", None),
    ("Prep me for my next meeting today.", None),
    ("What changed since yesterday that I should know about: new asks, decisions and news on my bets?", None),
    ("Plan my week: what to do on which day around my meetings, most important first.", None),
    ("Who is waiting on me right now, and for what?", None),
    ("Draft a reply to this message.", ("message", "Elena Sorensen 11-30 09:12")),
    ("What was agreed in this meeting? Attribute each point and say how sure it is.", ("meeting", "w1-readout")),
    ("Write the follow-up email for this meeting, in my voice: what was agreed, and who does what by when.", ("meeting", "w1-readout")),
    ("What should I raise in this meeting, most important first, and what outcome should I aim for?", ("event", "w2-ga")),
]
REVISIONS = [("m-04", "Shorter, and offer a call on Wednesday"), ("m-05", "Add the one metric for each bet")]


def play(step, tmp, ids):
    from assist import db
    web = client()
    made = tmp / "played"
    made.mkdir(exist_ok=True)

    def follow(url, name, sent, jobs):
        """POST, then the job's address until it is done: kept with the seconds it took."""
        r = web.post(url, json=sent)
        if r.status_code != 200:
            raise RuntimeError(f"{url}: {r.status_code} {r.text[:300]}")
        first, t, steps = r.json(), REAL_TIME(), []
        at = jobs(first)
        last = None
        while at:
            g = web.get(at)
            last = g.json()
            if not steps or steps[-1]["got"] != last:
                steps.append({"s": round(REAL_TIME() - t, 1), "got": last})
            if not last.get("running"):
                break
            time.sleep(0.4)
        if last and last.get("ok") is False:
            raise RuntimeError(f"{url}: {last.get('error')}")
        (made / f"{name}.json").write_text(json.dumps({"post": url, "sent": sent, "first": first, "get": at, "steps": steps}, ensure_ascii=False))

    def ask(n, q, about):
        page = {"path": "/", "title": "Actions"}
        if about:
            kind, ref = about
            where, path, item = {"email": ("Inbox", "/inbox?open=", lambda: ids["mail"][ref]), "message": ("Messages", "/messages?open=", lambda: ids["chat"][ref]),
                                 "meeting": ("Meetings", "/meetings?open=m-", lambda: ids["meeting"][ref]), "event": ("Meetings", "/meetings?open=", lambda: ref)}[kind]
            page = {"path": f"{path}{item()}", "title": where, "context": {"kind": kind, "ref": str(item())}}
        r = web.post("/api/chat", json={"message": q, "page": page})
        if r.status_code != 200:
            raise RuntimeError(r.text[:300])
        first, t, after, events = r.json(), REAL_TIME(), 0, []
        while True:
            d = web.get(f"/api/chat/live/{first['job']}?after={after}").json()
            if d["events"]:
                events.append({"s": round(REAL_TIME() - t, 1), "events": d["events"]})
            after = d["next"]
            if d["done"]:
                break
            time.sleep(0.25)
        if any(e.get("type") == "error" for x in events for e in x["events"]):
            raise RuntimeError(f"{q}: {events[-1]}")
        (made / f"ask-{n}.json").write_text(json.dumps({"ask": q, "about": page.get("context"), "first": first, "live": events, "secs": round(REAL_TIME() - t)}, ensure_ascii=False))

    new = [n for n in range(len(ASKS)) if not (made / f"ask-{n}.json").exists()]
    if new:
        from assist import said
        said._all = lambda *a, **k: []   # each question is the first of the day: a visitor has asked nothing before it
        step(f"questions {new}", *[lambda c, n=n: ask(n, *ASKS[n]) for n in new], at_once=5)
    mail, job = ids["mail"], (lambda path: lambda d: f"{path}/{d['job']}" if d.get("job") else None)
    con = db.connect()
    drafts = {r["item_id"]: dict(r) for r in con.execute("SELECT * FROM reply_predrafts WHERE status='ok'")}
    found = {int(r["ref"].split(":")[1]): json.loads(r["found_json"]) for r in con.execute("SELECT * FROM draft_research WHERE ref LIKE 'prereply:%'")}
    german = next(m for m in company.MAIL if m[0] == "m-03")
    con.close()

    def revise(i, words):
        d = drafts[i]
        return "/api/replies/generate", {"item_id": i, "instructions": words, "mode": d["mode"] or "reply", "add": [], "length": 3, "current": d["body"], "base": d["body"], "history": [], "shown": ""}

    todo = {"translate": (f"/api/mail/{mail['m-03']}/translate", {"text": german[7], "subject": german[5]}, "/api/translate/jobs"),
            "briefing": (f"/api/mail/{mail['m-04']}/briefing", {"ask": ""}, "/api/briefings/jobs"),
            "task": ("/api/tasks/propose", {"mail": mail["m-04"], "ask": ""}, "/api/tasks/jobs"),
            "document": (f"/api/mail/{mail['m-05']}/deliverable/plan", {"ask": "", "format": None}, "/api/deliverables/jobs")}
    for k, words in REVISIONS:
        if mail[k] in drafts:
            todo[f"revise-{k}"] = (*revise(mail[k], words), "/api/replies/jobs")
    for i, d in drafts.items():
        for n, other in enumerate(found.get(i, {}).get("others") or []):   # the other lines the draft could take: one click each
            todo[f"revise-{i}-{n}"] = (*revise(i, other), "/api/replies/jobs")
        if "[FILL" in d["body"]:
            todo[f"fill-{i}"] = ("/api/fill/questions", {"kind": "email", "draft": d["body"], "item_id": i}, "/api/replies/jobs")
    left = {k: v for k, v in todo.items() if not (made / f"{k}.json").exists()}
    if left:
        step("actions: " + ", ".join(left), *[lambda c, k=k, v=v: follow(v[0], k, v[1], job(v[2])) for k, v in left.items()], at_once=6)
    for f in made.glob("fill-*.json"):   # the first answer to each question, filled in
        i, to = int(f.stem.split("-")[1]), made / f"filled-{f.stem.split('-')[1]}.json"
        qs = json.loads(f.read_text())["steps"][-1]["got"]["questions"]
        if not to.exists():
            answers = [{"question": q["question"], "fills": q["fills"], "answer": [re.sub(r" \(Recommended\)$", "", q["options"][0]["label"])]} for q in qs]
            follow("/api/fill/answers", to.stem, {"kind": "email", "draft": drafts[i]["body"], "answers": answers}, job("/api/replies/jobs"))
    land = {i: d for i, d in drafts.items() if not (made / f"landing-{i}.json").exists()}   # how each lands, once nothing is left to fill in, as the page asks for it
    whole = {i: json.loads(f.read_text())["steps"][-1]["got"]["body"] for i in land if (f := made / f"filled-{i}.json").exists()}
    if land:
        step("how each draft lands", *[lambda c, i=i, d=d: follow("/api/dynamics/landing", f"landing-{i}", {"text": whole.get(i, d["body"]), "subject": d["subject"] or "", "item_id": i,
             "mode": d["mode"] or "reply", "add": [], "channel": "email"}, job("/api/replies/jobs")) for i, d in land.items()])


def keep(con, tmp, ids):
    """state.json: every table's rows, the small files SleePO keeps beside its database and the actions played, with nothing of
    the computer that built it."""
    con.commit()
    out = {"about": "What SleePO wrote on the invented company (company.py). Made by build.py --write: do not edit by hand.", "ids": ids, "tables": {}, "files": {}, "played": {}}
    for name, sql in con.execute("SELECT name, sql FROM sqlite_master WHERE type='table' ORDER BY name").fetchall():
        if SKIP.search(name) or "VIRTUAL" in (sql or "").upper():
            continue
        cur = con.execute(f'SELECT * FROM "{name}"')
        cols, rows = [d[0] for d in cur.description], [list(r) for r in cur.fetchall()]
        if any(isinstance(v, bytes) for r in rows for v in r):
            print("   left out, it holds binary data:", name)
        elif rows:
            out["tables"][name] = {"cols": cols, "rows": rows}
    jobs = Path(os.environ["ASSIST_DB"]).parent / "jobs"
    for f in sorted(jobs.rglob("*.json")):
        rel = f.relative_to(jobs).as_posix()
        if not rel.startswith(("locks/", "llm/", "replies/", "translate/", "landing/")):
            out["files"][rel] = f.read_text()
    for f in sorted((tmp / "played").glob("*.json")):
        out["played"][f.stem] = json.loads(f.read_text())
    lines = json.dumps(out, ensure_ascii=False, indent=1).replace(str(tmp), "")
    found = leaks(lines, ["Claude Code"])   # what Claude Code says of itself has no place in the invented company's words
    if found:
        (tmp / "leaks.json").write_text(lines)
        sys.exit(f"Not kept, this computer shows in it: {', '.join(found[:12])} (see {tmp / 'leaks.json'})")
    STATE.write_text(compact(out, str(tmp)))
    print(f"   kept: {sum(len(t['rows']) for t in out['tables'].values())} rows of {len(out['tables'])} tables, {len(out['files'])} files, {len(out['played'])} actions, {STATE.stat().st_size // 1024} KB")


def compact(out, tmp):
    """One line per row or file, so a change to the state reads as one in git."""
    one = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":")).replace(tmp, "")
    parts = [f'"about":{one(out["about"])}', f'"ids":{one(out["ids"])}']
    parts.append('"tables":{\n' + ",\n".join(f'{one(n)}:{{"cols":{one(t["cols"])},"rows":[\n' + ",\n".join(map(one, t["rows"])) + "]}" for n, t in out["tables"].items()) + "}")
    for k in ("files", "played"):
        parts.append(f'"{k}":{{\n' + ",\n".join(f"{one(n)}:{one(v)}" for n, v in out[k].items()) + "}")
    return "{" + ",\n".join(parts) + "}\n"


def leaks(text, words=()):
    """What must not be in anything the demo shows: this computer's folders and names, the real date, an address outside .example."""
    import platform
    real = datetime.fromtimestamp(REAL_TIME(), timezone.utc)
    words = {REAL_HOME, os.path.basename(REAL_HOME), platform.node().split(".")[0], "/private/tmp", "/var/folders", "scratchpad", *words,
             f"{real:%Y-%m-%d}", f"{real.day} {real:%B}", f"{real:%B} {real.day}"}
    out = [w for w in words if len(w) > 3 and re.search(rf"(?<![\w-]){re.escape(w)}(?!\w)", text, re.I)]
    return out + sorted({a for a in addresses(text) if not a.lower().endswith((".example", ".spaces", ".v2", ".tacv2", ".skype"))})


def addresses(text):
    """Every mail address in it, found from its @: over megabytes, one pattern that starts at each word took 14 seconds."""
    for m in re.finditer("@", text):
        name = re.search(r"[\w.+-]+$", text[max(0, m.start() - 80):m.start()])
        host = re.match(r"[\w-]+(?:\.[\w-]+)+", text[m.end():m.end() + 120])
        if name and host:
            yield f"{name.group()}@{host.group()}"


# ------------------------------------------------------------------------------------------------ --out: the demo's files
# which parts of an address decide the answer; the rest (a limit, a day count) is left out here and in page.js alike
KEYS = {"/api/mail": ["folder"], "/api/topics": ["initiative"], "/api/draft-chat": ["ref"], "/api/messages/conversation": ["key"], "/api/chat/page-context": ["path"],
        "/api/chat/context": ["kind", "ref"], "/api/chat/context/preview": ["kind", "ref"], "/api/replies/*/attachments": ["own"], "/api/messages/to": ["name"]}


def key_of(url):
    """The address as it is kept: the path and only the parts that matter, in order."""
    from urllib.parse import parse_qsl, quote, urlsplit
    u = urlsplit(url)
    want = KEYS.get(re.sub(r"/\d+(?=/|$)", "/*", u.path), [])
    have = dict(parse_qsl(u.query))
    q = "&".join(f"{k}={quote(have[k], safe='')}" for k in want if have.get(k))
    return u.path + ("?" + q if q else "")


TRIED = re.compile(r"^(chat_threads|chat_turns|reply_working)$|^(briefings|deliverables|tasks)/")   # what the actions a visitor can try leave behind


def restore(con, tried=False):
    """state.json into a new database of today's shape: a column that is gone since is left out, a new one keeps its default.
    tried: with what the recorded actions left behind; without it, the demo as it starts."""
    from assist import profile
    st = json.loads(STATE.read_text())
    con.execute("PRAGMA foreign_keys=OFF")
    for name, t in st["tables"].items():
        now = [r[1] for r in con.execute(f'PRAGMA table_info("{name}")')]
        if not now or (TRIED.search(name) and not tried):
            continue
        at = [i for i, c in enumerate(t["cols"]) if c in now]
        if name == "draft_research" and not tried:   # what a revision a visitor can try rests on
            t = {**t, "rows": [r for r in t["rows"] if not r[t["cols"].index("ref")].startswith("reply:")]}
        con.execute(f'DELETE FROM "{name}"')
        con.executemany(f'INSERT INTO "{name}" ({",".join(chr(34) + t["cols"][i] + chr(34) for i in at)}) VALUES ({",".join("?" * len(at))})', [[r[i] for i in at] for r in t["rows"]])
    con.commit()
    jobs = Path(os.environ["ASSIST_DB"]).parent / "jobs"
    for rel, text in st["files"].items():
        if TRIED.search(rel) and not tried:
            continue
        (jobs / rel).parent.mkdir(parents=True, exist_ok=True)
        (jobs / rel).write_text(text)
    profile.reload()
    return st


class Recorder:
    """Asks the app for what its pages read, and keeps each answer by its address."""

    def __init__(self):
        self.web, self.got, self.missing = client(raise_server_exceptions=False), {}, []

    def get(self, url):
        k = key_of(url)
        if k in self.got:
            return self.got[k]
        r = self.web.get(url)
        if r.status_code == 200:   # a file's text comes as text: a string here, and page.js answers it as text
            self.got[k] = r.json() if "json" in r.headers.get("content-type", "") else r.text
            return self.got[k]
        if r.status_code >= 500:
            raise RuntimeError(f"{url}: {r.status_code} {r.text[:300]}")
        self.missing.append(f"{r.status_code} {k}")
        return None


LISTS = ["/status", "/api/meta", "/api/actions", "/api/actions?all=1", "/api/tasks", "/api/tasks/history", "/api/tasks/history/eval", "/api/initiatives", "/api/initiatives/aside", "/api/topics", "/api/meetings",
         "/api/prep", "/api/followups", "/api/mail?folder=inbox", "/api/mail?folder=sent", "/api/replies/inbox", "/api/drafts", "/api/people", "/api/companies", "/api/documents", "/api/docs",
         "/api/knowledge/summary", "/api/graph", "/api/agents", "/api/action-profile", "/api/souls", "/api/memory", "/api/sources", "/api/sources/status", "/api/connections", "/api/account",
         "/api/profile", "/api/updates", "/api/usage", "/api/github-stats", "/api/setup", "/api/setup/scan", "/api/demo", "/api/chat/threads", "/api/chat/suggestions", "/api/chat/live",
         "/api/live/now", "/api/live", "/api/commitments", "/api/loops", "/api/retention", "/api/pipeline", "/api/pipeline/closed", "/api/roadmap", "/api/roadmap/refresh", "/api/code",
         "/api/refresh-calendar", "/api/refresh-messages", "/api/refresh-mail", "/api/outlook/font", "/api/dictate", "/api/dynamics/escalations", "/api/llm/costs", "/api/links/review",
         "/api/same-person", "/api/schedule", "/api/todo", "/api/orgs", "/api/today", "/api/messages/recent", "/api/messages/conversations", "/api/calendar", "/api/meetings/review",
         "/api/ui/nav_pages", "/api/strategy", "/api/graph-memory/stale", "/api/dynamics/mirror"]


def record(ids):
    """Every list the pages show, then everything on them that opens."""
    from urllib.parse import quote
    rec = Recorder()
    g, q = rec.get, lambda x: quote(str(x), safe="")
    for u in LISTS:
        g(u)
    at = []   # the app's own addresses of the things that open: what Ask SleePO's button and chips name
    mail = [m["id"] for f in ("inbox", "sent") for m in g(f"/api/mail?folder={f}") or []]
    for i in mail:
        for u in ("/api/mail/{}", "/api/mail/{}/conversation", "/api/mail/{}/briefing", "/api/mail/{}/task-proposal", "/api/replies/{}/predraft", "/api/replies/{}/working",
                  "/api/replies/{}/attachments", "/api/replies/{}/attachments?own=1", "/api/items/{}/links", "/api/items/{}/tasks", "/api/draft-chat?ref=reply:{}"):
            g(u.format(i))
        for a in (g(f"/api/mail/{i}") or {}).get("attachments") or []:
            g(f"/api/mail/{i}/attachments/{a['id']}")
        at.append(f"/inbox?open={i}")
    for c in (g("/api/messages/conversations") or {}).get("conversations", []):
        d = g(f"/api/messages/conversation?key={q(c['key'])}") or {}
        for m in d.get("items", []):
            g(f"/api/messages/{m['id']}")
            g(f"/api/messages/find/{m['id']}")
            g(f"/api/messages/{m['id']}/link")
            at.append(f"/messages?open={m['id']}")
    for m in g("/api/meetings") or []:
        mid = q(m["id"])
        for u in ("people", "steps", "followup", "transcript", "shots"):
            g(f"/api/meetings/{mid}/{u}")
        at.append(f"/meetings?open={m['id']}")
    for e in [e[0] for e in company.EVENTS]:
        g(f"/api/prep/{e}/steps")
        g(f"/api/prep/{e}")
        at.append(f"/meetings?open={e}")
    for i in ids["meeting"].values():
        for u in ("people", "steps", "followup", "transcript", "shots"):
            g(f"/api/meetings/m-{i}/{u}")
        g(f"/api/items/{(rec.got.get(f'/api/meetings/m-{i}/transcript') or {}).get('item_id') or 0}/links")
        at += [f"/meetings?open=m-{i}", f"/meetings/m-{i}"]
    for p in g("/api/people") or []:
        n = str(p["id"]).replace("p-", "")
        for u in (f"/api/people/p-{n}", f"/api/people/p-{n}/page", f"/api/people/p-{n}/summary", f"/api/dynamics/person/{n}"):
            g(u)
        g(f"/api/entities/person/{n}")
        g(f"/api/messages/to?name={q(p.get('name') or '')}")
        at.append(f"/people/{p['id']}")
    for c in g("/api/companies")["companies"]:
        g(f"/api/companies/{c['id']}")
        g(f"/api/entities/org/{c['id']}")
        at.append(f"/companies/{c['id']}")
    for b in g("/api/initiatives") or []:
        s = b.get("slug") or b["id"]
        d = g(f"/api/initiatives/{s}") or {}
        for u in (f"/api/initiatives/{s}/next", f"/api/dynamics/initiative/{s}", f"/api/topics?initiative={b['id']}", f"/api/graph-memory/changes/initiative/{ids['bet'].get(s, 0)}",
                  f"/api/entities/initiative/{ids['bet'].get(s, 0)}"):
            g(u)
        for x in links_in(d):
            g(f"/api/initiatives/{s}/read/{x[0]}/{x[1]}")
        at.append(f"/initiatives/{s}")
    for t in topics_in(g("/api/topics")):
        d = g(f"/api/topics/{t}") or {}
        for u in (f"/api/topics/{t}/work/next", f"/api/dynamics/topic/{t}", f"/api/graph-memory/changes/topic/{t}"):
            g(u)
        for x in links_in(d):
            g(f"/api/topics/{t}/work/read/{x[0]}/{x[1]}")
        at.append(f"/topics/{t}")
    for t in tasks_in(g("/api/tasks")):
        for u in ("documents", "linked", "sources"):
            g(f"/api/tasks/{t}/{u}")
        at.append(f"/tasks?open={t}")
    for d in g("/api/documents") or []:
        for u in ("card", "text"):
            g(f"/api/documents/{q(d['id'])}/{u}")
        at.append(f"/documents?open={d['id']}")
    for d in g("/api/docs") or []:
        g(f"/api/docs/{quote(str(d['id']))}")
    for s in g("/api/sources")["stream_counts"]:
        g(f"/api/streams/{q(s)}")
    for t in g("/api/chat/threads") or []:
        g(f"/api/chat/threads/{t['id']}")
        g(f"/api/chat/threads/{t['id']}/desktop")
    seen = set()
    for path in dict.fromkeys(at):
        c = (g(f"/api/chat/page-context?path={q(path)}") or {}).get("context")
        if c and (c["kind"], c["ref"]) not in seen:
            seen.add((c["kind"], c["ref"]))
            g(f"/api/chat/context?kind={c['kind']}&ref={q(c['ref'])}")
            g(f"/api/chat/context/preview?kind={c['kind']}&ref={q(c['ref'])}")
    return rec


def walk(x):
    if isinstance(x, dict):
        yield x
        for v in x.values():
            yield from walk(v)
    elif isinstance(x, list):
        for v in x:
            yield from walk(v)


def links_in(d):
    return sorted({(x["ref_type"], str(x["ref_id"])) for x in walk(d) if x.get("ref_type") in ("item", "document", "meeting", "doc") and x.get("ref_id") not in (None, "")})


def topics_in(d):
    return sorted({x["id"] for x in walk(d) if isinstance(x.get("id"), int) and "summary" in x and "title" in x})


def tasks_in(d):
    return sorted({x["id"] for x in walk(d) if isinstance(x.get("id"), int) and "title" in x})


MAC = "/Users/" + company.ME.split()[0].lower()   # the invented user's home folder, wherever a page names one


# the app's own wording of a recorded question, where it is not word for word the same
ALSO = {0: ["What matters most today, and what should I do first?", "What should I focus on today, and why? Rank the few things that matter most."],
        4: ["What am I late on: overdue steps, replies and promises, oldest first?"],
        7: ["Prep me for my meeting “1:1 Noah / Jamie” (today 13:00) with Noah Whitaker: what is open with them, what I should push for, and what to watch out for."],
        10: ["Which emails and messages need a reply from me, most important first, with a one-line suggested answer for each?"],
        11: ["Draft my reply to Elena's latest message, in my voice.", "Draft my reply to the latest message in this conversation, in my voice."]}


def afterwards(played):
    """What reads differently once an action a visitor tried is done (its reply, its briefing), and the recorded questions
    with their answers: `then` holds {address: what it says after}, `asks` the questions."""
    rec, asks = Recorder(), []
    questions = [p["ask"] for k, p in sorted(played.items()) if k.startswith("ask-") and not p["about"]]
    for name, p in sorted(played.items()):
        if name.startswith("ask-"):
            t = rec.get(f"/api/chat/threads/{p['first']['thread']}")
            said = next(x for x in reversed(t["turns"]) if x["role"] == "assistant")
            i = questions.index(p["ask"]) + 1 if p["ask"] in questions else 0
            others = [q for q in questions[i:] + questions[:i] if q != p["ask"]][:3]   # the ideas under an answer: only what is recorded too
            text = re.sub(r"```followups\n.*?\n```", "", said["text"], flags=re.S).rstrip() + "\n\n```followups\n" + json.dumps(others, ensure_ascii=False) + "\n```"
            asks.append({"ask": p["ask"], "also": ALSO.get(int(name[4:]), []), "title": t["title"], "text": text, "about": p["about"], "steps": said.get("steps"), "files": said.get("files"), "secs": p["secs"]})
        elif name == "briefing":
            p["then"] = {key_of(p["post"]): rec.get(p["post"])}
    return {k: p for k, p in played.items() if not k.startswith("ask-")}, asks


def search_rows(con):
    """What the search box looks through, for page.js: a row per thing, its text cut to what a snippet can show."""
    from assist import search
    search.build(con)
    return [[r["kind"], r["ref"], r["title"], r["ts"], r["url"], json.loads(r["meta"] or "{}"), re.sub(r"\s+", " ", f"{r['people'] or ''} {r['body'] or ''}")[:1500]]
            for r in con.execute("SELECT * FROM search_fts")]


SHARE = """<link rel="canonical" href="{0}demo/">
<meta property="og:title" content="SleePO, live demo">
<meta property="og:description" content="The real app, on a recorded morning at an invented company. Nothing to install.">
<meta property="og:url" content="{0}demo/">
<meta property="og:image" content="{0}screenshots/01-actions.png">
<meta name="twitter:card" content="summary_large_image">"""


def out(folder, dist, url=None):
    """The demo's files: the built front end in app.html, what its pages read in data.json, and page.js between the two."""
    folder, dist, began = Path(folder).resolve(), Path(dist).resolve(), REAL_TIME()
    tmp = Path(tempfile.mkdtemp(prefix="sleepo-demo-out-")).resolve()
    try:
        seal(tmp, company.NOW, 0.0)
        con = new_database()
        st = restore(con)
        rows = search_rows(con)
        asked = alone()
        rec = record(st["ids"])
        restore(con, tried=True)
        played, asks = afterwards(st["played"])
        known = {re.sub(r"\W+", " ", q.lower()).strip() for a in asks for q in [a["ask"], *a["also"]]}   # suggest only what it can answer
        ideas = rec.got["/api/chat/suggestions"]
        ideas["items"] = [x for x in ideas["items"] if re.sub(r"\W+", " ", x["prompt"].lower()).strip() in known]
        data = {"get": rec.got, "played": played, "asks": asks, "ids": st["ids"], "search": rows}
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        for real, shown in ((str(tmp / "home"), MAC), (str(APP), f"{MAC}/sleepo"), (str(tmp), "")):   # the folders the Account page shows
            text = text.replace(real, shown)
        found = leaks(text)
        if found:
            (folder.parent / "leaks.json").write_text(text)
            sys.exit(f"Not written, this computer shows in it: {', '.join(found[:12])} (see {folder.parent / 'leaks.json'})")
        shutil.rmtree(folder, ignore_errors=True)
        shutil.copytree(dist, folder, ignore=shutil.ignore_patterns("manifest.webmanifest"))
        page = (folder / "index.html").read_text()
        page = re.sub(r'\s*<link rel="manifest"[^>]*>', "", page).replace("<title>", '<meta name="robots" content="noindex" />\n    <title>', 1)
        page = page.replace("<script", f'<script src="./page.js" data-at="{int(company.NOW.timestamp() * 1000)}"></script>\n    <script', 1)
        (folder / "app.html").write_text(page)
        shutil.copy(HERE / "page.js", folder / "page.js")
        (folder / "index.html").write_text((HERE / "index.html").read_text().replace("<!-- SHARE -->\n", SHARE.format(url.rstrip("/") + "/") + "\n" if url else ""))
        (folder / "data.json").write_text(text)
        print(f"demo: {len(rec.got)} answers recorded, {len(text) // 1024} KB, {len(rec.missing)} addresses with no answer, {REAL_TIME() - began:.0f}s")
        return rec
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("--write", action="store_true", help="let SleePO do its work on the invented company, with real Claude runs, and keep it in state.json")
    a.add_argument("--folder", help="with --write: go on in this working folder")
    a.add_argument("--out", metavar="FOLDER", help="record what the pages show and write the demo there")
    a.add_argument("--dist", default=str(APP / "web" / "dist"), help="with --out: the built front end")
    a.add_argument("--url", help="with --out: the website's address, for links shared to the demo")
    a.add_argument("--missing", action="store_true", help="with --out: list the addresses that had no answer")
    x = a.parse_args()
    if x.write:
        write(x.folder)
    if x.out:
        r = out(x.out, x.dist, x.url)
        if x.missing:
            print("\n".join(r.missing))
