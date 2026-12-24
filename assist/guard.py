"""Claude Code PreToolUse hook that decides what a run holding tools may do: the in-app chat (assist/chat.py) and the pulls
(assist/api.py, assist/agent_runner.py). Both read text written by others, so what they may run, read and write is a list
kept here, checked before every tool call; anything else is refused with the reason, which the model reads.

Why a hook (review of 23 Dec 2026): a run needs the project's settings to load CLAUDE.md and the skills, and those settings
also carry what the user allowed in their own terminal: every `assist.cli` command, and `pnpm build`, which runs any script.
A rule on the command line cannot take that back; a hook's "deny" can. Read, Glob and Grep had no limit at all, and the
pulls' `json.tool *` could write over any file (its second argument is an output file).

- chat: SleePO's own tools (CHAT_TOOLS, assist/toolbox.py) and no shell since 24 Dec 2026; Read where SleePO reads (Downloads,
  Desktop, Documents, OneDrive, the workspaces), never keys, hidden files, folders of HR cases or a personal meeting's
  transcript; Write and Edit only in the conversation's workspace.
- pull: the assist.cli commands the pull skills name; reads this folder and what the run itself saved; writes only under
  inbox/ and the scratch folder. Connector tools are left to the run's own permission rules.

If it cannot run, the call is blocked: settings() ends its command with "|| exit 2", which Claude Code reads as a refusal.
Standalone and stdlib only: it runs once per tool call, inside Claude Code. Tests: tests/test_guard.py.
"""
import json
import os
import re
import sys

HOME = os.path.expanduser("~")
# the chat's tools by name, not by prefix: another server that calls itself "sleepo" adds nothing (kept in step by tests/test_toolbox.py)
CHAT_TOOLS = {f"mcp__sleepo__{t}" for t in (
    "search", "read", "thread", "person", "company", "calendar", "files", "tasks", "bets", "pipeline", "sql", "open_link", "sharepoint", "code",
    "review", "copy_file", "make_file", "do_on_mac")}
# what the pull skills and prompts name (mail-full, docs-read, salesforce, /brief's Gather, the roadmap, Jira and shared files)
PULL_CLI = {"mail-window", "mail-saved", "ingest", "sp-read-list", "sp-text", "doc-cards", "sf-bundle", "sf-closed", "sf-accounts", "calendar-local",
            "calendar-merge", "sync-granola", "link", "tickets-todo", "tickets-import", "roadmap-status", "roadmap-import", "chat-files-store",
            "stats", "sources", "ask-sql", "ask-today", "--help"}
PULL_SCRIPTS = {"collect_granola.py", "reconcile_calendar.py"}
SCRATCH = "/private/tmp/assist-pull"
RAW = {"inbox/salesforce-raw", "inbox/docs-raw"}   # raw exports a pull deletes when it is done
PRIVATE = re.compile("investigation|enqu(e\u0302?|\u00ea)te", re.I)   # chat_tools.EXCLUDED
SECRET = re.compile(r"(^|/)(id_(rsa|dsa|ecdsa|ed25519)\b|credentials?(\.|$)|secrets?(\.|$)|token(s)?(\.|$)|auth\.json$)|\.(pem|key|p12|pfx|keychain(-db)?|kdbx|ovpn|mobileprovision)$", re.I)
CODE = {"py", "sh", "zsh", "bash", "command", "tool", "terminal", "js", "mjs", "cjs", "ts", "rb", "pl", "php", "applescript", "scpt", "workflow", "plist",
        "app", "pkg", "dmg", "webloc", "inetloc", "fileloc", "url", "shortcut", "mobileconfig", "jar", "so", "dylib", "pth"}
STEER = {"claude.md", "claude.local.md", "agents.md", "package.json", "makefile"}   # files that tell a tool what to do


# ---------------------------------------------------------------- paths

def real(path, cwd):
    p = os.path.expanduser(str(path))
    return os.path.realpath(p if os.path.isabs(p) else os.path.join(cwd, p))


def inside(p, root):
    root = os.path.realpath(root)
    return p == root or p.startswith(root.rstrip("/") + "/")


def _own_output(p, ev):
    """A long result Claude Code saved for this very session (tool-results), or its background task's output."""
    sid = str(ev.get("session_id") or "")
    if not re.fullmatch(r"[0-9a-f-]{30,40}", sid):
        return False
    return bool(re.fullmatch(re.escape(os.path.realpath(HOME)) + r"/\.claude/projects/[^/]+/" + sid + r"/tool-results(/[^/]+)*", p)
                or re.fullmatch(r"/private/tmp/claude-\d+/[^/]+/" + sid + r"/tasks(/[^/]+)*", p))


def may_read(path, ev, cfg):
    """None when a file or folder may be read or searched, else why not."""
    p = real(path, ev.get("cwd") or cfg["root"])
    if _own_output(p, ev):
        return None
    if PRIVATE.search(p):
        return "That folder is private: SleePO never reads it."
    ws = cfg.get("workspace")
    roots = [cfg["root"], os.path.join(os.path.dirname(cfg["root"]), "Granola Export")]
    if cfg["kind"] == "chat":
        roots += [os.path.join(HOME, d) for d in ("Downloads", "Desktop", "Documents", "SleePO Workspace", "Library/CloudStorage")]
    else:
        roots += [SCRATCH]
    root = next((r for r in roots if inside(p, r)), None)
    if not root:
        return "Outside the folders SleePO reads (Downloads, Desktop, Documents, OneDrive and its workspaces)." if cfg["kind"] == "chat" else \
            "A pull reads only SleePO's folder, its scratch folder and what it saved itself."
    rel = p[len(os.path.realpath(root)):]
    skills = cfg["kind"] == "pull" and inside(p, os.path.join(cfg["root"], ".claude", "skills"))
    if any(x.startswith(".") for x in rel.split("/") if x) and not skills and not (ws and inside(p, ws)):
        return "Hidden files hold settings and keys: not readable here."
    if SECRET.search(p):
        return "That looks like a key or a password file: not readable here."
    if "Granola Export" in p and any(s and s in os.path.basename(p) for s in cfg.get("personal") or []):
        return "That is a personal meeting: out of scope by design."
    return None


def may_write(path, ev, cfg):
    p = real(path, ev.get("cwd") or cfg["root"])
    if cfg["kind"] == "chat":
        roots, where = [cfg["workspace"]] if cfg.get("workspace") else [], "this conversation's workspace folder"
    else:
        roots, where = [os.path.join(cfg["root"], "inbox"), SCRATCH], "inbox/ and /tmp/assist-pull"
    root = next((r for r in roots if inside(p, r) and p != os.path.realpath(r)), None)
    if not root:
        return f"Files are written only in {where}."
    parts = [x.lower() for x in p[len(os.path.realpath(root)):].split("/") if x]
    if any(x.startswith(".") for x in parts[:-1]) or parts[-1] in STEER or re.match(r"\.(mcp|claude|git|vscode|npmrc|env)", parts[-1]):
        return "That file would steer another tool: not written here."
    if parts[-1].rsplit(".", 1)[-1] in CODE and "." in parts[-1].lstrip("."):
        return "Scripts and programs are never written here: documents, text and data only."
    return None


# ---------------------------------------------------------------- shell commands

class Bad(ValueError):
    pass


def split(cmd):
    """([[word, …], …], [file written to, …]): the simple commands of a line, or Bad for anything that expands, substitutes,
    reads from a redirect or groups. Words keep a marker for an unquoted glob, so a file argument with one can be refused."""
    out, words, cur, have, glob, i, n = [], [], "", False, False, 0, len(cmd)
    outs, to_file = [], False

    def word():
        nonlocal cur, have, glob, to_file
        if have and to_file:
            if glob:
                raise Bad("a pattern as the file to write")
            outs.append(cur)
            to_file = False
        elif have:
            words.append((cur, glob))
        cur, have, glob = "", False, False

    def end():
        nonlocal words
        word()
        if to_file:
            raise Bad("a redirect to nothing")
        if words:
            out.append(words)
        words = []
    while i < n:
        c = cmd[i]
        if c == "\\":
            if i + 1 < n and cmd[i + 1] == "\n":
                i += 2
                continue
            if i + 1 >= n:
                raise Bad("a trailing backslash")
            cur, have, i = cur + cmd[i + 1], True, i + 2
        elif c == "'":
            j = cmd.find("'", i + 1)
            if j < 0:
                raise Bad("an open quote")
            cur, have, i = cur + cmd[i + 1:j], True, j + 1
        elif c == '"':
            i, have = i + 1, True
            while i < n and cmd[i] != '"':
                if cmd[i] == "\\" and i + 1 < n:
                    cur += cmd[i + 1] if cmd[i + 1] in '"\\$`' else "" if cmd[i + 1] == "\n" else cmd[i:i + 2]
                    i += 2
                    continue
                if cmd[i] == "`" or (cmd[i] == "$" and i + 1 < n and re.match(r"[A-Za-z0-9_({\[?!@*#$-]", cmd[i + 1])):
                    raise Bad("$ or ` inside double quotes (use single quotes)")
                cur += cmd[i]
                i += 1
            if i >= n:
                raise Bad("an open quote")
            i += 1
        elif c in " \t":
            word()
            i += 1
        elif c in ";\n":
            end()
            i += 1
        elif c == "|" or cmd[i:i + 2] == "&&":
            end()
            i += 2 if cmd[i:i + 2] in ("&&", "||") else 1
        elif c == "#" and not have:
            j = cmd.find("\n", i)
            i = n if j < 0 else j
        elif c in "<>&" or (c in "12" and not have and i + 1 < n and cmd[i + 1] == ">"):
            m = re.match(r"(?:2>&1|[12]?>\s*/dev/null|&>\s*/dev/null)(?=$|[\s;|&])", cmd[i:])
            w = re.match(r">>?(?![>&(|])", cmd[i:])
            if not m and not w:
                raise Bad("a heredoc, an input redirect or a background job")
            word()
            if to_file:
                raise Bad("a redirect to nothing")
            to_file, i = not m, i + (m or w).end()
        elif c in "`$(){}":
            raise Bad(f"“{c}”: no substitution, variable, group or loop")
        else:
            if c in "*?[":
                glob = True
            cur, have, i = cur + c, True, i + 1
    end()
    return out, outs


def _filter(w, ev, cfg):
    """None when a small command on a pipe or a readable file is fine, else why not. w = [(word, had an unquoted glob)]."""
    name, args = w[0][0], w[1:]
    files, words = [], [a for a, _ in args]
    if name in ("head", "tail"):
        k = 0
        while k < len(words):
            a = words[k]
            if a in ("-n", "-c") and k + 1 < len(words) and re.fullmatch(r"[+-]?\d+", words[k + 1]):
                k += 2
            elif re.fullmatch(r"-(\d+|[nc][+-]?\d+|q)", a):
                k += 1
            elif a.startswith("-"):
                return f"{name} {a} is not allowed here."
            else:
                files.append(args[k])
                k += 1
    elif name in ("wc", "cat", "ls"):
        for a in args:
            if re.fullmatch(r"-[A-Za-z0-9]+", a[0]):
                continue
            files.append(a)
        if name == "ls" and not files:
            files = [(".", False)]
    elif name == "cut":
        if not all(re.fullmatch(r"-[cdfsb].*", a) or (k and words[k - 1] in ("-c", "-d", "-f", "-b")) for k, a in enumerate(words)):
            return "cut works on what is piped into it."
    elif name in ("sort", "uniq", "tr"):
        ok = {"sort": r"-[rnufhVb]+|-k\S+|-t.?", "uniq": r"-[cdui]+", "tr": r"-[dsc]+|[^-].*"}[name]
        for k, a in enumerate(words):
            if not re.fullmatch(ok, a, re.S) and not (name == "sort" and k and words[k - 1] in ("-k", "-t")):
                return f"{name} works on what is piped into it."
    elif name == "grep":
        pat, k = False, 0
        while k < len(words):
            a = words[k]
            if a in ("-A", "-B", "-C", "-m") and k + 1 < len(words) and words[k + 1].isdigit():
                k += 2
            elif a == "-e" and k + 1 < len(words):
                pat, k = True, k + 2
            elif re.fullmatch(r"-[iEFGnvcowhHlqsxaABCm0-9]+|--color=never|--no-filename", a):
                k += 1
            elif a.startswith("-") and len(a) > 1:
                return f"grep {a} is not allowed here: use the Grep tool to search a folder."
            elif not pat:
                pat, k = True, k + 1
            else:
                files.append(args[k])
                k += 1
    elif name == "sed":
        script = [a for a in words if not a.startswith("-")][:1]
        flags = [a for a in words if a.startswith("-")]
        rng = r"\s*(\d+|\$)(,(\d+|\$|\+\d+))?p\s*"
        if not script or any(f not in ("-n", "-E") for f in flags) or not (
                re.fullmatch(rng + "(;" + rng + ")*", script[0]) or re.fullmatch(r"s([|/#,@])(?:(?!\1)[^\n])*\1(?:(?!\1)[^\n])*\1[gIip0-9]*", script[0])):
            return "sed may only print a range of lines or replace words in what is piped into it."
        files = [a for a in args if not a[0].startswith("-") and a[0] != script[0]]
    elif name in ("echo", "true", ":"):
        return None
    elif name == "date":
        return None if all(re.fullmatch(r"-u|\+.*", a) for a in words) else "date may only print."
    elif name in ("sleep", "pgrep", "mkdir", "rm"):
        if name == "sleep":
            return None if len(words) == 1 and re.fullmatch(r"\d{1,3}", words[0]) else "sleep takes a number of seconds."
        if name == "pgrep":
            return None if all(re.fullmatch(r"-[fl]+|[\w .-]+", a) for a in words) else "pgrep looks for a name."
        rest = [a for a in words if a not in ("-p", "-r", "-f", "-rf", "-fr")]
        if any(g for _, g in args) or not rest:
            return f"{name} needs exact names."
        rel = [os.path.relpath(real(a, ev.get("cwd") or cfg["root"]), os.path.realpath(cfg["root"])) for a in rest]
        if name == "rm":
            return None if all(r in RAW for r in rel) else "Only inbox/docs-raw and inbox/salesforce-raw may be removed."
        return None if all(r.startswith("inbox/") for r in rel) or all(inside(real(a, cfg["root"]), SCRATCH) for a in rest) else "Folders are made only under inbox/."
    else:
        return f"“{name[:40]}” is not a command this run may use."
    for f, g in files:
        if g:
            return "Name each file exactly (no * or ? in a file name), or use the Glob and Grep tools."
        why = may_read(f, ev, cfg)
        if why:
            return why
    return None


def _python(w, ev, cfg):
    words = [a for a, _ in w]
    venv = os.path.join(HOME, ".assist/venv/bin/python")
    exe = os.path.expanduser(words[0])
    if exe not in (venv, "python3"):
        return "That program may not be run."
    if words[1:3] == ["-m", "assist.cli"]:
        sub = words[3] if len(words) > 3 else ""
        if sub not in PULL_CLI:
            return f"assist.cli {sub or '(nothing)'} is not one of this run's commands: {', '.join(sorted(PULL_CLI))}."
        if sub not in ("ask-sql", "ask-today"):
            for a in words[4:]:   # files a command reads, and some delete when done (mail-saved, chat-files-store)
                if "/" in a and not a.startswith("-"):
                    p = real(a.split("*")[0], ev.get("cwd") or cfg["root"])
                    if not (inside(p, os.path.join(cfg["root"], "inbox")) or inside(p, SCRATCH) or _own_output(p, ev)):
                        return "A pull's commands work on files in inbox/, its scratch folder or what it saved itself."
        return None
    if words[1:3] == ["-m", "json.tool"]:
        return None if len(words) == 4 and not words[3].startswith("-") and not may_read(words[3], ev, cfg) else \
            "json.tool may only check one file (a second name would be written to)."
    if len(words) in (2, 3) and os.path.basename(words[1]) in PULL_SCRIPTS and words[2:] in ([], ["--prune"]) and \
            real(words[1], ev.get("cwd") or cfg["root"]) == os.path.join(os.path.realpath(cfg.get("scripts") or os.path.join(cfg["root"], "scripts")), os.path.basename(words[1])):
        return None
    return "Only SleePO's own commands may be run, not Python."


def may_run(cmd, ev, cfg):
    """None when every part of the command line is on the list, else why not."""
    try:
        parts, outs = split(cmd)
    except Bad as e:
        return f"Not run: it has {e}. Run the commands one by one, with single quotes round text."
    if not parts:
        return "Nothing to run."
    here = dict(ev)
    for f in outs:
        why = may_write(f, ev, cfg)
        if why:
            return why
    for w in parts:
        first = w[0][0]
        if first == "cd":   # only SleePO's folder: "python -m assist.cli" takes the package from the folder it runs in
            if len(w) != 2 or real(w[1][0], here.get("cwd") or cfg["root"]) != os.path.realpath(cfg["root"]):
                return "Stay in SleePO's folder: give full paths instead of cd."
            here["cwd"] = cfg["root"]
            continue
        py = first.endswith("python") or first == "python3"
        if py and os.path.realpath(here.get("cwd") or cfg["root"]) != os.path.realpath(cfg["root"]):
            return f"Run it from SleePO's folder: cd \"{cfg['root']}\" first."
        why = _python(w, here, cfg) if py else _filter(w, here, cfg)
        if why:
            return why
    return None


# ---------------------------------------------------------------- the hook

def decide(ev, cfg):
    """("allow" | "deny" | "pass", why) for one tool call; "pass" leaves it to the run's permission rules."""
    tool, inp = str(ev.get("tool_name") or ""), ev.get("tool_input")
    if not isinstance(inp, dict) or cfg.get("kind") not in ("chat", "pull") or not cfg.get("root"):
        return "deny", "SleePO could not check this call."
    if cfg["kind"] == "chat" and tool in CHAT_TOOLS:
        return "allow", ""   # each checks what it reads and writes itself (assist/toolbox.py)
    if cfg["kind"] == "chat" and tool not in ("Read", "Write", "Edit"):
        why = f"{tool or 'That'} is not available in this run."
    elif tool == "Bash":
        why = may_run(str(inp.get("command") or ""), ev, cfg)
    elif tool == "Read":
        why = may_read(inp.get("file_path") or "", ev, cfg) if inp.get("file_path") else "Which file?"
    elif tool in ("Grep", "Glob"):
        pat = str(inp.get("pattern") or "") if tool == "Glob" else ""
        base = inp.get("path") or ev.get("cwd") or cfg["root"]
        if pat.startswith(("/", "~")):   # an absolute pattern searches from its fixed part, whatever path says
            base = re.split(r"[*?\[{]", pat)[0].rpartition("/")[0] or "/"
        why = "Use a pattern without “..”." if ".." in pat.split("/") or ".." in str(inp.get("glob") or "").split("/") else may_read(base, ev, cfg)
    elif tool in ("Write", "Edit"):
        why = may_write(inp.get("file_path") or "", ev, cfg)
    elif cfg["kind"] == "pull" and (tool.startswith("mcp__") or tool in ("ToolSearch", "Skill")):
        return "pass", ""
    else:
        why = f"{tool} is not available in this run."
    return ("deny", why) if why else ("allow", "")


def main():
    try:
        ev, cfg = json.load(sys.stdin), json.loads(sys.argv[1])
        dec, why = decide(ev, cfg)
    except Exception as e:   # whatever happens, never an unchecked call
        dec, why = "deny", f"SleePO could not check this call ({type(e).__name__})."
    if dec == "pass":
        return
    out = {"hookEventName": "PreToolUse", "permissionDecision": dec}
    if why:
        out["permissionDecisionReason"] = why
    print(json.dumps({"hookSpecificOutput": out}))


def settings(kind, root, workspace=None, personal=(), scripts=None):
    """--settings JSON that puts this hook in front of every tool call of one run, and keeps private files out of its searches
    (a Read rule also hides a file from Grep and Glob)."""
    import shlex
    py = os.path.join(HOME, ".assist/venv/bin/python")
    py = py if os.path.exists(py) else sys.executable
    cfg = {"kind": kind, "root": str(root), "workspace": str(workspace) if workspace else None, "personal": [s for s in personal if s], "scripts": str(scripts) if scripts else None}
    cmd = f"{shlex.quote(py)} {shlex.quote(os.path.abspath(__file__))} {shlex.quote(json.dumps(cfg))} || exit 2"
    deny = [f"Read(//**/{x})" for x in ("*nvestigation*", "*nvestigation*/**", "*NVESTIGATION*", "*NVESTIGATION*/**", "*nquete*/**", "*nquête*/**", ".env", ".env.*", "*.pem", "*.key", ".git/**", ".ssh/**")]
    deny += [f"Read(//**/*{s}*)" for s in cfg["personal"]]
    return json.dumps({"permissions": {"deny": deny},
                       "hooks": {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": cmd, "timeout": 20}]}]}})


if __name__ == "__main__":
    main()
    sys.exit(0)
