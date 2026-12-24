"""The demo's clock and its sealed Mac (24 Dec 2026): everything Python here believes it is Monday 30 November 2026 at the
invented company, whenever the demo is built, and nothing it starts sees this Mac's own SleePO.

install() must run before anything imports the app. A process the app starts gets the same through a sitecustomize that calls
from_env() (build.py writes it). Claude itself keeps the real home folder, where its sign-in is."""
import datetime as _dt
import os
import subprocess
import time as _time

REAL_TIME = _time.time


def install(at, speed=0.0):
    """at: an aware datetime, the moment it is now. speed: how fast time passes from there (0: it stands still, for recording
    pages; 0.1: a run of forty minutes takes four, so what it writes is not dated after the moment the demo shows)."""
    try:
        import pydantic.v1  # noqa: F401  with the real dates: it builds classes of its own from them (FastAPI loads it)
    except ImportError:
        pass
    began, start = REAL_TIME(), at.timestamp()

    def now():
        return start + (REAL_TIME() - began) * speed

    real_date, real_datetime = _dt.date, _dt.datetime

    class _Any(type):   # isinstance(x, datetime) stays true for the real class's objects, whichever class a module holds
        def __instancecheck__(cls, x):
            return isinstance(x, cls.real)

    class _Date(real_date):
        @classmethod
        def today(cls):
            return _dt.datetime.now().date()

    class _Datetime(real_datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.fromtimestamp(now(), tz)

        @classmethod
        def utcnow(cls):
            return cls.utcfromtimestamp(now())

        @classmethod
        def today(cls):
            return cls.now()

    _dt.date = _Any("date", (_Date,), {"real": real_date})
    _dt.datetime = _Any("datetime", (_Datetime,), {"real": real_datetime})
    gmtime, localtime, strftime = _time.gmtime, _time.localtime, _time.strftime
    _time.time = now
    _time.time_ns = lambda: int(now() * 1e9)
    _time.gmtime = lambda s=None: gmtime(now() if s is None else s)
    _time.localtime = lambda s=None: localtime(now() if s is None else s)
    _time.strftime = lambda f, t=None: strftime(f, localtime(now()) if t is None else t)


def claude_at_home():
    """Claude's processes keep the real home folder (DEMO_REAL_HOME), where the user is signed in; everything else stays sealed."""
    home = os.environ.get("DEMO_REAL_HOME")
    if not home:
        return
    popen = subprocess.Popen

    class Popen(popen):
        def __init__(self, cmd, *a, env=None, **k):
            if isinstance(cmd, (list, tuple)) and os.path.basename(str(cmd[0])) == "claude":
                env = {**(os.environ if env is None else env), "HOME": home}
                env.pop("PYTHONPATH", None)
                cmd = [os.path.join(home, ".local", "bin", "claude"), *cmd[1:]]
            super().__init__(cmd, *a, env=env, **k)
    subprocess.Popen = Popen


def from_env():
    """In a process the app started: the clock where the build's own is, and Claude at home."""
    at, speed, began = os.environ.get("DEMO_AT"), float(os.environ.get("DEMO_SPEED") or 0), float(os.environ.get("DEMO_BEGAN") or 0)
    if at:
        start = _dt.datetime.fromtimestamp(float(at), _dt.timezone.utc)
        install(start + _dt.timedelta(seconds=(REAL_TIME() - began) * speed), speed)
        claude_at_home()
