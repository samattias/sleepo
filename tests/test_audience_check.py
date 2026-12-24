"""How a draft lands (assist/audience_check.py; DESIGN-DYNAMICS.md phase 3): nothing runs unless the code finds a reason
(the user's manager on it, a person with their manager, outside people beside colleagues, a commitment, a refusal in a
group, someone with a recorded position on the subject); the recipients come from the email and the reply mode; notes that
name a feeling or a track record are dropped; at most three. On a throwaway database; no model call, nothing sent.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import json
import unittest

from assist import audience_check as A
from test_dynamics import Base, ago, BOSS, PEER, REP, EXT


class Reasons(Base):
    def test_nothing_to_check(self):
        rs, _ = A.reasons(self.con, "Thanks, that works for me.", ["rae.report@acme.example"], [])
        self.assertEqual(rs, [])

    def test_manager_on_and_a_refusal_in_a_group(self):
        rs, _ = A.reasons(self.con, "Unfortunately this is not possible this quarter.", ["pat.peer@acme.example"], ["ada.boss@acme.example"])
        self.assertIn("manager_on", rs)
        self.assertIn("boss_and_report", rs)       # the CEO is also the peer's manager
        self.assertIn("refuses_in_group", rs)

    def test_commitment_and_mixed(self):
        rs, _ = A.reasons(self.con, "Rae's team will deliver it by Friday.", ["exa@partner.example"], ["rae.report@acme.example"])
        self.assertIn("commits", rs)
        self.assertIn("mixed", rs)

    def test_recipients_from_the_email_and_mode(self):
        i = self.mail("pat.peer@acme.example", ["sam.doe@acme.example", "rae.report@acme.example"], ago(1), cc=["ada.boss@acme.example"])
        to, cc = A.audience_for(self.con, i, "reply")
        self.assertEqual([x["address"] for x in to], ["pat.peer@acme.example"])
        to, cc = A.audience_for(self.con, i, "replyall")
        self.assertEqual([x["address"] for x in to], ["pat.peer@acme.example", "rae.report@acme.example"])
        self.assertEqual([x["address"] for x in cc], ["ada.boss@acme.example"])
        self.assertEqual(A.start(self.con, "Thanks, will do.", item_id=i, mode="reply"), {"reasons": [], "job": None})

    def test_prompt_carries_no_track_record(self):
        for k in range(4):
            self.con.execute("INSERT INTO loops(kind, title, person_id, status, closed_by, origin_at, fact_type, fact_id, created_at) "
                             "VALUES ('waiting', ?, ?, 'done', 'auto:review', ?, 'commitment', ?, ?)", (f"t{k}", REP, ago(5), k, ago(5)))
        p, rs = A.prompt(self.con, "Rae's team will deliver by Friday.", ["rae.report@acme.example"], ["ada.boss@acme.example"], "Plan")
        self.assertNotIn("things owed", p)
        self.assertIn("<draft>", p)
        self.assertIn("Sam's manager", p)

    def test_what_the_draft_checked_goes_with_it(self):
        """24 Dec 2026: the notes said "the material shows no agreement" about figures the draft had checked in the document itself."""
        from assist import research
        i = self.mail("exa@partner.example", ["sam.doe@acme.example", "rae.report@acme.example"], ago(1))
        research.keep(self.con, f"prereply:{i}", {"checked": [{"point": "The limit is 1,200 a minute", "sure": "confirmed", "ref": "sp-1", "kind": "document",
                      "title": "Limits.docx", "ts": ago(20), "who": "", "url": "doc:sp-1", "quote": "1,200 requests a minute"}], "unknown": [], "call": "", "stance": "", "others": [], "looked": []})
        p, _ = A.prompt(self.con, "The limit is 1,200 a minute.", ["exa@partner.example"], ["rae.report@acme.example"], "Limits", item_id=i)
        self.assertIn("1,200 requests a minute", p.split("<checked>")[1].split("</checked>")[0])
        self.assertNotIn("<checked>", A.prompt(self.con, "Hello.", ["exa@partner.example"], [], "Limits", item_id=self.mail("exa@partner.example", ["sam.doe@acme.example"], ago(1)))[0])


class Clean(unittest.TestCase):
    def test_drops_feelings_records_and_unknown_kinds(self):
        notes = A.clean({"notes": [
            {"kind": "audience", "note": "Corrects Pat in front of Ada, Pat's manager.", "fix": "Send the correction to Pat alone."},
            {"kind": "tone", "note": "Pat will be frustrated by this.", "fix": "Soften it."},
            {"kind": "commitment", "note": "Commits Rae's team to Friday.", "fix": "Given Rae's track record, check first."},
            {"kind": "vibes", "note": "Something.", "fix": ""},
            {"kind": "audience", "note": "Exa would read your unfilled [FILL] note.", "fix": "Delete the placeholder."},
            {"kind": "left_out", "note": "Leaves out Dee, who owns the release.", "fix": "Add Dee."},
            {"kind": "acknowledge", "note": "Does not thank Rae's team.", "fix": "Thank them."},
            {"kind": "channel", "note": "A fifth note.", "fix": ""}]})
        self.assertEqual([n["kind"] for n in notes], ["audience", "left_out", "acknowledge"])


if __name__ == "__main__":
    unittest.main()
