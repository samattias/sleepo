"""Times follow the Mac (22 Dec 2026: in France every meeting showed an hour off, the calendar's times coming from a fixed
London zone): the zone is read as it is now, and an all-day event keeps its date wherever it was read.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import re
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from assist import mcp_server, prep, profile, scheduler, views

IRA = "2026-12-22T15:00:00Z"


class Here(unittest.TestCase):
    def tearDown(self):
        profile.use(None)

    def test_a_kept_zone_follows_the_user(self):
        for tz, clock, offset in (("Europe/London", "15:00", "+00:00"), ("Europe/Paris", "16:00", "+01:00"), ("Asia/Tokyo", "00:00", "+09:00")):
            profile.use({"timezone": tz})
            d = views.local(IRA)
            self.assertEqual(d.strftime("%H:%M"), clock)
            self.assertTrue(d.isoformat(timespec="minutes").endswith(clock + offset), tz)
            self.assertEqual(d.astimezone(timezone.utc), datetime(2026, 12, 22, 15, tzinfo=timezone.utc))
        for m in (views.TZ, prep.TZ, scheduler.LONDON, mcp_server.LONDON):
            self.assertIs(m, profile.HERE)

    def test_clock_changes(self):
        profile.use({"timezone": "Europe/Paris"})
        self.assertEqual(views.fmt("2026-10-25T00:30:00Z", "%H:%M %z"), "02:30 +0200")   # both sides of the hour that repeats
        self.assertEqual(views.fmt("2026-10-25T01:30:00Z", "%H:%M %z"), "02:30 +0100")
        self.assertEqual(views.fmt("2026-07-01T12:00:00Z", "%H:%M"), "14:00")
        self.assertEqual(datetime(2026, 7, 1, 14, tzinfo=profile.HERE).astimezone(timezone.utc).hour, 12)

    def test_an_all_day_event_keeps_its_date(self):
        for stored in ("2026-12-21T00:00", "2026-12-20T23:00", "2026-12-20T15:00", "2026-12-21T08:00"):   # London, Paris, Lisbon, Portland
            self.assertEqual(profile.all_day_date(datetime.fromisoformat(stored)), date(2026, 12, 21))

    def test_no_zone_is_fixed_in_the_code(self):
        app = Path(profile.__file__).parent
        for f in [*app.rglob("*.py"), app.parent / "scripts" / "build_ui.py", app.parent / "scripts" / "granola_update.py", app.parent / "scripts" / "collect_granola.py"]:
            text = f.read_text(errors="ignore")
            self.assertNotRegex(text, r"ZoneInfo\([\"'](?!UTC)", f.name)
            if f.name != "profile.py":
                self.assertIsNone(re.search(r"(?m)^(?:    )?[A-Z_]+ = (?:profile\.zone|_zone)\(\)", text), f.name)


if __name__ == "__main__":
    unittest.main()
