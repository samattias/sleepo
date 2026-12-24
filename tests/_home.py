"""Who the tests run as and where: a made-up set-up in a temporary folder.

Every test file imports this first, before anything of assist's: many modules read the profile, the org pack and their
folders when they are imported. So a test never reads or writes this Mac's own SleePO (29 Oct 2026: a test run left made-up
decisions among the user's memories), and the tests pass on a Mac where SleePO was never set up (24 Dec 2026: 80 of 960
failed in the public copy, most because they borrowed the user's own profile and company file). The names are the ones the
tests' examples use.

REAL is the folder with the user's own pages and REAL_PROFILE their profile, for the one check that reads them
(tests/test_soul.py); nothing writes there.
"""
import atexit
import json
import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _real():
    """The user's data folder, found as db._home finds it, before the environment below hides it."""
    h = os.environ.get("ASSIST_HOME", "").strip()
    f = Path(os.path.expanduser("~")) / ".assist" / "home"
    if not h and f.exists():
        h = f.read_text().strip()
    return Path(os.path.expanduser(h)).resolve() if h else ROOT


def _real_profile():
    """The user's own profile, read only; {} when SleePO was never set up here."""
    f = Path(os.environ.get("ASSIST_DB") or os.path.expanduser("~/Library/Application Support/Assist/assist.db"))
    if not f.exists():
        return {}
    try:
        c = sqlite3.connect(f.as_uri() + "?mode=ro", uri=True, timeout=5)
        try:
            r = c.execute("SELECT value FROM settings WHERE key='profile'").fetchone()
        finally:
            c.close()
        return json.loads(r[0]) if r and r[0] else {}
    except (sqlite3.Error, ValueError):
        return {}


REAL, REAL_PROFILE = _real(), _real_profile()
HOME = Path(tempfile.mkdtemp(prefix="sleepo-tests-"))
atexit.register(shutil.rmtree, str(HOME), True)
DATA = HOME / "SleePO"                                            # memory/, inbox/, org/: what a new install starts with
SUPPORT = HOME / "Library" / "Application Support" / "Assist"     # the database, and the folders beside it

for k in [k for k in os.environ if k.startswith("ASSIST_")]:
    del os.environ[k]
os.environ["HOME"] = str(HOME)
os.environ["ASSIST_HOME"] = str(DATA)

PROFILE = {
    "full_name": "Sam Doe", "emails": ["sam.doe@acme.example"], "aliases": ["sam"], "role": "Chief Product Officer", "role_short": "CPO",
    "pronouns": "he/him", "timezone": "Europe/London", "manager": "Milo Marsh", "manager_title": "CEO", "manager_pronouns": "he/him",
    "meeting_days": "mon,tue,wed,thu", "meeting_hours": "14:00-18:00", "second_timezone": "America/Los_Angeles", "second_timezone_label": "PT",
    "personal_meetings": "robin|terry", "personal_meetings_title": "Sam <> Robin/Terry sync", "forwarded_mailboxes": ["pat"],
}
ORG = {
    "name": "Acme", "domains": ["acme.example"], "address_pattern": "{first}.{last}@acme.example", "site": "acme.example", "company_names": ["acme"],
    "about": {"what": "business software", "strategy": "business software", "review": "a business software company"},
    "people_aliases": {"Maggie Quill": ["margaret quill", "margaret", "margaret.quill@acme.example"]},
    "products": [["copilot", "COPILOT", r"\bCOPILOT\b", True]],
    "jira": {"site": "acme.atlassian.net", "projects": ["DEV", "SUP"], "support_desk": ["SUP"]},
    "crm": {"system": "Salesforce", "history_start": "2026-01-01", "new_business": ["Cross Sell", "New Logo", "Upsell"], "expansion": ["Cross Sell", "Upsell"],
            "customer_sales": ["Cross Sell", "Existing Business", "Renewal", "Upsell"], "fx": {"USD": 1.0}, "regions": ["NAM", "EMEA", "Other"],
            "bands": [[10000, "Under $10K"], [50000, "$10K–50K"], [150000, "$50K–150K"], [None, "$150K+"]]},
}

shutil.copytree(ROOT / "templates" / "data", DATA)
(DATA / "org").mkdir()
(DATA / "org" / "pack.json").write_text(json.dumps(ORG))
SUPPORT.mkdir(parents=True)
_con = sqlite3.connect(str(SUPPORT / "assist.db"))
_con.execute("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT)")
_con.execute("INSERT INTO settings VALUES ('profile', ?)", (json.dumps(PROFILE),))
_con.commit()
_con.close()
