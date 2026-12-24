"""SleePO's live demo (scripts/demo, 24 Dec 2026): the app itself in the visitor's browser, on an invented company, from what
it wrote there once (state.json). The demo is built here with the app as it is now, so a changed page, table or address that
breaks it shows in the tests, not on the website: it builds, the first page and the replies are there, and every place the
tour and the README send people to, and every question the tour asks, has its answer.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "scripts" / "demo"
README = next((p for p in (ROOT / "docs" / "github" / "README.md", ROOT / "README.md") if p.exists()), None)   # the source, or the public copy
PAGE = '<!doctype html><html><head><title>SleePO</title><script type="module" src="./assets/app.js"></script></head><body></body></html>'


class Demo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="sleepo-test-demo-"))
        cls.addClassCleanup(shutil.rmtree, cls.tmp, ignore_errors=True)
        (cls.tmp / "dist").mkdir()   # the built front end is not needed to check what its pages read
        (cls.tmp / "dist" / "index.html").write_text(PAGE)
        r = subprocess.run([sys.executable, "-W", "ignore", str(DEMO / "build.py"), "--out", str(cls.tmp / "demo"), "--dist", str(cls.tmp / "dist"),
                            "--url", "https://sleepo.example/", "--missing"], capture_output=True, text=True, timeout=240)
        if r.returncode:
            raise AssertionError(f"the demo does not build: {(r.stderr or r.stdout)[-2000:]}")
        cls.missing = [x for x in r.stdout.splitlines() if x.startswith("/api/")]
        cls.data = json.loads((cls.tmp / "demo" / "data.json").read_text())
        cls.get = cls.data["get"]
        cls.tour = (cls.tmp / "demo" / "index.html").read_text()

    def test_its_files(self):
        app = (self.tmp / "demo" / "app.html").read_text()
        self.assertLess(app.index('src="./page.js"'), app.index('src="./assets/app.js"'))   # it answers before the app asks
        self.assertIn('content="noindex"', app)
        self.assertIn('content="https://sleepo.example/demo/"', self.tour)
        self.assertNotIn("<!-- SHARE -->", self.tour)
        node = shutil.which("node")
        if node:
            r = subprocess.run([node, "--check", str(self.tmp / "demo" / "page.js")], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_every_page_has_its_answer(self):
        """Only a presentation attached to an email has no text of its own: the demo has no mail program to read it from."""
        self.assertEqual([u for u in self.missing if not re.match(r"/api/documents/ma-\d+/text$", u)], [])

    def test_the_first_page(self):
        top = self.get["/api/actions"]["top"]
        self.assertTrue(1 <= len(top) <= 5, len(top))
        ready = [r for r in top if r["kind"] == "email" and r["ready"]]
        self.assertGreaterEqual(len(ready), 2)
        for r in ready:   # what it says is ready is there, with what it was checked against
            d = self.get[f"/api/replies/{r['item_id']}/predraft"]["predraft"]
            self.assertTrue(d["body"].strip())
            self.assertTrue(d["found"]["checked"], r["title"])

    def answers(self, at):
        """Whether the demo has what the app reads at this address of its own (#/inbox?open=4)."""
        path, _, q = at.lstrip("#").partition("?")
        ref = dict(x.split("=", 1) for x in q.split("&") if "=" in x).get("open")
        if not ref:
            return {"/": "/api/actions", "/tasks": "/api/tasks", "/initiatives": "/api/initiatives", "/messages": "/api/messages/conversations", "/inbox": "/api/mail?folder=inbox"}[path] in self.get
        url = {"/inbox": f"/api/mail/{ref}", "/messages": f"/api/messages/{ref}", "/tasks": f"/api/tasks/{ref}/linked", "/meetings": f"/api/meetings/{ref}/people" if ref.startswith("m-") else f"/api/prep/{ref}"}[path]
        return url in self.get

    def test_where_the_tour_and_the_readme_send_people(self):
        places = re.findall(r"\bat: '(#[^']+)'", self.tour)
        self.assertEqual(len(places), 5)
        if README:
            marks = re.findall(r"<!--\s*demo:\s*(\S+)\s*-->", README.read_text())
            self.assertGreaterEqual(len(marks), 5)
            places += [m for m in marks if m != "#ask"]
        for at in places:
            self.assertTrue(self.answers(at), at)

    def test_whoevers_mac_builds_it(self):
        """What runs on the Mac that builds it is not in it (24 Dec 2026: a Claude run of the builder's own SleePO was), and each source
        shows what its reads brought in."""
        self.assertEqual((self.get["/api/agents"]["running"], self.get["/api/agents"]["busy_pages"]), ([], []))
        self.assertFalse(self.get["/status"]["running"])
        for folder in self.get["/api/account"]["data"].values():
            self.assertTrue(folder.startswith("/Users/jamie/"), folder)
        for s in self.get["/api/sources"]["systems"]:
            for st in s["streams"]:
                if st["source"].startswith("snap:") and s["status"]["last"]:
                    self.assertTrue(self.get[f"/api/streams/{st['id']}"], st["id"])

    def test_what_the_tour_asks(self):
        plain = lambda t: re.sub(r"\W+", " ", t.lower()).strip()   # noqa: E731
        known = {plain(q) for a in self.data["asks"] for q in [a["ask"], *a["also"]]}
        asked = re.findall(r"demo\.ask\('([^']+)'\)", self.tour)
        self.assertTrue(asked)
        for q in asked:
            self.assertIn(plain(q), known)
        for words in re.findall(r"demo\.revise\('([^']+)'\)", self.tour):
            self.assertIn(words, [p["sent"].get("instructions") for p in self.data["played"].values()])
        for x in self.get["/api/chat/suggestions"]["items"]:   # and it suggests only what it can answer
            self.assertIn(plain(x["prompt"]), known)


class Leaks(unittest.TestCase):
    def test_what_must_not_be_in_it(self):
        spec = importlib.util.spec_from_file_location("demo_build", DEMO / "build.py")
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        self.assertEqual(build.leaks("Write to lena@halcyon.example, or 19:abc@thread.v2"), [])
        self.assertEqual(build.leaks("Write to someone@example.org."), ["someone@example.org"])
        self.assertTrue(build.leaks(f"saved in {build.REAL_HOME}/Downloads"))


if __name__ == "__main__":
    unittest.main()
