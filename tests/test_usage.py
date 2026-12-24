"""What the user uses in SleePO (assist/usage.py; Sam, 23 Dec 2026): pages, clicks and requests are kept by name only, a name
is kept only when it is written in the app's own code, and everything stays in its own file.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from assist import db, updates, usage, web

JS = """a({path:`/`,component:A});b({path:`/inbox`,validateSearch:e=>({open:e.open}),component:B});c({path:`/people/$id`,component:C});
d({path:`/old`,beforeLoad:()=>{throw r({to:`/`})}});e({path:`/explore/library/$`,component:function D(){}});
x(`button`,{title:`No response needed: ${m.subject}`,children:[`Unread `,n]});y({"aria-label":"Mail",children:`Don't use`});z(`Replied`);s=n+` MB`;q=`13`"""


class Usage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        (root / "dist" / "assets").mkdir(parents=True)
        (root / "dist" / "assets" / "index.js").write_text(JS, encoding="utf-8")
        for p in (mock.patch.object(db, "db_path", lambda: root / "t.db"), mock.patch.object(web, "WEB_DIST", root / "dist"),
                  mock.patch.dict(usage._code, {"at": None, "js": "", "names": {}, "pages": None}), mock.patch.dict(usage._purged, {"day": None})):
            p.start()
            self.addCleanup(p.stop)
        self.con = db.connect()
        self.addCleanup(self.con.close)
        db.migrate(self.con)
        self.con.commit()

    def raw(self):
        return b"".join(f.read_bytes() for f in Path(self.tmp.name).glob("usage.db*"))

    def test_only_words_in_the_apps_code_are_names(self):
        self.assertEqual(usage.static("Unread 35"), "Unread")
        self.assertEqual(usage.static("No response needed: Pay review for Ann"), "No response needed")
        self.assertEqual(usage.static("Don't use"), "Don't use")
        for x in ("Ann Example", "Pay review for Ann", "response needed", "", "8", "13", "MB", None, "${m.subject}"):
            self.assertEqual(usage.static(x), "", x)

    def test_pages_keep_their_pattern(self):
        self.assertEqual(usage.pages(), ["/", "/explore/library/$", "/inbox", "/people/$id"])   # not the redirect
        self.assertEqual(usage.page("/people/p-7?tab=history"), "/people/$id")
        self.assertEqual(usage.page("/explore/library/pd/secret/page"), "/explore/library/$")
        self.assertEqual(usage.page("/"), "/")
        self.assertEqual(usage.page("/ann-example"), "/?")

    def test_nothing_the_user_reads_or_writes_is_kept(self):
        usage.record({"visit": "v1", "events": [
            {"k": "view", "p": "/people/p-7", "at": 0},
            {"k": "click", "p": "/inbox", "a": "Mail", "n": ["Zebrafinch pay review", "Ann Example"], "at": 5},
            {"k": "click", "p": "/inbox", "a": "Ann Example", "n": ["No response needed: Zebrafinch pay review"]},
            {"k": "click", "p": "/inbox", "n": ["Ann Example"], "to": "/people/p-7"},
            {"k": "key", "p": "/inbox", "n": "e"}, {"k": "key", "p": "/inbox", "n": "Zebrafinch"},
            {"k": "do", "p": "/inbox", "m": "POST", "u": "/api/replies/123/needs?x=Zebrafinch", "s": 200, "ms": 12},
            {"k": "do", "p": "/inbox", "m": "POST", "u": "/api/zebrafinch"}, {"k": "typed", "n": ["Zebrafinch"]}, "Zebrafinch"],
            "shown": [{"p": "/inbox", "a": "Mail", "n": ["Zebrafinch"]}, {"p": "/inbox", "a": "Mail", "n": ["Unread 3"]}, {"p": "/inbox", "a": "Mail", "n": ["Unread 4"]}]})
        r = usage.report(7)
        self.assertEqual([(x["page"], x["area"], x["name"]) for x in sorted(r["used"], key=lambda x: x["name"])],
                         [("/inbox", "", "No response needed"), ("/inbox", "Mail", "an item"), ("/inbox", "", "→ /people/$id")])
        self.assertEqual([x["name"] for x in r["keys"]], ["e"])
        self.assertEqual([(x["name"].split("{")[0], x["n"]) for x in r["done"]], [("POST /api/replies/", 1)])
        raw = self.raw().lower()
        for word in (b"zebrafinch", b"ann example", b"p-7", b"123/needs"):
            self.assertNotIn(word, raw)

    def test_what_is_shown_and_never_used_stands_out(self):
        for _ in range(usage.SEEN_ENOUGH):
            usage.record({"events": [{"k": "view", "p": "/inbox"}, {"k": "time", "p": "/inbox", "ms": 60000}],
                          "shown": [{"p": "/inbox", "a": "", "n": ["Unread 3"]}, {"p": "/inbox", "a": "", "n": ["Replied"]}]})
        usage.record({"events": [{"k": "click", "p": "/inbox", "n": ["Replied"]}]})
        r = usage.report(7)
        self.assertEqual([(x["name"], x["shown"]) for x in r["unused"]], [("Unread", usage.SEEN_ENOUGH)])
        self.assertEqual((r["pages"][0]["views"], r["pages"][0]["minutes"]), (5, 5.0))
        self.assertEqual(r["never_opened"], ["/", "/explore/library/$", "/people/$id"])
        self.assertIn("Unread", usage.describe(r))

    def test_on_here_off_in_a_release_and_the_users_choice_wins(self):
        with mock.patch.object(updates, "current", return_value=None), mock.patch.object(db, "DEMO", False):
            self.assertTrue(usage.on(self.con))
            usage.switch(self.con, False)
            self.assertFalse(usage.on(self.con))
        self.con.execute("DELETE FROM settings WHERE key='usage'")
        with mock.patch.object(updates, "current", return_value="2026.12.22"):
            self.assertFalse(usage.on(self.con))
            usage.switch(self.con, True)
            self.assertTrue(usage.on(self.con))

    def test_recording_leaves_the_database_alone_and_delete_removes_it_all(self):
        before = db.db_path().stat().st_mtime_ns
        usage.record({"events": [{"k": "view", "p": "/inbox"}]})
        self.assertEqual(db.db_path().stat().st_mtime_ns, before)
        usage.forget()
        self.assertIsNone(usage.report(7)["since"])
        self.assertEqual(usage.describe(usage.report(7)), "usage: nothing recorded yet")

    def test_old_rows_go(self):
        usage.record({"events": [{"k": "view", "p": "/inbox"}]})
        c = usage._con()
        c.execute("UPDATE events SET ts='2001-01-01T00:00:00Z'")
        c.commit()
        c.close()
        usage._purged["day"] = None
        usage.record({"events": [{"k": "view", "p": "/"}]})
        self.assertEqual([p["page"] for p in usage.report(20000)["pages"]], ["/"])


if __name__ == "__main__":
    unittest.main()
