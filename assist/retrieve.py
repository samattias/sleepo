"""Passage retrieval: one way for every pack and the chat to find what bears on a question (review of 14 Dec 2026,
DESIGN-MEMORY-REVIEW.md 4.2).

Until then the search index held one row per record, its body cut at 60,000 characters, and one vector per record made
from the title and the first 1,000 characters, of which the model reads 128 tokens. A fact on slide 6, in minute 40 of a
call or below the first paragraph of an email could not be found by meaning; the packs searched with the first eight
words of their text, in many small AND queries merged without ranking; and the links SleePO holds (people, companies,
bets) ranked nothing.

Here every searchable record (the rows the search index is built from, assist/search.py `_rows`, with long bodies whole and
an email's quoted history cut) is split into passages that fit the embedding model, each carrying a header built in code
(what it is, title, date, people), the "contextual retrieval" practice done with metadata instead of a model. A question
is answered by three lists fused by reciprocal rank (RRF): passages by keyword (FTS5 BM25), passages by meaning (the
local embedding model, every passage), and the record-level search (titles, people, trigram for Japanese). Records linked
to the people, companies or bets the question names, or that a caller passes as `about`, are lifted; recent ones a
little. When a reranker is installed (settings retrieve_rerank_model, downloaded only on request) it reorders the top 40
of the chat's search (`chat.ask_search`, the CLI's `retrieve` and the eval), never a pack's (rerank=False is the default).
Measured 14 Dec 2026 on the 144 silver cases: jina-reranker-v2 lifted the right source into the top 20 from 72% to 77% of
the questions (recall@20 0.615 to 0.645) but took 3.2 s a search and 2.4 GB more per process, too much for every pack and
background job. multilingual-e5-large was no better than MiniLM (73%, the first right source ranked lower: MRR 0.364
against 0.391; with the reranker 75%, 10.8 s a search, 9.3 GB) and is not used; its index took 5.5 hours to build.

The index is derived and lives in passages.db beside assist.db (writing it reloads no tab); `assist.cli retrieve-sync`
brings it up to date after each sync, dropping records the search index no longer has. Reads never download a model.
Measure with `assist.cli eval-retrieval --with retrieve` (assist/memory_eval.py)."""
import hashlib
import json
import math
import os
import re
import sqlite3
import threading
import time
from datetime import datetime, timezone

from . import db

PATH = db.db_path().parent / "passages.db"
MAT = db.db_path().parent / "passages.vec.npy"   # the vectors, float16, written after each sync and mapped from disk by searches
IDS = db.db_path().parent / "passages.ids.npy"
MODELS_DIR = db.db_path().parent / "models"
# per embedding model: the passage size it reads whole (header included) and the prefixes it was trained with
EMBED = {
    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2": {"chars": 440, "q": "", "p": ""},   # 128 tokens
    "intfloat/multilingual-e5-large": {"chars": 1600, "q": "query: ", "p": "passage: "},                 # 512 tokens, 2.2 GB
}
DEFAULT_EMBED = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
RERANK = ("jinaai/jina-reranker-v2-base-multilingual",)   # 1.1 GB, multilingual; only when the user chose to download it
LABEL = {"email": "Email", "chat": "Message", "transcript": "Meeting transcript", "meeting": "Meeting notes", "document": "Document",
         "library": "Page", "attachment": "Attachment", "event": "Calendar event", "person": "Person", "initiative": "Bet",
         "commitment": "Open item", "roadmap": "Roadmap"}
QUOTE = re.compile(r"\n\s*(From: |-----Original Message|On .{5,120} wrote:|Von: |De : |Le .{4,80} a écrit|_{20,})")
STOP = set("""a an the and or but if of to in on at by for with from as is are was were be been being it its this that these those
i you he she we they me him her us them my your his our their what which who whom when where why how all any both each few more
most other some such no nor not only own same so than too very can will just should now do does did done have has had having
about into over after before again further then once here there up down out off under per via vs re fw fwd please thanks
hi hello dear regards best kind""".split())
_lock = threading.Lock()
_cache = {"mtime": None, "model": None, "ids": None, "mat": None, "emb": None, "rr": None, "tried": 0}


def _setting(con, key, default=None):
    try:
        r = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return r[0] if r and r[0] else default
    except Exception:
        return default


def model_name(con=None):
    if con is None:
        c = db.connect()
        try:
            return model_name(c)
        finally:
            c.close()
    m = _setting(con, "retrieve_embed_model", DEFAULT_EMBED)
    return m if m in EMBED else DEFAULT_EMBED


def _files(model):
    """Each embedding model has its own index files (the database, its vectors, their ids): a new model is built beside the
    one in use and searches move to it only once it is complete. Until 14 Dec 2026 a new model re-split the one index in
    place, which left search without meaning for the hours a large model takes to build (multilingual-e5-large: about four
    on this Mac)."""
    if model == DEFAULT_EMBED:
        return PATH, MAT, IDS
    slug = model.split("/")[-1]
    return PATH.parent / f"passages-{slug}.db", PATH.parent / f"passages-{slug}.vec.npy", PATH.parent / f"passages-{slug}.ids.npy"


def _complete(model):
    """The model's index is built to the end: every passage has its vector and the vectors are exported."""
    p, mat, _ = _files(model)
    if not p.exists() or not mat.exists():
        return False
    if model == DEFAULT_EMBED:
        return True   # the index every install starts with: searched while it builds too
    try:
        c = sqlite3.connect(p, timeout=5)
        try:
            r = c.execute("SELECT value FROM meta WHERE key='complete'").fetchone()
        finally:
            c.close()
        return bool(r) and r[0] == model
    except sqlite3.Error:
        return False


_active = {"at": 0.0, "model": None}


def active_model(con=None):
    """The model searches use: the chosen one (settings retrieve_embed_model) once its index is complete, else the default,
    whose index stays until then. Looked up at most once a minute."""
    now = time.time()
    if _active["model"] and now - _active["at"] < 60:
        return _active["model"]
    chosen = model_name(con)
    m = chosen if chosen == DEFAULT_EMBED or _complete(chosen) else DEFAULT_EMBED
    _active.update(at=now, model=m)
    return m


def _pcon(model=None):
    c = sqlite3.connect(_files(model or active_model())[0], timeout=30)
    c.row_factory = sqlite3.Row
    c.executescript("""
    CREATE TABLE IF NOT EXISTS recs (kind TEXT, ref TEXT, hash TEXT, title TEXT, ts TEXT, url TEXT, sub TEXT, people TEXT, PRIMARY KEY (kind, ref));
    CREATE TABLE IF NOT EXISTS passages (id INTEGER PRIMARY KEY, kind TEXT, ref TEXT, n INTEGER, text TEXT);
    CREATE INDEX IF NOT EXISTS passages_rec ON passages (kind, ref);
    CREATE VIRTUAL TABLE IF NOT EXISTS pfts USING fts5(text, content='passages', content_rowid='id', tokenize='unicode61 remove_diacritics 2');
    CREATE VIRTUAL TABLE IF NOT EXISTS pvocab USING fts5vocab(pfts, 'row');
    CREATE TABLE IF NOT EXISTS pvec (id INTEGER PRIMARY KEY, model TEXT, v BLOB);
    CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
    """)
    return c


def available():
    return _files(active_model())[0].exists()


# ------------------------------------------------------------------------------------------------ building the index
def own_text(body):
    """An email's own words: the quoted history is the earlier messages, indexed as their own records."""
    return QUOTE.split(body or "", maxsplit=1)[0].strip()


def chunks(text, size, overlap=80):
    """Passages of at most `size` characters, split at sentence and line ends, each starting with the tail of the one
    before (overlap), so a fact split across a boundary is whole in one of them."""
    text = re.sub(r"[ \t ]+", " ", text or "").strip()
    if not text:
        return []
    parts = [p.strip() for p in re.split(r"(?<=[.!?。！？])\s+|\n+", text) if p.strip()]
    out, cur = [], ""
    for p in parts:
        while len(p) > size:   # a run-on line: cut at a space
            cut = p.rfind(" ", 0, size) if p.rfind(" ", 0, size) > size // 2 else size
            if cur:
                out.append(cur)
                cur = ""
            out.append(p[:cut].strip())
            p = p[cut:].strip()
        if cur and len(cur) + 1 + len(p) > size:
            out.append(cur)
            tail = cur[-overlap:]
            tail = tail[tail.find(" ") + 1:] if " " in tail else ""
            cur = (tail + " " + p).strip() if len(tail) + 1 + len(p) <= size else p
        else:
            cur = (cur + " " + p).strip()
    if cur:
        out.append(cur)
    return out


def _header(kind, title, ts, people):
    h = f"{LABEL.get(kind, kind)} · {(title or '').strip()[:90]}" + (f" · {ts[:10]}" if ts else "")
    ppl = re.sub(r"\s+", " ", re.sub(r"\S+@\S+", "", people or "")).strip()
    return h + (f" · {ppl[:70]}" if ppl else "")


def _records(con):
    """(kind, ref, title, body, people, ts, url, sub) for every record the search index holds, long bodies whole."""
    from . import search
    for kind, ref, title, body, people, tags, ts, url, meta in search._rows(con, body_max=600_000):
        if kind == "email":
            body = own_text(body)
        yield kind, ref, title or "", body or "", people or "", ts or "", url or "", (meta or {}).get("sub", "")


def sync(con, log=print, limit=None):
    """Bring passages.db up to date: new and changed records re-split, gone ones dropped, missing vectors embedded."""
    model = model_name(con)   # the chosen model: built in its own files, searched once complete (active_model)
    size = EMBED[model]["chars"]
    pc = _pcon(model)
    have = {(r["kind"], r["ref"]): r["hash"] for r in pc.execute("SELECT kind, ref, hash FROM recs")}
    seen, changed, n_pass = set(), 0, 0
    for kind, ref, title, body, people, ts, url, sub in _records(con):
        key = (kind, ref)
        seen.add(key)
        h = hashlib.sha1(f"{size}\x00{title}\x00{ts}\x00{people[:300]}\x00{body}".encode()).hexdigest()[:20]
        if have.get(key) == h:
            continue
        _drop(pc, kind, ref)
        head = _header(kind, title, ts, people)
        room = max(size - len(head) - 2, 120)
        parts = chunks(body, room) or [""]
        for i, part in enumerate(parts):
            text = head + ("\n" + part if part else "")
            cur = pc.execute("INSERT INTO passages (kind, ref, n, text) VALUES (?,?,?,?)", (kind, ref, i, text))
            pc.execute("INSERT INTO pfts (rowid, text) VALUES (?,?)", (cur.lastrowid, text))
            n_pass += 1
        pc.execute("INSERT OR REPLACE INTO recs (kind, ref, hash, title, ts, url, sub, people) VALUES (?,?,?,?,?,?,?,?)",
                   (kind, ref, h, title[:300], ts, url, sub[:200], people[:500]))
        changed += 1
        if changed % 500 == 0:
            pc.commit()
    gone = [k for k in have if k not in seen]
    for kind, ref in gone:
        _drop(pc, kind, ref)
        pc.execute("DELETE FROM recs WHERE kind=? AND ref=?", (kind, ref))
    pc.commit()
    n_vec = _embed_missing(pc, model, log=log, limit=limit)
    if n_vec or changed or gone or not _files(model)[1].exists():
        _export(pc, model)
    missing = pc.execute("SELECT COUNT(*) FROM passages p LEFT JOIN pvec v ON v.id=p.id AND v.model=? WHERE v.id IS NULL", (model,)).fetchone()[0]
    pc.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('complete', ?)", (model if not missing else "",))
    pc.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('synced', ?)", (datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),))
    pc.commit()
    total = pc.execute("SELECT COUNT(*) FROM passages").fetchone()[0]
    pc.close()
    if not missing:
        _remove_others(model, log)
        _active["at"] = 0.0
    log(f"retrieve: {changed} records re-split ({n_pass} passages), {len(gone)} dropped, {n_vec} embedded; {total} passages in all"
        + (f"; {missing} still to embed (searches use {active_model(con).split('/')[-1]} until then)" if missing else ""))
    return {"changed": changed, "passages": n_pass, "dropped": len(gone), "embedded": n_vec, "total": total}


def _remove_others(model, log=print):
    """Once the chosen model's index is complete, the other models' index files go: they hold the same text (derived
    personal data, kept no longer than it is used)."""
    for other in EMBED:
        if other == model:
            continue
        for f in _files(other):
            if f.exists():
                f.unlink()
                log(f"retrieve: removed {f.name} (index of {other.split('/')[-1]}, no longer used)")


def _drop(pc, kind, ref):
    for r in pc.execute("SELECT id, text FROM passages WHERE kind=? AND ref=?", (kind, ref)).fetchall():
        pc.execute("INSERT INTO pfts (pfts, rowid, text) VALUES ('delete', ?, ?)", (r["id"], r["text"]))
        pc.execute("DELETE FROM pvec WHERE id=?", (r["id"],))
    pc.execute("DELETE FROM passages WHERE kind=? AND ref=?", (kind, ref))


def _embedder(model, download=False):
    with _lock:
        if _cache["emb"] is not None and _cache["emb"][0] == model:
            return _cache["emb"][1]
        try:
            from fastembed import TextEmbedding
            m = TextEmbedding(model_name=model, cache_dir=str(MODELS_DIR), **({} if download else {"local_files_only": True}))
        except Exception:
            return None
        _cache["emb"] = (model, m)
        return m


def _vectors(texts, model, prefix="", download=False):
    m = _embedder(model, download)
    if m is None:
        return None
    import numpy as np
    v = np.array(list(m.embed([prefix + (t or " ") for t in texts], batch_size=64)), dtype=np.float32)
    nrm = np.linalg.norm(v, axis=1, keepdims=True)
    nrm[nrm == 0] = 1
    return v / nrm


def _embed_missing(pc, model, log=print, limit=None):
    todo = pc.execute("SELECT p.id, p.text FROM passages p LEFT JOIN pvec v ON v.id=p.id AND v.model=? WHERE v.id IS NULL ORDER BY p.id",
                      (model,)).fetchall()
    if limit:
        todo = todo[:limit]
    todo.sort(key=lambda r: len(r["text"]))   # a batch is padded to its longest text: like lengths together waste least
    if not todo or _embedder(model) is None:
        return 0
    done, t0 = 0, time.time()
    for i in range(0, len(todo), 512):
        batch = todo[i:i + 512]
        v = _vectors([r["text"] for r in batch], model, EMBED[model]["p"])
        if v is None:
            break
        pc.executemany("INSERT OR REPLACE INTO pvec (id, model, v) VALUES (?,?,?)", [(r["id"], model, v[j].tobytes()) for j, r in enumerate(batch)])
        pc.commit()
        done += len(batch)
        if done % 5120 == 0:
            log(f"retrieve: embedded {done} of {len(todo)} passages ({time.time() - t0:.0f}s)")
    return done


def _export(pc, model):
    """The vectors as one float16 matrix and its passage ids (numpy files beside passages.db): a search maps them from disk
    instead of reading ~200,000 rows from SQLite, and processes share the pages."""
    import numpy as np
    rows = pc.execute("SELECT id, v FROM pvec WHERE model=? ORDER BY id", (model,)).fetchall()
    if not rows:
        return
    mat = np.frombuffer(b"".join(r[1] for r in rows), dtype=np.float32).reshape(len(rows), -1).astype(np.float16)
    _, mat_f, ids_f = _files(model)
    tmp_m, tmp_i = mat_f.with_suffix(".tmp.npy"), ids_f.with_suffix(".tmp.npy")
    np.save(tmp_m, mat)
    np.save(tmp_i, np.array([r[0] for r in rows], dtype=np.int64))
    os.replace(tmp_i, ids_f)
    os.replace(tmp_m, mat_f)
    pc.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('exported_model', ?)", (model,))
    pc.commit()


# ------------------------------------------------------------------------------------------------ asking
def _matrix(model):
    _, mat_f, ids_f = _files(model)
    try:
        mtime = os.path.getmtime(mat_f)
    except OSError:
        return None, None
    if _cache["mtime"] != mtime or _cache["model"] != model:
        import numpy as np
        pc = _pcon(model)
        try:
            r = pc.execute("SELECT value FROM meta WHERE key='exported_model'").fetchone()
        finally:
            pc.close()
        if not r or r[0] != model:
            return None, None
        _cache.update(mtime=mtime, model=model, ids=np.load(ids_f), mat=np.load(mat_f, mmap_mode="r"))
    return _cache["ids"], _cache["mat"]


def terms(text, pc=None, n=10):
    """The words of a text that are worth searching for: not stop words, rarest in the index first (a word in every
    other message says nothing), in the order they appear when equally rare. Replaces "the first eight words"."""
    seen, words = set(), []
    for w in re.findall(r"[^\W_][\w\-']{1,}", (text or "").lower()):
        w = w.strip("-'")
        if len(w) > 2 and w not in STOP and w not in seen and not w.isdigit():
            seen.add(w)
            words.append(w)
    if not words:
        return []
    own = pc is None
    pc = pc or (_pcon() if available() else None)
    if pc is None:
        return words[:n]
    try:
        q = ",".join("?" * len(words[:200]))
        df = {r[0]: r[1] for r in pc.execute(f"SELECT term, doc FROM pvocab WHERE term IN ({q})", words[:200])}
    except Exception:
        df = {}
    finally:
        if own:
            pc.close()
    known = [w for w in words if df.get(w)]   # a word nowhere in the index cannot match
    known.sort(key=lambda w: (df.get(w, 0), words.index(w)))
    return known[:n] or words[:n]


def rank_terms(words, n=8):
    """Words ordered rarest in the index first (ties keep their order); words the index never saw go last. For
    relevance.keywords, which took the first n words in text order (review of 14 Dec 2026, DESIGN-MEMORY-REVIEW.md 4.2)."""
    if not words or not available():
        return list(words)[:n]
    pc = _pcon()
    try:
        q = ",".join("?" * len(words[:200]))
        df = {r[0]: r[1] for r in pc.execute(f"SELECT term, doc FROM pvocab WHERE term IN ({q})", list(words[:200]))}
    except Exception:
        return list(words)[:n]
    finally:
        pc.close()
    idx = {w: i for i, w in enumerate(words)}
    return sorted(words, key=lambda w: (0 if df.get(w) else 1, df.get(w, 0), idx[w]))[:n]


def _fts(pc, words, k=200):
    """Passages by keyword, best first: any of the words (an entry of several words is an exact phrase)."""
    words = [w.replace('"', "").strip() for w in words]
    words = [w for w in words if w]
    if not words:
        return []
    q = " OR ".join(f'"{w}"' for w in words)
    try:
        return [r[0] for r in pc.execute("SELECT rowid FROM pfts WHERE pfts MATCH ? ORDER BY bm25(pfts) LIMIT ?", (q, k))]
    except sqlite3.OperationalError:
        return []


def _dense(q, model, k=200, min_sim=0.3):
    ids, mat = _matrix(model)
    if mat is None:
        return []
    v = _vectors([q], model, EMBED[model]["q"])
    if v is None:
        return []
    import numpy as np
    q = v[0].astype(np.float32)
    with np.errstate(all="ignore"):   # numpy 2.0 on macOS Accelerate warns "divide by zero in matmul" on clean unit vectors
        sims = np.concatenate([np.asarray(mat[i:i + 50000], dtype=np.float32) @ q for i in range(0, mat.shape[0], 50000)])
    top = np.argpartition(-sims, min(k, len(sims) - 1))[:k] if len(sims) > k else np.arange(len(sims))
    top = top[np.argsort(-sims[top])]
    return [int(ids[i]) for i in top if sims[i] >= min_sim]


def _item_of(con, ref):
    m = re.match(r"(?:e|c|ev|sp|kb|lf)-(\d+)$", ref or "")
    if m:
        return int(m.group(1))
    m = re.match(r"m-(\d+)$", ref or "")
    if m:
        r = con.execute("SELECT note_item_id FROM meetings WHERE id=?", (int(m.group(1)),)).fetchone()
        return r[0] if r else None
    return None


def entities_in(con, text):
    """{(type, id)} for the people, companies and bets a question names: full names, bet names, company names of four
    or more letters (word boundaries). The first-name rule stays with the linker; a question's first name is ambiguous."""
    low = f" {(text or '').lower()} "
    found = set()
    for pid, name in con.execute("SELECT id, name FROM people WHERE is_me=0 AND COALESCE(active,1)=1"):
        if name and len(name) > 4 and re.search(rf"(?<!\w){re.escape(name.lower())}(?!\w)", low):
            found.add(("person", pid))
    for iid, name, slug in con.execute("SELECT id, name, slug FROM initiatives WHERE COALESCE(active,1)=1"):
        for n in {name or "", (slug or "").replace("-", " ")}:
            if len(n) > 3 and re.search(rf"(?<!\w){re.escape(n.lower())}(?!\w)", low):
                found.add(("initiative", iid))
    for oid, name in con.execute("SELECT id, name FROM orgs WHERE merged_into IS NULL AND length(name) >= 4"):
        if re.search(rf"(?<!\w){re.escape(name.lower())}(?!\w)", low):
            found.add(("org", oid))
    return found


def records(con, q, k=20, kinds=None, about=(), since=None, until=None, rerank=False, explain=False, passages=1, phrases=()):
    """The records that best answer q, best first: [{kind, ref, title, ts, url, sub, snippet, score}]. `about`: (type, id)
    pairs the caller is asking about (a pack's person, company or bet), lifted like the ones the question names. Falls back
    to the record-level search when the passage index is not built. `rerank`: reorder the top 40 with the installed reranker
    (the chat's search only: about 3 s a search). `since`/`until`: only records dated between them; `phrases`: exact words
    that count most; `passages`: how many of a record's best passages come back (as "passages", with "people"). Reads
    only; never downloads."""
    from . import entities, search
    model = active_model(con)
    if not _files(model)[0].exists():
        return [dict(r, snippet=re.sub(r"[\x02\x03]", "", r.get("snippet") or "")) for r in search.search(con, q, limit=k, kinds=kinds)["results"]]
    pc = _pcon(model)
    try:
        words = terms(q, pc, n=12)
        deep = 200 if k <= 100 else 900   # a caller that filters what comes back needs more to filter
        lists = []
        lists.append(("keyword", _fts(pc, words, deep)))
        if phrases:
            lists.append(("exact", _fts(pc, phrases, deep)))
        try:
            lists.append(("meaning", _dense(q, model, deep)))
        except Exception:
            pass
        pid_rec = {}
        want = {pid for _, ids in lists for pid in ids}
        if want:
            for chunk in [list(want)[i:i + 900] for i in range(0, len(want), 900)]:
                for r in pc.execute(f"SELECT id, kind, ref FROM passages WHERE id IN ({','.join('?' * len(chunk))})", chunk):
                    pid_rec[r["id"]] = (r["kind"], r["ref"])
        score, best = {}, {}
        for name, ids in lists:
            rank = 0
            seen = set()
            for pid in ids:
                rec = pid_rec.get(pid)
                if not rec or rec in seen:
                    continue
                seen.add(rec)
                score[rec] = score.get(rec, 0.0) + (2.0 if name == "exact" else 1.0) / (60 + rank)
                rank += 1
            for pid in ids:   # a record's best passages, those that hold the exact words first
                rec = pid_rec.get(pid)
                if rec:
                    best.setdefault(rec, {}).setdefault(name, []).append(pid)
        try:   # the record-level search: titles, people, trigram matches (Japanese), the user's own ranking rules
            for rank, r in enumerate(search.search(con, q, limit=60, kinds=kinds)["results"]):
                rec = (r["kind"], r["ref"])
                score[rec] = score.get(rec, 0.0) + 1.0 / (60 + rank)
        except Exception:
            pass
        if kinds:
            score = {r: s for r, s in score.items() if r[0] in kinds}
        if not score:
            return []
        meta = {}
        recs = list(score)
        for chunk in [recs[i:i + 400] for i in range(0, len(recs), 400)]:
            cond = " OR ".join("(kind=? AND ref=?)" for _ in chunk)
            for r in pc.execute(f"SELECT * FROM recs WHERE {cond}", [x for rec in chunk for x in rec]):
                meta[(r["kind"], r["ref"])] = dict(r)
        if since:
            score = {r: s for r, s in score.items() if (meta.get(r, {}).get("ts") or "") >= since}
        if until:
            score = {r: s for r, s in score.items() if (meta.get(r, {}).get("ts") or "").replace(" ", "T") <= until}
        # the people, companies and bets the question names or the caller is about: their linked records rise
        ents = set(about or ()) | entities_in(con, q)
        if ents:
            items = {}
            for rec in score:
                iid = _item_of(con, rec[1])
                if iid:
                    items.setdefault(iid, []).append(rec)
            if items:
                ids = list(items)
                conds = " OR ".join("(m.entity_type=? AND m.entity_id=?)" for _ in ents)
                args = [x for e in ents for x in e]
                for chunk in [ids[i:i + 400] for i in range(0, len(ids), 400)]:
                    sql = (f"SELECT DISTINCT m.ref_id FROM mentions m WHERE m.ref_type='item' AND m.ref_id IN ({','.join('?' * len(chunk))}) "
                           f"AND ({conds}) AND {entities.shown_sql('m')}")
                    for (iid,) in con.execute(sql, [*chunk, *args]):
                        for rec in items.get(iid, []):
                            score[rec] *= 1.35
            for t, i in ents:   # the person, bet or company record itself
                ref = {"person": f"p-{i}", "initiative": f"i-{i}"}.get(t)
                if ref and (("person" if t == "person" else "initiative"), ref) in score:
                    score[("person" if t == "person" else "initiative", ref)] *= 1.2
        now = datetime.now(timezone.utc)
        for rec in score:   # recent material a little higher (a half-life of about three months)
            ts = (meta.get(rec, {}).get("ts") or "")[:19]
            try:
                age = (now - datetime.fromisoformat(ts).replace(tzinfo=timezone.utc)).days if ts else 400
            except ValueError:
                age = 400
            score[rec] *= 1 + 0.15 * math.exp(-max(age, 0) / 90)
        order = sorted(score, key=lambda r: -score[r])[: max(k, 40)]
        top = {}
        for rec in order:   # the lists take turns: the exact words, then keyword, then meaning
            ls = [best.get(rec, {}).get(n) or [] for n in ("exact", "keyword", "meaning")]
            ids = [x[i] for i in range(passages) for x in ls if i < len(x)]
            top[rec] = list(dict.fromkeys(ids))[:max(1, passages)]
        texts, bp = {}, [i for ids in top.values() for i in ids]
        for chunk in [bp[i:i + 400] for i in range(0, len(bp), 400)]:
            for r in pc.execute(f"SELECT id, text FROM passages WHERE id IN ({','.join('?' * len(chunk))})", chunk):
                texts[r["id"]] = r["text"].split("\n", 1)[-1]
        snip = {rec: texts.get(ids[0], "") for rec, ids in top.items() if ids}
        if rerank:
            order = _rerank(con, q, order, snip, meta) or order
        out = []
        for rec in order[:k]:
            m = meta.get(rec, {})
            row = {"kind": rec[0], "ref": rec[1], "title": m.get("title") or "", "ts": m.get("ts") or "", "url": m.get("url") or "",
                   "sub": m.get("sub") or "", "snippet": snip.get(rec, ""), "score": round(score[rec], 5)}
            if passages > 1:
                row.update(passages=[texts[i] for i in top.get(rec, []) if texts.get(i)], people=m.get("people") or "")
            if explain:
                row["terms"] = words
            out.append(row)
        return out
    finally:
        pc.close()


def _rerank(con, q, order, snip, meta, n=40):
    """Reorder the top n with a cross-encoder, when the user installed one (settings retrieve_rerank_model)."""
    name = _setting(con, "retrieve_rerank_model")
    if name not in RERANK:
        return None
    with _lock:
        if _cache["rr"] is None or _cache["rr"][0] != name:
            if time.time() - _cache["tried"] < 300 and _cache["rr"] is None:
                return None
            _cache["tried"] = time.time()
            try:
                from fastembed.rerank.cross_encoder import TextCrossEncoder
                _cache["rr"] = (name, TextCrossEncoder(model_name=name, cache_dir=str(MODELS_DIR), local_files_only=True))
            except Exception:
                return None
        model = _cache["rr"][1]
    top = order[:n]
    docs = [f"{meta.get(r, {}).get('title') or ''}\n{snip.get(r, '')}" for r in top]
    try:
        s = list(model.rerank(q, docs))
    except Exception:
        return None
    ranked = [r for _, r in sorted(zip(s, top), key=lambda x: -x[0])]
    return ranked + order[n:]


def download_models(con, embed=None, rerank=None, log=print):
    """Fetch the chosen models into Application Support/Assist/models (only on the user's request: they are large) and
    select them. A new embedding model is built in its own index by the next syncs (about four hours for
    multilingual-e5-large on this Mac); searches keep the current index until it is complete (active_model)."""
    if embed:
        if embed not in EMBED:
            raise SystemExit(f"unknown embedding model {embed}")
        log(f"downloading {embed} …")
        if _embedder(embed, download=True) is None:
            raise SystemExit("download failed")
        con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('retrieve_embed_model', ?)", (embed,))
    if rerank:
        if rerank not in RERANK:
            raise SystemExit(f"unknown reranker {rerank}")
        log(f"downloading {rerank} …")
        from fastembed.rerank.cross_encoder import TextCrossEncoder
        TextCrossEncoder(model_name=rerank, cache_dir=str(MODELS_DIR))
        con.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('retrieve_rerank_model', ?)", (rerank,))
    con.commit()


def status():
    """For the Sources and Agents pages: how big the index is and when it was synced."""
    if not available():
        return {"built": False}
    model, chosen = active_model(), model_name()
    pc = _pcon(model)
    try:
        return {"built": True, "model": model, "building": chosen if chosen != model else None,
                "passages": pc.execute("SELECT COUNT(*) FROM passages").fetchone()[0],
                "records": pc.execute("SELECT COUNT(*) FROM recs").fetchone()[0],
                "synced": (pc.execute("SELECT value FROM meta WHERE key='synced'").fetchone() or [None])[0]}
    finally:
        pc.close()
