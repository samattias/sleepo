"""Open in Outlook desktop (assist/outlook_desktop.py): the mailto: link carries only real addresses, and the subject and
text are percent-encoded so a line in them cannot add a header or a recipient.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import unittest
from email import message_from_bytes
from email.policy import default
from pathlib import Path
from unittest import mock

from assist import outlook_desktop as od
from assist import outlook_format


class Desktop(unittest.TestCase):
    def test_the_link_is_safe_and_complete(self):
        u = od.url(["gray.selby@acme.example", "Gray", "x@y.com&bcc=evil@z.com"], ["rowan.lowell@acme.example"], "Re: Q4 & more",
                   "Hi Gray,\n\nbcc=evil@z.com\n-Sam")
        self.assertTrue(u.startswith("mailto:gray.selby@acme.example?cc=rowan.lowell@acme.example&subject=Re%3A%20Q4%20%26%20more&body=Hi%20Gray%2C%0A%0A"))
        self.assertNotIn("&bcc", u)
        self.assertEqual(u.count("&"), 2)

    def _compose(self, run, **kw):
        with mock.patch.object(od.subprocess, "run", side_effect=run) as r, mock.patch.object(od, "APP") as app, \
                mock.patch.object(outlook_format, "font", return_value=("Aptos, Arial", "12pt")), mock.patch.object(od.threading, "Timer") as timer:
            app.is_dir.return_value = True
            app.__str__.return_value = "/Applications/Microsoft Outlook.app"
            od.compose(["a@b.com", "Gray"], ["c@example.org"], "Prix\r\nBcc: evil@z.com", "Hi é,\n\nOne <b>.\n\n-Sam")
        for c in timer.call_args_list:   # what the timer would do two minutes later
            c[0][1](*c[1]["args"], **c[1]["kwargs"])
        return r

    def test_compose_opens_a_new_message_in_his_font(self):
        seen = {}

        def run(cmd, **kw):
            seen["cmd"], seen["path"] = cmd, Path(cmd[3])
            seen["msg"] = message_from_bytes(seen["path"].read_bytes(), policy=default)
        self._compose(run)
        m = seen["msg"]
        self.assertEqual(seen["cmd"][:3], ["open", "-a", "/Applications/Microsoft Outlook.app"])
        self.assertEqual(seen["path"].suffix, ".emltpl")
        self.assertEqual((m["To"], m["Cc"], m["Bcc"], m["X-Unsent"]), ("a@b.com", "c@example.org", None, "1"))
        self.assertEqual(m["Subject"], "Prix Bcc: evil@z.com")   # one line: no header added
        html = m.get_content()
        self.assertIn('<div style="font-family: Aptos, Arial; font-size: 12pt; color: rgb(0, 0, 0);">Hi é,</div>', html)
        self.assertIn("One &lt;b&gt;.", html)
        self.assertEqual(html.count("<br>"), 2)
        self.assertFalse(seen["path"].parent.exists())   # the text does not stay on disk

    def test_a_template_that_does_not_open_falls_back_to_the_link(self):
        def run(cmd, **kw):
            if cmd[3].endswith(".emltpl"):
                raise od.subprocess.CalledProcessError(1, cmd)
        r = self._compose(run)
        self.assertTrue(r.call_args[0][0][3].startswith("mailto:a@b.com?"))


class Font(unittest.TestCase):
    def test_the_font_is_his_own_texts_not_the_quoted_emails(self):
        own = '<div style="font-family: Aptos, Arial; font-size: 12pt; color: black">x</div>'
        quoted = '<div id="divRplyFwdMsg"></div>' + "<p style='font-family: \"Calibri\"; font-size: 11pt'>y</p>" * 5
        self.assertEqual(outlook_format.font_of("<html><body>" + own + quoted), ("Aptos, Arial", "12pt"))
        self.assertIsNone(outlook_format.font_of("<body><div>x</div>"))

    def test_nothing_unsafe_reaches_a_style(self):
        self.assertIsNone(outlook_format._clean("x; background: url(http://e.com)", "12pt"))
        self.assertIsNone(outlook_format._clean("Aptos", "12pt; x"))


if __name__ == "__main__":
    unittest.main()
