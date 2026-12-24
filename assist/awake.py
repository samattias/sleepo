"""Is this Mac really awake, and keep it so while a refresh runs (Sam, 23 Dec 2026: "Fix the refresh").

Overnight macOS wakes for a few seconds every quarter of an hour with the screen off ("dark wake"), and programs run then.
The morning refresh started in one of those: it froze when the Mac went back to sleep and went on hours later (22 Dec 2026:
4.6 hours, 23 Dec: 2.9), its calls to Teams and Slack broken. So a scheduled run waits for a full wake (`is_awake`), and a
run holds off idle sleep while it works (`hold`: closing the lid still sleeps the Mac).

`stream` runs one step and stops it, with everything it started, when it takes too long. Its limit counts time awake only
(time.monotonic stands still while a Mac sleeps), so closing the lid does not fail a step.
"""
import contextlib
import os
import re
import signal
import subprocess
import sys
import threading
import time

GRAPHICS = 2   # "System Capabilities": processor 1, graphics 2, sound 4, network 8; a dark wake has no graphics


def is_awake():
    """True in a full wake (the display may be off), False in a dark wake. True when macOS does not say."""
    try:
        out = subprocess.run(["/usr/sbin/ioreg", "-n", "IOPMrootDomain", "-r", "-d1"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return True
    m = re.search(r'"System Capabilities" = (\d+)', out or "")
    return bool(int(m.group(1)) & GRAPHICS) if m else True


@contextlib.contextmanager
def hold():
    """No idle sleep while inside. caffeinate watches this process too, so it never outlives the server."""
    p = None
    if sys.platform == "darwin":
        try:
            p = subprocess.Popen(["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())], stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass
    try:
        yield
    finally:
        if p:
            p.terminate()
            p.wait()


class Clock:
    """Seconds since it was made, and how many of them the Mac slept."""
    def __init__(self):
        self.wall, self.mono = time.time(), time.monotonic()

    def asleep(self):
        return max(0, round((time.time() - self.wall) - (time.monotonic() - self.mono)))


def _children(pid):
    out = subprocess.run(["/usr/bin/pgrep", "-P", str(pid)], capture_output=True, text=True).stdout.split()
    return [int(x) for x in out if x.isdigit()]


def kill_tree(pid):
    """Stop a process and everything it started."""
    kids = _children(pid)
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.kill(pid, sig)
        except (ProcessLookupError, PermissionError):
            pass
        if sig == signal.SIGTERM:
            time.sleep(1)
    for k in kids:
        kill_tree(k)


def stream(cmd, cwd, env=None, on_line=print, limit=None):
    """Run a command, handing each line it prints to on_line. Returns (exit code, stopped): stopped is True when it took
    longer than `limit` seconds awake."""
    p = subprocess.Popen(cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
    stopped, done = [], threading.Event()

    def watch():
        end = time.monotonic() + limit
        while not done.wait(min(5, max(0.05, end - time.monotonic()))):
            if time.monotonic() >= end:
                stopped.append(True)
                kill_tree(p.pid)
                return
    if limit:
        threading.Thread(target=watch, name="step-limit", daemon=True).start()
    try:
        for line in p.stdout:
            on_line(line)
        p.wait()
    finally:
        done.set()
        p.stdout.close()
    return p.returncode, bool(stopped)
