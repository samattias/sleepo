"""The last look before a release (scripts/export_code.py held()): ids, keys, file names, titles and sentences SleePO holds are
found in what would go out, whoever wrote them there. The script makes the public copy and is not in it, so there this is
skipped. Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from assist import db

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


@unittest.skipUnless((SCRIPTS / "export_code.py").exists(), "the public copy does not hold the script that makes it")
class Held(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(SCRIPTS))
        with mock.patch.object(sys, "argv", ["export_code.py"]):
            import export_code
        self.x, self.tmp = export_code, tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = Path(self.tmp.name)
        (d / "copy" / "tests").mkdir(parents=True)
        (d / "copy" / "assist").mkdir()
        con = db.connect(d / "t.db")
        db.migrate(con)
        con.execute("INSERT OR IGNORE INTO sources(id, system, name) VALUES ('s', 's', 's')")
        con.execute("INSERT INTO items(id, source_id, external_id, kind, ts, pulled_at, subject, text) VALUES (1, 's', 'e1', 'mail', '2026-01-05', '2026-01-05', ?, ?)",
                    ("RE: Rota for the harbour office", "Rosa would rather move the opening to the second week of June. Deck: https://x.example/d/Zq81LmPx44Ab?k=1"))
        con.execute("INSERT INTO mail_messages(item_id, graph_id, folder, synced_at, subject, body_text) VALUES (1, 'g1', 'inbox', '2026-01-05', 'Rota', 'x')")
        con.execute("INSERT INTO mail_attachments(item_id, graph_id, name) VALUES (1, 'a1', 'Harbour office rota v3.xlsx')")
        con.commit()
        con.close()
        for k, v in (("DB", d / "t.db"), ("OUT", d / "copy")):
            p = mock.patch.object(export_code, k, v)
            p.start()
            self.addCleanup(p.stop)
        self.copy = d / "copy"

    def left(self, text, where="tests/test_a.py"):
        (self.copy / where).write_text("# a line before\n" + text)
        return [(line, what.rsplit(" (", 1)[1]) for f, what, line in self.x.held() if f == where]

    def test_what_is_real_is_found_with_its_line(self):
        self.assertEqual(self.left('A = "https://x.example/d/Zq81LmPx44Ab"\n'), [(2, "an id or key SleePO holds)")])
        self.assertEqual(self.left('A = "Rota for the harbour office"\n'), [(2, "a subject or title SleePO holds)")])
        self.assertEqual(self.left("# as in Harbour office rota v3.xlsx, say\n"), [(2, "a file SleePO holds)")])
        self.assertEqual(self.left('A = ("Hi,\\n Rosa would rather move the opening "\n     "to the second week of June.")\n'), [(2, "words from a mail, message, note or question)")])

    def test_ordinary_code_is_not(self):
        self.assertEqual(self.left('A = "the opening of the second file"  # 2026-01-05T10:00:00Z, utf-8, deck.pptx, office rota\n'), [])


if __name__ == "__main__":
    unittest.main()
