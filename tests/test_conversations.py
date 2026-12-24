"""The Messages page's conversations, grouped on the server (assist/conversations.py): one row per person or chat, each message
once, and only the open conversation's newest messages sent. Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import tempfile
import unittest
from pathlib import Path

from assist import conversations as conv
from assist import db


class Conversations(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.con = db.connect(Path(self.tmp.name) / "t.db")
        db.migrate(self.con)
        for s in ("slack", "teams"):
            self.con.execute("INSERT OR IGNORE INTO sources(id, system, name) VALUES (?, ?, ?)", (s, s, s))
        for i, n in ((6, "Gray Selby"), (7, "Parker Barker"), (8, "Parker Irving")):
            self.con.execute("INSERT INTO people(id, name) VALUES (?, ?)", (i, n))
        self.n = 0

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def say(self, app, thread, body, ts, who="Gray Selby", kind="dm", conv_id=None, noise=0, url=None, stored=True):
        self.n += 1
        self.con.execute("INSERT INTO items(id, source_id, external_id, kind, ts, from_name, thread, text, url, noise, pulled_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                         (self.n, app, f"x{self.n}", "chat", ts, who, thread, body[:40], url, noise, ts))
        if stored:
            self.con.execute("INSERT INTO chat_messages(item_id, source_id, external_id, conversation_id, conversation_name, conversation_kind, author, sent_at, body_text) "
                             "VALUES (?,?,?,?,?,?,?,?,?)", (self.n, app, f"x{self.n}", conv_id, thread, kind, who, ts, body))
        return self.n

    def list(self, **k):
        return conv.listing(self.con, **k)["conversations"]

    def test_one_conversation_per_person_across_the_apps(self):
        self.say("slack", "DM Gray", "morning", "2026-12-01T09:00:01Z")
        self.say("teams", "1:1 chat Gray Selby", "see the plan", "2026-12-02T09:00:01Z", url="https://teams/1")
        self.say("teams", "Chat with Gray Selby (naming)", "PLT it is", "2026-12-03T09:00:01Z")
        self.say("teams", "DM Parker", "hello", "2026-12-03T10:00:01Z", who="Parker")   # two people are called Parker: not merged with either
        parker, gray = self.list()
        self.assertEqual((gray["title"], gray["person"], gray["count"]), ("Gray Selby", "p-6", 3))
        self.assertEqual({a: v["count"] for a, v in gray["apps"].items()}, {"teams": 2, "slack": 1})
        self.assertEqual(gray["apps"]["teams"]["link"], "https://teams/1")   # the newest message that has one
        self.assertIsNone(parker["person"])
        self.assertEqual([i["topic"] for i in conv.thread(self.con, gray["key"])["items"]], ["", "", "naming"])

    def test_a_group_chat_is_one_row_by_its_id(self):
        self.say("teams", "Teams group chat 6db63e", "hi all", "2026-12-01T09:00:01Z", kind="group", conv_id="19:a")
        self.say("teams", "Gray + 4 (group chat)", "hello", "2026-12-01T09:01:01Z", kind="group", conv_id="19:a", who="Parker Barker")
        self.assertEqual([(c["kind"], c["count"], c["senders"]) for c in self.list()], [("group", 2, ["Gray Selby", "Parker Barker"])])

    def test_a_message_stored_twice_shows_once_and_two_in_a_second_both_show(self):
        a = self.say("teams", "DM Gray", "Could you review the deck before Monday?", "2026-12-01T09:00:07")   # an early pull, no zone
        b = self.say("teams", "DM Gray", "Could you review the deck before Monday?", "2026-12-01T09:00:07Z", url="https://teams/2")
        c = self.say("teams", "DM Gray", "And a second thought on pricing.", "2026-12-01T09:00:07Z")
        t = conv.thread(self.con, self.list()[0]["key"])["items"]
        self.assertEqual(sorted(i["id"] for i in t), [b, c])   # the copy that links back to the app
        self.assertTrue(all(i["ts"].endswith("Z") for i in t))
        self.assertEqual(conv.find(self.con, a)["item"], b)   # a link to the other copy opens it

    def test_only_the_newest_messages_are_sent_and_a_link_reaches_back(self):
        ids = [self.say("teams", "DM Gray", f"message number {i}", f"2026-12-01T{9 + i // 60:02d}:{i % 60:02d}:01Z") for i in range(200)]
        key = self.list()[0]["key"]
        t = conv.thread(self.con, key, limit=80)
        self.assertEqual(([i["id"] for i in t["items"]], t["earlier"]), (ids[-80:], 120))
        t = conv.thread(self.con, key, limit=80, include=ids[50])
        self.assertEqual((t["items"][0]["id"], t["items"][-1]["id"], t["earlier"]), (ids[30], ids[-1], 30))
        self.assertIsNone(conv.thread(self.con, "nobody"))

    def test_a_one_to_one_chat_is_the_person_whatever_the_pulls_called_it(self):
        self.con.execute("INSERT INTO people_aliases VALUES ('gray p. selby', 6)")
        cid = "19:aa_bb@unq.gbl.spaces"
        for n, (name, who) in enumerate([("1:1 chat Gray P. Selby", "Gray P. Selby"), ("1:1 chat", "Sam Doe"), ("Chat (PLT document)", "Sam Doe"), ("DM", "Sam Doe")]):
            self.say("teams", name, f"message {n}", f"2026-12-01T09:0{n}:01Z", who=who, conv_id=cid)
        self.say("slack", "DM Gray Selby", "on slack", "2026-12-01T10:00:01Z", conv_id="D3AADCEFEB2")
        self.assertEqual([(c["title"], c["person"], c["count"]) for c in self.list()], [("Gray Selby", "p-6", 5)])
        self.assertEqual(conv.describe(self.con, 2), {"kind": "dm", "title": "Gray Selby", "person": "Gray Selby"})   # what the assistant's chip says
        self.say("teams", "1:1 chat Pat Stranger", "hello", "2026-12-02T09:00:01Z", who="Pat Stranger", conv_id="19:cc_dd@unq.gbl.spaces")
        self.assertEqual((self.list()[0]["title"], self.list()[0]["person"]), ("Pat Stranger", None))   # not known: the name alone

    def test_meeting_chats_are_not_direct_messages(self):
        m = "19:meeting_ZjIyZjNh@thread.v2"
        self.say("teams", "meeting chat Pricing review", "one", "2026-12-01T09:00:01Z", kind="group", conv_id=m)
        self.say("teams", "Meeting chat ZjIyZj", "two", "2026-12-02T09:00:01Z", kind="group", conv_id=m)
        self.say("teams", "Meeting chat: Sam <> Gray 1:1", "three", "2026-12-03T09:00:01Z", kind="meeting", conv_id="19:meeting_QQQ@thread.v2")
        self.assertEqual([(c["kind"], c["title"]) for c in self.list()], [("meeting", "Sam <> Gray 1:1"), ("meeting", "Pricing review")])

    def test_a_channel_is_one_row_under_its_own_name(self):
        a, b = "19:aaa111@thread.skype", "19:bbb222@thread.skype"
        for n, (cid, name) in enumerate([(a, "Slack Bridge channel aaa111"), (a, "Teams channel: Dev Demos"), (b, "channel Sales / General"), (b, "Teams channel: General"), ("19:ccc333@thread.skype", "Teams channel: General")]):
            self.say("teams", name, f"post {n}", f"2026-12-0{n + 1}T09:00:01Z", kind="channel", conv_id=cid)
        self.say("slack", "Slack channel: #launch", "hi", "2026-12-07T09:00:01Z", kind="channel", conv_id="C5AAAABABE0")
        self.assertEqual([(c["title"], c["count"]) for c in self.list()], [("#launch", 1), ("General", 1), ("General (Sales)", 2), ("Dev Demos", 2)])

    def test_two_pictures_relayed_from_slack_both_show(self):
        for t in ("09:00:01", "09:02:01"):
            self.say("teams", "Teams channel: Dev", "[slack] <Gray Selby>", f"2026-12-01T{t}Z", who="Slack Bridge", kind="channel", conv_id="19:aaa@thread.skype")
        self.assertEqual(self.list()[0]["count"], 2)

    def test_search_reads_every_message(self):
        a = self.say("teams", "DM Gray", "The Budget is final", "2026-12-01T09:00:01Z")
        self.say("teams", "DM Gray", "thanks", "2026-12-01T09:05:01Z")
        self.say("slack", "#random", "lunch", "2026-12-01T09:06:01Z", kind="channel")
        found = self.list(q="budget")
        self.assertEqual([c["title"] for c in found], ["Gray Selby"])
        self.assertEqual([i["id"] for i in conv.thread(self.con, found[0]["key"], q="budget")["items"]], [a])
        self.assertEqual(len(conv.thread(self.con, found[0]["key"], q="gray selby")["items"]), 2)   # its name matches: all of it

    def test_noise_and_old_summaries_are_left_out(self):
        self.say("slack", "#alerts", "build passed", "2026-12-01T09:00:01Z", kind="channel", noise=1)
        self.say("slack", "DM Gray", "a summary", "2026-12-01T09:00:01Z", stored=False)
        d = conv.listing(self.con)
        self.assertEqual((d["conversations"], d["hidden"]), ([], {"teams": 0, "slack": 1}))
        self.assertEqual([c["title"] for c in self.list(noise=True)], ["#alerts"])
        self.assertTrue(conv.find(self.con, 1)["noise"])
        self.assertIsNone(conv.find(self.con, 2))

    def test_grouped_again_only_when_the_database_changed(self):
        self.addCleanup(conv._CACHE.clear)
        self.say("teams", "DM Gray", "one", "2026-12-01T09:00:01Z")
        self.assertEqual(self.list(stamp=1)[0]["count"], 1)
        self.say("teams", "DM Gray", "two", "2026-12-01T09:01:01Z")
        self.assertEqual([self.list(stamp=1)[0]["count"], self.list(stamp=2)[0]["count"]], [1, 2])


if __name__ == "__main__":
    unittest.main()
