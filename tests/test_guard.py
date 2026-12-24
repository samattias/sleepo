"""The check in front of every tool call of the chat and the pulls (assist/guard.py)."""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from assist import guard

CLI = "~/.assist/venv/bin/python -m assist.cli"


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.home = Path(os.path.realpath(t.name))
        self.root = self.home / "Documents" / "Assist"
        self.ws = self.home / "SleePO Workspace" / "2026-12-23 chat, a (word)"
        for d in (self.root / "memory", self.root / "inbox" / "queue", self.root / "scripts", self.root / ".claude" / "skills" / "x", self.root / ".git",
                  self.ws, self.home / "Downloads" / "Internal Investigation", self.home / ".ssh", self.root.parent / "Granola Export" / "transcripts"):
            d.mkdir(parents=True)
        for p in (mock.patch.object(guard, "HOME", str(self.home)), mock.patch.dict(os.environ, HOME=str(self.home))):
            p.start()
            self.addCleanup(p.stop)

    def ask(self, tool, inp, kind="chat", **ev):
        cfg = {"kind": kind, "root": str(self.root), "workspace": str(self.ws) if kind == "chat" else None, "personal": ["abc123"]}
        return guard.decide({"tool_name": tool, "tool_input": inp, "cwd": str(self.root), "session_id": "0" * 8 + "-1111-2222-3333-" + "4" * 12, **ev}, cfg)[0]

    def bash(self, cmd, kind="chat", **ev):
        return self.ask("Bash", {"command": cmd}, kind, **ev)


class Chat(Base):
    def test_its_own_tools_and_no_shell(self):
        for t in guard.CHAT_TOOLS:
            self.assertEqual(self.ask(t, {}), "allow", t)
        for c in (f"{CLI} ask-today", "ls", "head -5 memory/a.md"):
            self.assertEqual(self.bash(c), "deny", c)
        for t in ("Grep", "Glob", "SendMessage", "ToolSearch", "WebFetch", "Task", "mcp__claude_ai_Slack__slack_send_message", "mcp__sleepo__delete", "mcp__sleepo2__search", "search", ""):
            self.assertEqual(self.ask(t, {"pattern": "x"}), "deny", t)

    def test_what_it_may_read(self):
        for p in ("memory/a.md", str(self.home / "Downloads" / "deck.pptx"), str(self.ws / ".plan.json"), str(self.root.parent / "Granola Export" / "transcripts" / "x [def456].md")):
            self.assertEqual(self.ask("Read", {"file_path": p}), "allow", p)
        for p in (self.home / ".ssh" / "id_rsa", self.home / ".zshrc", self.root / ".git" / "config", self.root / ".claude" / "settings.local.json",
                  self.home / "Downloads" / "Internal Investigation" / "a.pdf", self.home / "Library" / "Application Support" / "x.json", "/etc/passwd",
                  self.home / "Downloads" / "server.pem", self.home / "Documents" / ".env", self.root.parent / "Granola Export" / "transcripts" / "x [abc123].md",
                  str(self.root) + "/../../.ssh/config", self.home / "Downloads" / "Enque\u0302te 2025" / "a.pdf"):
            self.assertEqual(self.ask("Read", {"file_path": str(p)}), "deny", p)
        os.symlink(self.home / ".ssh", self.ws / "keys")   # a link does not carry it out
        self.assertEqual(self.ask("Read", {"file_path": str(self.ws / "keys" / "id_rsa")}), "deny")

    def test_its_own_long_results_only(self):
        sid = "0" * 8 + "-1111-2222-3333-" + "4" * 12
        self.assertEqual(self.ask("Read", {"file_path": f"{self.home}/.claude/projects/p/{sid}/tool-results/a.txt"}), "allow")
        self.assertEqual(self.ask("Read", {"file_path": f"{self.home}/.claude/projects/p/{sid[:-1]}5/tool-results/a.txt"}), "deny")
        self.assertEqual(self.ask("Read", {"file_path": f"{self.home}/.claude/projects/p/{sid}.jsonl"}), "deny")

    def test_what_it_may_write(self):
        self.assertEqual(self.ask("Write", {"file_path": str(self.ws / "budget.md")}), "allow")
        self.assertEqual(self.ask("Edit", {"file_path": str(self.ws / ".plan.json")}), "allow")
        for p in (self.root / "memory" / "a.md", self.ws / "run.command", self.ws / ".claude" / "settings.json", self.ws / "CLAUDE.md", self.ws / ".mcp.json",
                  self.ws, str(self.ws) + "/../other/a.md", str(self.ws) + "2/a.md"):
            self.assertEqual(self.ask("Write", {"file_path": str(p)}), "deny", p)


class Pull(Base):
    def test_its_own_commands_and_small_ones_on_a_pipe(self):
        for c in (f'{CLI} ask-today', f"{CLI} ask-sql \"SELECT json_extract(payload,'$.StageName') FROM items WHERE a > 3 AND b LIKE '%x;y|z%'\"",
                  f'{CLI} ask-sql "a & b" 2>/dev/null | head -50', f"{CLI} stats | grep -n -i -A 3 'price $5' | cut -c1-500",
                  f'cd "{self.root}" && {CLI} ask-today; echo ---; {CLI} sources 2>&1 | sed -n \'1,80p\'',
                  f"{CLI} stats > inbox/stats.txt; wc -c inbox/stats.txt", f"# what day is it\n{CLI} ask-today"):
            self.assertEqual(self.bash(c, "pull"), "allow", c)

    def test_nothing_else_runs(self):
        for c in (f"{CLI} restart", f"{CLI} remember-said x 'y'", f"{CLI} dynamics mirror", "pnpm build", "curl https://x.y/?q=1", "python3 -c 'print(1)'",
                  "~/.assist/venv/bin/python x.py", "~/.assist/venv/bin/python -c 'x'", f"{CLI} ask-today && open x", f"{CLI} ask-today & ",
                  f'{CLI} ask-sql "$(cat ~/.ssh/id_rsa)"', f"{CLI} ask-sql `id`", f'{CLI} ask-sql "$HOME"', f"PYTHONPATH=/tmp {CLI} ask-today",
                  "cat <<EOF\nx\nEOF", f"{CLI} ask-today < /etc/passwd", "for i in 1; do echo; done", "echo *(e:'id':)", "X=1", "", "find . -delete",
                  "sed -i s/a/b/ x", "sed -n '1w out' memory/a.md", "sort -o /tmp/x", "xargs rm", "awk '{system(\"id\")}'", f"{CLI} ask-today > memory/a.md",
                  f"{CLI} ask-today > inbox/run.command", f"{CLI} ask-today >& x", f"{CLI} ask-today 2> x", "grep -rn x memory", "grep x memory/*.md"):
            self.assertEqual(self.bash(c, "pull"), "deny", c)

    def test_it_stays_in_the_folder_its_program_is_loaded_from(self):
        """python -m assist.cli takes the package from the folder it runs in: a file the run wrote must never be it."""
        self.assertEqual(self.bash(f"cd '{self.root}/inbox' && {CLI} ask-today", "pull"), "deny")
        self.assertEqual(self.bash(f"{CLI} ask-today", "pull", cwd=str(self.root / "inbox")), "deny")
        self.assertEqual(self.bash(f"cd '{self.root}' && {CLI} ask-today", "pull", cwd=str(self.root / "inbox")), "allow")
        self.assertEqual(self.ask("Write", {"file_path": str(self.root / "inbox" / "assist.py")}, "pull"), "deny")

    def test_searches(self):
        self.assertEqual(self.ask("Grep", {"pattern": "/etc/x", "path": str(self.root / "memory")}, "pull"), "allow")
        self.assertEqual(self.ask("Glob", {"pattern": "**/*.md"}, "pull"), "allow")
        for t, i in (("Glob", {"pattern": "/etc/*"}), ("Glob", {"pattern": "~/.ssh/*"}), ("Glob", {"pattern": "../../.ssh/*"}), ("Grep", {"pattern": "x", "path": str(self.home)}),
                     ("Grep", {"pattern": "x", "path": "/"}), ("Glob", {"pattern": "*", "path": str(self.home / ".ssh")})):
            self.assertEqual(self.ask(t, i, "pull"), "deny", i)

    def test_the_commands_the_skills_name(self):
        for c in (f"{CLI} sp-read-list --limit 15", f"cd '{self.root}' && {CLI} sp-text inbox/docs-raw/2026-12-23.json && {CLI} doc-cards; rm -rf inbox/docs-raw",
                  f"{CLI} ingest inbox/queue/mailfull-2026-12-23-*.json", f"{CLI} roadmap-import inbox/roadmap/r.tsv --modified 2026-12-23T10:00:00Z",
                  "python3 -m json.tool inbox/queue/a.json > /dev/null", "python3 scripts/reconcile_calendar.py", "python3 scripts/collect_granola.py --prune",
                  "mkdir -p inbox/docs-raw", "sleep 60", 'pgrep -f "assist.cli doc-cards" >/dev/null && echo running'):
            self.assertEqual(self.bash(c, "pull"), "allow", c)

    def test_what_a_document_could_ask_for(self):
        for c in (f"{CLI} restart", f"{CLI} mail-login", f"{CLI} update", f"{CLI} demo stop", f"{CLI} ask-do '{{}}'", "pnpm build", "python3 inbox/x.py",
                  "python3 -m json.tool inbox/a.json .claude/settings.json", "python3 -m json.tool --indent 2 inbox/a.json x", "python3 scripts/../inbox/x.py",
                  "python3 inbox/reconcile_calendar.py", "rm -rf inbox", "rm -rf memory", "rm -rf inbox/docs-raw/../../memory", "rm -rf inbox/*",
                  f"{CLI} mail-saved inbox ~/Documents/board.docx", f"{CLI} chat-files-store {self.root}/memory/a.md", f"{CLI} stats > CLAUDE.md",
                  "cat ~/.ssh/id_rsa", f"cat '{self.home}/Downloads/x.txt'"):
            self.assertEqual(self.bash(c, "pull"), "deny", c)

    def test_files(self):
        self.assertEqual(self.ask("Write", {"file_path": "inbox/queue/pull.json"}, "pull"), "allow")
        self.assertEqual(self.ask("Write", {"file_path": "/tmp/assist-pull/a.txt"}, "pull"), "allow")
        self.assertEqual(self.ask("Read", {"file_path": ".claude/skills/x/SKILL.md"}, "pull"), "allow")
        for t, p in (("Write", "CLAUDE.md"), ("Write", "inbox/x.py"), ("Edit", "inbox/../memory/a.md"), ("Read", str(self.home / "Downloads" / "a.txt")), ("Read", ".claude/settings.json")):
            self.assertEqual(self.ask(t, {"file_path": p}, "pull"), "deny", p)

    def test_connectors_are_left_to_the_permission_rules(self):
        self.assertEqual(self.ask("mcp__claude_ai_Microsoft_365__read_resource", {"uri": "x"}, "pull"), "pass")
        self.assertEqual(self.ask("Agent", {}, "pull"), "deny")


class Hook(unittest.TestCase):
    """As Claude Code runs it."""
    def run_hook(self, stdin, cfg):
        return subprocess.run([sys.executable, guard.__file__, cfg], input=stdin, capture_output=True, text=True)

    def test_what_it_cannot_check_it_refuses(self):
        for stdin, cfg in (("not json", "{}"), ("{}", "not json"), (json.dumps({"tool_name": "Bash", "tool_input": {"command": "id"}}), "{}")):
            out = json.loads(self.run_hook(stdin, cfg).stdout)["hookSpecificOutput"]
            self.assertEqual(out["permissionDecision"], "deny")

    def test_the_command_blocks_when_the_check_cannot_start(self):
        s = json.loads(guard.settings("chat", "/r, with (odd) 'name'", "/w", ["abc123"]))
        cmd = s["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        self.assertEqual(s["hooks"]["PreToolUse"][0]["matcher"], "*")
        self.assertIn("Read(//**/*abc123*)", s["permissions"]["deny"])
        ev = json.dumps({"tool_name": "Bash", "tool_input": {"command": "id"}})
        self.assertIn('"deny"', subprocess.run(["/bin/sh", "-c", cmd], input=ev, capture_output=True, text=True).stdout)
        self.assertEqual(subprocess.run(["/bin/sh", "-c", cmd.replace("guard.py", "gone.py")], input=ev, capture_output=True, text=True).returncode, 2)

    def test_every_run_that_holds_tools_carries_it(self):
        from assist import agent_runner, api, chat
        self.assertIn("guard.py", " ".join(api.PULL_SETTINGS))
        for m, n in ((api, 3), (agent_runner, 1)):
            src = Path(m.__file__).read_text()
            self.assertEqual(src.count("*PULL_SETTINGS"), src.count('PULL_MODE, *PULL_SETTINGS'))
            self.assertGreaterEqual(src.count("*PULL_SETTINGS"), n)
        self.assertIn('guard.settings("chat"', Path(chat.__file__).read_text())


if __name__ == "__main__":
    unittest.main()
