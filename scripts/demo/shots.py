"""The README's and the website's pictures (24 Dec 2026), taken from the live demo with Chrome, so they show the app as it is
now and hold only the invented company:

  python scripts/demo/shots.py [--demo FOLDER] [NAME ...]

FOLDER is what build.py --out wrote (built here first when it is left out); NAME takes one picture again (03-inbox, share).
They go to docs/github: screenshots/*.png and share.png, the card a link to the site shows. Look at each before it is kept.
"""
import argparse
import functools
import http.server
import shutil
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode

HERE = Path(__file__).resolve().parent
DOCS = HERE.parent.parent / "docs" / "github"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
QUESTION = "Is splitting Halcyon's cut-over safe to offer? What could go wrong?"   # one of the recorded ones (build.py)
# name: (address in the app, what shots.html does there, how long Chrome lets the page run, in its own fast time)
SHOTS = {"01-actions": ("#/", "", 9), "02-initiatives": ("#/initiatives", "", 9), "03-inbox": ("#/inbox?open=4", "draft", 14),
         "04-meetings": ("#/meetings?open=w2-ga", "", 9), "05-assistant": ("#/inbox?open=4", "ask", 22),
         "06-messages": ("#/messages?open=37", "", 9), "07-tasks": ("#/tasks?open=1", "", 9)}


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def take(name, port, tmp):
    size, out = "1440,900", DOCS / "screenshots" / f"{name}.png"
    if name == "share":
        size, out, page, secs = "1200,630", DOCS / "share.png", "share.html", 9
    else:
        at, do, secs = SHOTS[name]
        page = "shots.html?" + urlencode({"at": at, "do": do, "ask": QUESTION})
    out.parent.mkdir(parents=True, exist_ok=True)
    new = tmp / f"{name}.png"
    for n in range(3):   # Chrome sometimes takes it before the page is drawn (a blank Initiatives page, 24 Dec 2026): the page says when it is ready
        new.unlink(missing_ok=True)
        r = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run", f"--user-data-dir={tmp / f'chrome-{name}-{n}'}", f"--window-size={size}",
                            "--force-device-scale-factor=2", f"--virtual-time-budget={secs * 1000}", "--dump-dom", f"--screenshot={new}", f"http://127.0.0.1:{port}/{page}"],
                           capture_output=True, timeout=120)
        if new.exists() and b'data-ready="yes"' in r.stdout:
            shutil.move(str(new), out)
            return f"{name}: {out.stat().st_size // 1024} KB" + (f" (try {n + 1})" if n else "")
    return f"{name}: NOT TAKEN, the page was never ready; the picture there was is kept"


def main(names, demo):
    if not Path(CHROME).exists():
        sys.exit("Google Chrome is needed to take the pictures.")
    tmp = Path(tempfile.mkdtemp(prefix="sleepo-shots-"))
    try:
        if not demo:
            demo = tmp / "built"
            subprocess.run([sys.executable, "-W", "ignore", str(HERE / "build.py"), "--out", str(demo)], check=True)
        site = tmp / "site"
        site.mkdir()
        (site / "demo").symlink_to(Path(demo).resolve())
        for f in ("shots.html", "share.html"):
            shutil.copy(HERE / f, site / f)
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(site)))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        with ThreadPoolExecutor(4) as pool:
            for line in pool.map(lambda n: take(n, srv.server_address[1], tmp), names):
                print(line)
        srv.shutdown()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("names", nargs="*", metavar="NAME", help=f"{', '.join(SHOTS)}, share; all when left out")
    a.add_argument("--demo", help="the demo's folder, as build.py --out wrote it")
    x = a.parse_args()
    if set(x.names) - {*SHOTS, "share"}:
        a.error(f"no such picture: {', '.join(sorted(set(x.names) - {*SHOTS, 'share'}))}")
    main(x.names or [*SHOTS, "share"], x.demo)
