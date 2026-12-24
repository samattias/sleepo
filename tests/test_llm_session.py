"""One model run of several rounds (assist/llm.py Session, 24 Dec 2026): every round answers with what came before still in
front of it, it holds no tools, one session is one row in llm_calls, and a run that fails or hangs says so and ends.
A stand-in script plays Claude; no model is called. Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from assist import db, llm

FAKE = """#!{py}
import json, os, sys, time
open(os.environ["FAKE_ARGS"], "w").write(json.dumps(sys.argv[1:]))
said = []
for line in sys.stdin:
    c = json.loads(line)["message"]["content"]
    text = c if isinstance(c, str) else "".join(x.get("text", "") for x in c)
    said.append(text)
    if text == "hang":
        time.sleep(30)
    if text == "die":
        sys.stderr.write("signed out")
        sys.exit(1)
    if text == "refuse":
        print(json.dumps({{"type": "result", "is_error": True, "result": "Overloaded"}}), flush=True)
        continue
    print(json.dumps({{"type": "assistant"}}), flush=True)
    print(json.dumps({{"type": "result", "result": " / ".join(said), "total_cost_usd": 0.01 * len(said),
                      "usage": {{"input_tokens": 5, "output_tokens": 2, "cache_read_input_tokens": 100}}, "modelUsage": {{"claude-x": {{}}}}}}), flush=True)
"""


class Session(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = Path(tmp.name)
        fake = d / "claude"
        fake.write_text(FAKE.format(py=sys.executable))
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        self.args = d / "args.json"
        for p in (mock.patch.dict(os.environ, {"ASSIST_DB": str(d / "t.db"), "FAKE_ARGS": str(self.args)}), mock.patch.object(llm, "CLAUDE", str(fake)),
                  mock.patch.object(llm, "SCRATCH", str(d / "scratch"))):
            p.start()
            self.addCleanup(p.stop)
        con = db.connect()
        db.migrate(con)
        con.close()

    def calls(self):
        con = db.connect()
        try:
            return [dict(r) for r in con.execute("SELECT * FROM llm_calls")]
        finally:
            con.close()

    def test_rounds_share_one_run_and_one_row(self):
        with llm.Session("replies", model="m", system="SYS") as s:
            self.assertEqual(s.ask("one"), "one")
            self.assertEqual(s.ask("two"), "one / two")   # what was said before is still there
            self.assertEqual(s.rounds, 2)
        rows = self.calls()
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["purpose"], rows[0]["ok"], rows[0]["cost_usd"], rows[0]["output_tokens"], rows[0]["cache_read_tokens"]), ("replies", 1, 0.02, 4, 200))
        a = json.loads(self.args.read_text())
        self.assertEqual(a[a.index("--tools") + 1], "")          # no tools, no connectors, nothing kept
        self.assertIn("--strict-mcp-config", a)
        self.assertIn("--no-session-persistence", a)
        self.assertEqual(a[a.index("--system-prompt") + 1], "SYS")
        self.assertFalse(list(llm.running_dir().glob("*.json")))

    def test_a_run_that_fails_ends_or_hangs_says_so(self):
        for text, want, wait in (("refuse", "Overloaded", 20), ("die", "signed out", 20), ("hang", "timed out", 1)):
            with self.subTest(text):
                s = llm.Session("replies", model="m")
                with self.assertRaisesRegex(RuntimeError, want):
                    s.ask(text, timeout=wait)
                self.assertIsNone(s.p)           # over, and its process with it
        self.assertEqual([r["ok"] for r in self.calls()], [0, 0, 0])


if __name__ == "__main__":
    unittest.main()
