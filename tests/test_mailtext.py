"""The line a list shows for an email says what the email says (assist/mailtext.py; 24 Dec 2026).
Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import unittest

from assist.mailtext import readable, snippet


class Snippet(unittest.TestCase):
    def test_what_the_mail_system_added_is_left_out(self):
        cases = {
            "[You don't often get email from a.b@x.co. Learn why this is important at https://aka.ms/LearnAboutSenderIdentification ]\n\nHi Ada,\n\nCan we meet?": "Hi Ada, Can we meet?",
            "Some people who received this message don't often get email from a@x.com. Learn why this is important<https://aka.ms/Learn>\r\n\r\nHello all,\r\nThe report is ready.": "Hello all, The report is ready.",
            "Einige Personen, die diese Nachricht erhalten haben, erhalten nicht oft eine E-Mail von m.b@x.de. Erfahren Sie, warum dies wichtig ist<https://aka.ms/L>\n\nHallo Ada,\nder Termin passt.": "Hallo Ada, der Termin passt.",
            "Hi @Ada Noel<mailto:Ada.Noel@x.com>-san,\n\nThank you.": "Hi @Ada Noel-san, Thank you.",
            "Axon Partner External\r\n\r\nHi Ada,\r\nHappy to join.": "Hi Ada, Happy to join.",
            "Correct, $10K.\n\n[Employee photo]<https://x.com/>\n\nJo Hale": "Correct, $10K. Jo Hale",
            "Fine by me.\n[Linkedin Icon] [Instagram Icon]  This email and any files transmitted with it are confidential and intended for the recipient.": "Fine by me.",
            " ____________________________________\nMicrosoft Teams meeting\nJoin: https://teams.example/meet/1": "Microsoft Teams meeting Join: https://teams.example/meet/1",
        }
        for text, want in cases.items():
            with self.subTest(want):
                self.assertEqual(snippet(text), want)

    def test_the_quoted_email_is_not_the_message(self):
        self.assertEqual(snippet("Ok with me.\n________________________________\nFrom: Ben Roe <b@x.com>\nSent: Monday 14 December\nTo: Ada\nSubject: Contract\n\nPlease approve."), "Ok with me.")
        self.assertIn("Please approve.", snippet("\nFrom: Ben Roe <b@x.com>\nSent: Monday 14 December\nTo: Ada\nSubject: Contract\n\nPlease approve."))   # a bare forward

    def test_short_and_whole_words(self):
        s = snippet("word " * 200, 60)
        self.assertLessEqual(len(s), 60)
        self.assertTrue(s.endswith("word…"))
        self.assertEqual((snippet(""), snippet(None)), ("", ""))


class Readable(unittest.TestCase):
    """What a draft is written from: the email's words, without what signatures, filters and legal notices add."""

    def test_the_words_stay_and_the_rest_goes(self):
        mail = ("[You don't often get email from ben@x.example. Learn why this is important at https://aka.ms/LearnAboutSenderIdentification ]\r\n\r\nHi Ada,\r\n\r\n"
                "The table is here: https://link.edgepilot.com/s/1/a?u=https%3A%2F%2Fx.example%2Fprices and Mia Lind<mailto:mia@x.example> has the rest.\r\n\r\n\r\n\r\nBen\r\n"
                "[Company Logo]<https://x.example/>\r\n[https://x.example/img/banner.png?w=200]<https://x.example/event> [cid:image001.png@01DA]\r\nben@x.example<mailto:ben@x.example> | <tel:>\r\n\r\n"
                "This email and any files transmitted with it are confidential\r\nand intended solely for the use of the individual.\r\n")
        self.assertEqual(readable(mail), "Hi Ada,\n\nThe table is here: https://x.example/prices and Mia Lind <mia@x.example> has the rest.\n\nBen\n\n\nben@x.example |".replace("\n\n\n", "\n\n"))
        self.assertEqual((readable(""), readable(None)), ("", ""))

    def test_what_somebody_wrote_in_brackets_stays(self):
        for t in ("Two options [see the note below], and [Ben] agrees.", "The logo is in [Brand guide v2] on the drive.", "Look at https://x.example/logo.png please.", "[1] https://x.example/report.pdf"):
            self.assertEqual(readable(t), t)

    def test_a_thread_keeps_the_messages_under_a_notice(self):
        t = "Fine.\n\nCONFIDENTIALITY NOTICE: this message is private.\nDelete it if it is not for you.\n\nFrom: Ben Roe <b@x.com>\nSent: Monday\n\nPlease approve."
        self.assertEqual(readable(t), "Fine.\n\nFrom: Ben Roe <b@x.com>\nSent: Monday\n\nPlease approve.")


class OwnWords(unittest.TestCase):
    """What the user wrote, as an example of how they write and how long: 91 words became 59 (24 Dec 2026)."""

    def test_a_signature_an_invitation_and_a_notice_do_not_count(self):
        from assist.replies import own_words
        self.assertEqual(own_words("Hi Ben,\n\nYes, please go ahead.\n\n-Ada\n\nAda Noel\nHead of Product\n[Company Logo]<https://x.example>\n+44 20 0000 0000\n\nFrom: Ben Roe <b@x.com>\nSent: Monday\n\nMay I?", "Ada Noel").split("\n")[:3],
                         ["Hi Ben,", "", "Yes, please go ahead."])
        self.assertNotIn("Head of Product", own_words("Hi Ben,\n\nYes.\n\n-Ada\n\nAda Noel\nHead of Product\n+44 20 0000 0000", "Ada Noel"))
        self.assertEqual(own_words("Ada Noel left a comment\n\nPlan.docx\n\nLooks fine\n\nThis email is generated through Example's use of Office 365", "Ada Noel"), "")
        self.assertEqual(own_words("Let's talk this through.\n\n________________________________________________________________________________\nMicrosoft Teams meeting\nJoin: https://teams.microsoft.com/meet/1\nMeeting ID: 1", "Ada Noel"),
                         "Let's talk this through.")


if __name__ == "__main__":
    unittest.main()
