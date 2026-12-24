"""The logos every page carries (assist/views.py logos; 24 Dec 2026): a web page saved under a picture's name is left out, and
the user's own company's logo is found by the company's name.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from assist import views

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 300
SVG = b'<?xml version="1.0"?>\n<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">' + b" " * 300 + b"</svg>"
ERROR_PAGE = b"<!DOCTYPE html><html><head><title>Not found</title></head><body>" + b"x" * 50000 + b"</body></html>"


class Logos(unittest.TestCase):
    def setUp(self):
        self.app = Path(tempfile.mkdtemp(prefix="assist-test-logos-"))
        self.addCleanup(shutil.rmtree, self.app, ignore_errors=True)
        folder = self.app / "assets" / "logos"
        folder.mkdir(parents=True)
        for name, data in {"teams.png": PNG, "slack.svg": SVG, "northwindlabs.png": PNG, "broken.png": ERROR_PAGE, "broken2.svg": ERROR_PAGE, "tiny.png": PNG[:20], "notes.txt": PNG}.items():
            (folder / name).write_bytes(data)
        for p in (mock.patch.object(views.db, "APP", self.app), mock.patch.object(views.org, "name", return_value="Northwind Labs")):
            p.start()
            self.addCleanup(p.stop)

    def test_only_pictures(self):
        got = views.logos()
        self.assertEqual(set(got), {"teams", "slack", "northwindlabs", "company"})
        self.assertTrue(got["teams"].startswith("data:image/png;base64,"))
        self.assertTrue(got["slack"].startswith("data:image/svg+xml;base64,"))

    def test_the_users_own_company(self):
        self.assertEqual(views.logos()["company"], views.logos()["northwindlabs"])
        with mock.patch.object(views.org, "name", return_value=""):
            self.assertNotIn("company", views.logos())

    def test_no_folder(self):
        shutil.rmtree(self.app / "assets")
        self.assertEqual(views.logos(), {})


if __name__ == "__main__":
    unittest.main()
