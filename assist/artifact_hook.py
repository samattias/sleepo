"""Claude Code PreToolUse hook for ask-open's artifact run (assist/open_link.py): the run may only read the one Claude artifact
SleePO named in ASSIST_ARTIFACT. Allowed: Artifact `read` of that artifact (its page, one or more of its files, with a prompt
for the summary) and `list` of its files; for a Claude Doc, whose text lives in the Docs service and not in its files, the
Claude Docs connector's `read` of that doc and of its tabs (ToolSearch loads it). Refused: every other tool and action
(publish, delete, pin, comments, the database, the connector's writes), another artifact, and saving outside the run's own
folder (`out_dir`).

The run gets no tool by --allowedTools: this hook is what allows each call, so if it cannot run, nothing is allowed
(-p refuses a call no rule allows). Standalone and stdlib only: it runs once per tool call, inside Claude Code.
"""
import json
import os
import re
import sys

ID = re.compile(r"claude\.ai/(?:code/)?artifact/([A-Za-z0-9_-]+)")
DOCS_READ = "mcp__claude_ai_Claude_Docs__read"
KEYS = {"read": {"action", "url", "path", "paths", "prompt", "page"},
        "list": {"action", "url", "scope", "limit", "after"}}


def decide(tool, inp, want):
    """("allow" | "deny", why) for one call."""
    if not isinstance(inp, dict) or not want:
        return "deny", "No artifact named."
    if tool == "ToolSearch":   # only loads a tool's description; every call is still checked here
        return "allow", ""
    if tool == DOCS_READ:
        ref = inp.get("ref") if isinstance(inp.get("ref"), dict) else {}
        if ref.get("object") == "project":
            return ("allow", "") if want in str(ref.get("id") or "") else ("deny", "Only the doc SleePO asked for.")
        if ref.get("object") in ("node", "file") and (inp.get("container") or {}).get("kind") == "project":
            return "allow", ""
        return "deny", "Only the doc and its tabs may be read."
    if tool != "Artifact":
        return "deny", "This run may only read the artifact SleePO named."
    action = inp.get("action") or "publish"
    if action not in KEYS:
        return "deny", f"Only reading is allowed, not {action}."
    m = ID.search(str(inp.get("url") or ""))
    if not m or m.group(1) != want:
        return "deny", "Only the artifact SleePO asked for."
    extra = set(inp) - KEYS[action]
    if extra:
        return "deny", f"Not allowed here: {', '.join(sorted(extra))}."
    if action == "list" and inp.get("scope") != "files":
        return "deny", "Only the artifact's own files may be listed."
    return "allow", ""


def main():
    try:
        ev = json.load(sys.stdin)
    except (ValueError, OSError):
        ev = {}
    dec, why = decide(str(ev.get("tool_name") or ""), ev.get("tool_input"), os.environ.get("ASSIST_ARTIFACT", ""))
    out = {"hookEventName": "PreToolUse", "permissionDecision": dec}
    if why:
        out["permissionDecisionReason"] = why
    print(json.dumps({"hookSpecificOutput": out}))


def settings():
    """--settings JSON that puts this hook in front of every tool call of one run."""
    import shlex
    py = os.path.expanduser("~/.assist/venv/bin/python")
    py = py if os.path.exists(py) else sys.executable
    cmd = f"{shlex.quote(py)} {shlex.quote(os.path.abspath(__file__))}"
    return json.dumps({"hooks": {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": cmd, "timeout": 20}]}]}})


if __name__ == "__main__":
    main()
    sys.exit(0)
