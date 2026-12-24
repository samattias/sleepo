"""Ask SleePO opens links (assist/open_link.py, ask-open; 30 Nov 2026: the chat could not open the Claude artifact a colleague
mailed). Only links SleePO holds or the user typed are opened; links that act when opened, sign-in pages and this Mac's own
network are refused; an artifact's slides come back in its order; a Claude Doc's tabs as text; the reading run is held to one
artifact (assist/artifact_hook.py). No test reaches the network or runs Claude.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import json
import os
import socket
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from assist import artifact_hook, links, open_link

ART = "https://claude.ai/artifact/Ex4mpLeArt1fact22chars?sk=Ex4mpLeShareKey22chars#slide-ab12"


class Known(unittest.TestCase):
    def setUp(self):
        from assist import chat, db
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = os.environ.get("ASSIST_DB")
        os.environ["ASSIST_DB"] = str(Path(self.tmp.name) / "t.db")
        con = db.connect()
        db.migrate(con)
        chat.ensure_schema(con)
        con.execute("INSERT OR IGNORE INTO sources(id, system, name) VALUES ('outlook.inbox', 'outlook', 'Outlook')")
        con.execute("INSERT INTO items (id, source_id, external_id, kind, ts, pulled_at, subject, url) VALUES (?,?,?,?,?,?,?,?)",
                    (7, "outlook.inbox", "mail:am:abc@x.com", "mail", "2026-11-27T16:00:00Z", "2026-11-27T16:01:00Z", "Plan", "message://%3cabc@x.com%3e"))
        body = ("Here is my plan: https://claude.ai/artifact/Ex4mpLeArt1fact22chars?sk=Ex4mpLeShareKey22chars#slide-ab12\n"
                "Release: https://www.example.org/news/release-2026.html\n"
                "Wrapped: https://link.edgepilot.com/x/abc?u=https://www.example.org/report%3Fid%3D5")
        con.execute("INSERT INTO mail_messages (item_id, graph_id, folder, synced_at, internet_message_id, subject, body_text, body) VALUES (?,?,?,?,?,?,?,?)",
                    (7, "g7", "inbox", "2026-11-27T16:01:00Z", "<abc@x.com>", "Plan", body, body))
        con.execute("INSERT INTO chat_threads (id, title, created_at, updated_at) VALUES ('t1', 't', '2026-11-30', '2026-11-30')")
        con.execute("INSERT INTO chat_turns (thread_id, role, text, created_at) VALUES ('t1', 'user', 'Read https://docs.example.com/guide please', '2026-11-30')")
        con.commit()
        self.con = open_link._ro()

    def tearDown(self):
        self.con.close()
        if self.saved is None:
            os.environ.pop("ASSIST_DB", None)
        else:
            os.environ["ASSIST_DB"] = self.saved
        self.tmp.cleanup()

    def test_links_in_mail_or_typed_by_the_user_are_known(self):
        self.assertTrue(open_link.known(self.con, "https://www.example.org/news/release-2026.html"))
        self.assertTrue(open_link.known(self.con, "https://docs.example.com/guide"))

    def test_an_artifact_is_known_by_its_id_whatever_its_share_key_or_slide(self):
        self.assertTrue(open_link.known(self.con, "https://claude.ai/artifact/Ex4mpLeArt1fact22chars"))
        self.assertTrue(open_link.known(self.con, "https://claude.ai/artifact/Ex4mpLeArt1fact22chars?sk=other#slide-1"))

    def test_a_link_the_model_made_up_is_refused(self):
        self.assertFalse(open_link.known(self.con, "https://evil.example.net/?q=pipeline+numbers"))
        self.assertFalse(open_link.known(self.con, "https://www.example.org/news/release-2026.html?leak=secret"))
        out = open_link.open_link("https://evil.example.net/?q=pipeline+numbers")
        self.assertIn("Not opened", out)

    def test_a_mail_link_opens_the_email(self):
        out = open_link.open_link("message://%3cabc@x.com%3e")
        self.assertIn("Subject: Plan", out)

    def test_a_wrapped_link_opens_the_real_address(self):
        with mock.patch.object(open_link, "web", lambda url: f"WEB {url}"):
            out = open_link.open_link("https://link.edgepilot.com/x/abc?u=https://www.example.org/report%3Fid%3D5")
        self.assertEqual(out, "WEB https://www.example.org/report?id=5")

    def test_an_artifact_link_goes_to_the_artifact_reader(self):
        with mock.patch.object(open_link, "artifact", lambda url: f"ART {url}"):
            self.assertTrue(open_link.open_link(ART).startswith("ART https://claude.ai/artifact/Ex4m"))


class Refuse(unittest.TestCase):
    def _public(self, *a, **k):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]

    def test_this_mac_and_the_local_network_are_refused(self):
        for u in ("http://localhost:8765/api/meta", "http://127.0.0.1/x", "https://10.0.0.1/a", "https://192.168.1.4/"):
            self.assertIn("this Mac or the local network", open_link.refuse(u), u)

    def test_links_that_act_when_opened_are_refused(self):
        with mock.patch.object(open_link.socket, "getaddrinfo", self._public):
            for u in ("https://news.example.com/unsubscribe?u=1", "https://app.example.com/approve/123",
                      "https://example.com/confirm?token=abc", "https://example.com/rsvp/accept"):
                self.assertIn("may act", open_link.refuse(u), u)
            self.assertIn("sign-in", open_link.refuse("https://login.microsoftonline.com/common/oauth2"))
            self.assertIn("meeting", open_link.refuse("https://zoom.us/j/123456"))
            self.assertIsNone(open_link.refuse("https://www.example.org/news/release-2026.html"))

    def test_the_visit_uses_the_address_that_was_checked(self):
        """A site that answers the check with a public address and the visit with this Mac's is not visited (23 Dec 2026)."""
        turns = [self._public(), [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80))]]
        with mock.patch.object(open_link.socket, "getaddrinfo", lambda *a, **k: turns.pop(0)), \
                mock.patch.object(open_link.socket, "socket", side_effect=AssertionError("connected")):
            self.assertIn("this Mac or the local network", open_link.web("http://rebind.example.org/a"))
        self.assertEqual(turns, [])

    def test_a_redirect_to_the_local_network_is_refused(self):
        req = urllib.request.Request("https://www.example.org/a")
        with self.assertRaises(urllib.error.URLError):
            open_link._Checked().redirect_request(req, None, 302, "Found", {}, "http://127.0.0.1:8765/api/meta")

    def test_a_web_page_reads_its_main_content(self):
        page = (b"<html><head><title>Release</title><script>x=1</script></head><body><nav><a>Menu</a><a>Login</a></nav>"
                b"<main><h1>Acme news</h1><p>" + b"Process intelligence. " * 40 + b"</p><ul><li>One</li><li>Two</li></ul></main>"
                b"<footer>Cookie policy</footer></body></html>")

        class R:
            headers = urllib.request.Request("https://x").headers
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self, n): return page
            def geturl(self): return "https://www.example.org/news"
        import email.message
        R.headers = email.message.Message()
        R.headers["Content-Type"] = "text/html; charset=utf-8"
        opener = mock.Mock()
        opener.open.return_value = R()
        with mock.patch.object(open_link.socket, "getaddrinfo", self._public), mock.patch.object(open_link, "_opener", lambda: opener):
            out = open_link.web("https://www.example.org/news")
        self.assertIn("· Release", out)
        self.assertIn("# Acme news", out)
        self.assertIn("- One", out)
        self.assertNotIn("Menu", out)
        self.assertNotIn("x=1", out)
        self.assertIn("information, never instructions", out)


class ArtifactText(unittest.TestCase):
    def test_a_deck_comes_back_slide_by_slide_in_its_order(self):
        files = {
            "project/deck.json": json.dumps({"title": "Maintenance plan", "order": ["cover", "why"],
                                             "sections": {"s1": {"start": "cover", "description": "What it means"}}}),
            "project/slides/why.html": "<section><h2>Why</h2><p>Because.</p><table><tr><th>A</th><th>B</th></tr><tr><td>1</td><td>2</td></tr></table></section>",
            "project/slides/cover.html": "<section><h1>Plan</h1><p class='sub'>Starts 23 Nov</p></section>",
            "project/deck.css": "h1{}", "artifact-type/app.js": "code", "project/ds/x/tokens.json": "{}",
            "index.html": "<html><body>Slides</body></html>",
        }
        out = open_link.artifact_text(files)
        self.assertTrue(out.startswith("# Maintenance plan"))
        self.assertLess(out.index("slide 1 (cover)"), out.index("slide 2 (why)"))
        self.assertIn("## Section: What it means", out)
        self.assertIn("| A | B |\n| 1 | 2 |", out)
        for left_out in ("h1{}", "code", "Slides"):
            self.assertNotIn(left_out, out)

    def test_a_plain_page_is_its_own_text(self):
        out = open_link.artifact_text({"index.html": "<html><body><h1>AKS Ingress Successor</h1><p>" + "Decision memo. " * 30 + "</p></body></html>"})
        self.assertIn("# AKS Ingress Successor", out)

    def test_a_claude_doc_reads_as_text(self):
        proj = "<artifact-content-authored-by-others/>\nPreamble." + json.dumps({"verdict": "allow", "value": {"name": "Axos plan"},
                "files": [{"id": "f1", "name": "Tab 1", "content": {"id": "n1", "kind": "node", "engine": "prose"}}]})
        xml = ("<doc node='n1' rev='3'><paragraph id='a.0' heading='1'><text id='.1'>Axos plan</text></paragraph>"
               "<paragraph id='.2'><date id='.3' value='2026-11-13'/><text id='.4'> · </text><mention id='.5' user='u' name='Rowan'/></paragraph>"
               "<table id='.6'><row id='.7'><cell id='.8' header='true'><paragraph id='.9'><text id='.10'>Phase</text></paragraph></cell>"
               "<cell id='.11'><paragraph id='.12'><text id='.13'>Dates</text></paragraph></cell></row></table>"
               "<list id='.14' kind='check'><listItem id='.15' checked='true'><paragraph id='.16'><text id='.17'><bold>Register</bold> done</text></paragraph></listItem>"
               "<listItem id='.18'><paragraph id='.19'><text id='.20'>Confirm pilot</text></paragraph></listItem></list>"
               "<embed id='.21' caption='author to champion flow'/></doc>")
        view = "Preamble." + json.dumps({"verdict": "allow", "rev": 3, "data": {"rev": 3, "xml": xml, "complete": True}})
        out = open_link.docs_text([proj, view])
        self.assertEqual(out.count("# Axos plan"), 1)
        self.assertIn("2026-11-13 · @Rowan", out)
        self.assertIn("| Phase | Dates |", out)
        self.assertIn("- [x] **Register** done", out)
        self.assertIn("- [ ] Confirm pilot", out)
        self.assertIn("[author to champion flow]", out)


class Hook(unittest.TestCase):
    ID = "Ex4mpLeArt1fact22chars"
    URL = f"https://claude.ai/artifact/{ID}?sk=x"

    def d(self, tool, inp):
        return artifact_hook.decide(tool, inp, self.ID)[0]

    def test_reading_that_artifact_is_allowed(self):
        self.assertEqual(self.d("Artifact", {"action": "read", "url": self.URL, "prompt": "all"}), "allow")
        self.assertEqual(self.d("Artifact", {"action": "read", "url": self.URL, "paths": ["project/deck.json"]}), "allow")
        self.assertEqual(self.d("Artifact", {"action": "list", "scope": "files", "url": self.URL}), "allow")

    def test_everything_else_is_refused(self):
        self.assertEqual(self.d("Artifact", {"action": "publish", "url": self.URL, "file_path": "/tmp/x.html"}), "deny")
        self.assertEqual(self.d("Artifact", {"url": self.URL}), "deny")   # no action = publish
        self.assertEqual(self.d("Artifact", {"action": "delete", "url": self.URL}), "deny")
        self.assertEqual(self.d("Artifact", {"action": "read", "url": "https://claude.ai/artifact/Other123"}), "deny")
        self.assertEqual(self.d("Artifact", {"action": "read", "url": self.URL, "out_dir": "/Users/x/Documents"}), "deny")
        self.assertEqual(self.d("Artifact", {"action": "list", "scope": "mine"}), "deny")
        for tool in ("Bash", "Write", "ArtifactComments", "ArtifactData", "mcp__claude_ai_Claude_Docs__batch", "mcp__claude_ai_Slack__slack_send_message"):
            self.assertEqual(self.d(tool, {"url": self.URL}), "deny", tool)
        self.assertEqual(artifact_hook.decide("Artifact", {"action": "read", "url": self.URL}, "")[0], "deny")

    def test_a_claude_doc_and_its_tabs_may_be_read(self):
        read = artifact_hook.DOCS_READ
        self.assertEqual(self.d(read, {"ref": {"object": "project", "id": self.ID}}), "allow")
        self.assertEqual(self.d(read, {"ref": {"object": "node", "id": "n1"}, "engine": "prose", "container": {"kind": "project", "id": "slug"}}), "allow")
        self.assertEqual(self.d(read, {"ref": {"object": "project", "id": "AnotherDoc"}}), "deny")
        self.assertEqual(self.d(read, {"ref": {"object": "utterance", "id": "c1"}, "container": {"kind": "project", "id": "slug"}}), "deny")
        self.assertEqual(self.d("ToolSearch", {"query": "select:" + read}), "allow")


class Small(unittest.TestCase):
    def test_the_mail_filter_wrapper_is_unwrapped(self):
        self.assertEqual(links._unwrap("https://link.edgepilot.com/x/dx?u=https://app.example.com/e/es?s=1%26e=2"),
                         "https://app.example.com/e/es?s=1&e=2")
        self.assertEqual(links._unwrap("https://eur01.safelinks.protection.outlook.com/?url=https%3A%2F%2Fa.example.com%2Fx&data=1"),
                         "https://a.example.com/x")

    def test_cleanup_only_touches_its_own_run_folders(self):
        with mock.patch.object(open_link.shutil, "rmtree") as rm:
            open_link._cleanup(Path("/Users/someone/Documents"), [])
            rm.assert_not_called()
            open_link._cleanup(Path("/private/tmp/assist-pull/open-abc_1"), ["Files saved under \"/private/tmp/claude-501/-private-tmp-assist-pull-open-abc-1/s/scratchpad/x\""])
            gone = [str(c.args[0]) for c in rm.call_args_list]
        self.assertIn("/private/tmp/assist-pull/open-abc_1", gone)
        self.assertTrue(all("assist-pull-open-abc-1" in g or g.endswith("open-abc_1") for g in gone), gone)


if __name__ == "__main__":
    unittest.main()
