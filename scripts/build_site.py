"""SleePO's website, built from its GitHub README (Sam, 25 Nov 2026: "a website for SleePO that I can use to promote it that
would link to the GitHub and installation instructions ... as the application also updates with new features and
capabilities, the website remains synchronized").

The README is the one source. The page lays out its sections (the tagline, Why SleePO, What it does, It learns your job, the
recommended apps, Private by design, Quick start, Questions) and the newest entries of CHANGELOG.md, and is written as docs/index.html beside
the images the README already uses (docs/screenshots, docs/apps, docs/logo.svg), so a static host serves the docs/ folder as
it is (GitHub Pages: deploy from a branch, main, /docs). scripts/export_code.py builds it on every export from the scrubbed
README, so the page pushed always says what the README pushed with it says, and it goes through the same check for private
terms. When the README no longer has a section the page needs, the build stops (the export exits 1) instead of leaving the
site behind; tests/test_build_site.py builds the real README.

  python3 scripts/build_site.py --repo DIR [--url https://github.com/OWNER/REPO]

DIR holds README.md (and CHANGELOG.md, docs/). Without --url the GitHub address comes from DIR's git remote. The README may
say {{REPO_URL}} where the address goes; the export fills it in. Needs markdown-it-py (installed in SleePO's venv).

The look (Sam, 16 Dec 2026: "design improvements that make it look better, but keep the overall design kind of simple and
minimalist but elegant, it should be eye-catching with some cool animation"): the hero is the night SleePO works through,
stars and a sleeping logo whose z's drift up, the headline arriving word by word, and the laptop opening onto a lime
dawn; the header is clear over the night and light after it, with a thin lime bar for how far you have read. Below it the
page stays the light, square-carded one it was: the Why statement lights up word by word as you scroll, features are
numbered and their screenshots tilt into place, cards carry a soft lime spotlight under the pointer, the install steps are
a timeline whose line fills as you read, answers open smoothly. Every motion is CSS or a few lines of script, and none of
it runs when the viewer asks for reduced motion.

Less to read (Sam, 16 Dec 2026: "It's still very text heavy ... the screenshot is good, but it's too much information and
nobody's gonna look at it"): every piece of the README the site shows may carry its one line for the site, kept beside it as
<!-- short: ... --> (GitHub does not show comments), and the site says that line; without one it shows the README's words.
Install steps keep their commands to copy; a long one shows its first lines and Show all. The hero plays SleePO itself in
three scenes instead of the screenshot. Granola and FluidVoice are a quiet line under the install steps, no longer in the hero.
Then, same day ("I think you've reduced some of the text too much ... the screenshots ... are just a bit too information
overload ... make it look cleaner and more like the actual app"): a feature's short line carries a few bullets ("- " lines in
the same comment); only the features the README marks <!-- site: screenshot --> show theirs, as large rows first, the rest
are cards; What's new shows the newest four entries in full as a dated list; the animation is drawn in the app's own frame
(top bar, sidebar, square cards, tags, lime buttons): the morning refresh in dark mode, Actions, the Inbox's draft card.

The live demo (24 Dec 2026): when the folder has docs/demo (scripts/demo/build.py, run by the export), "Try the live demo" is
the page's first button, and a feature whose README part says <!-- demo: #/inbox?open=4 --> links to that place in it. A link
shared in Slack, Teams or LinkedIn shows docs/share.png when there is one, else the README's main screenshot.
"""
import html
import random
import re
import struct
import subprocess
import sys
from datetime import date
from pathlib import Path

TOKEN, SITE = "{{REPO_URL}}", "{{SITE_URL}}"   # the README's stand-ins for the repository's and the website's address
# the README's "## " sections the page is made of: key -> how the heading starts
NEED = {"why": "Why", "features": "What it does", "roles": "It learns your job", "apps": "Recommended",
        "private": "Private by design", "install": "Quick start", "faq": "Questions"}
CHANGES = 4   # newest changelog entries shown


def git_url(folder):
    """The repository's web address from its git remote, or None."""
    try:
        u = subprocess.run(["git", "-C", str(folder), "remote", "get-url", "origin"], capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception:
        return None
    m = re.match(r"(?:https://|git@)(github\.com)[/:]([^/]+)/([^/]+?)(?:\.git)?/?$", u)
    return f"https://{m.group(1)}/{m.group(2)}/{m.group(3)}" if m else None


def fill(text, url, domain=None):
    return text.replace(TOKEN, url).replace(SITE, site_url(url, domain) or "")


def slug(heading):
    """GitHub's anchor for a heading."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def split(text, level):
    """[(heading, body)] at "## " or "### " headings (never inside a code block); the text before the first is under ""."""
    mark, parts, head, buf, code = "#" * level + " ", [], "", [], False
    for line in text.splitlines():
        if line.startswith("```"):
            code = not code
        if not code and line.startswith(mark):
            parts.append((head, "\n".join(buf)))
            head, buf = line[len(mark):].strip(), []
        else:
            buf.append(line)
    parts.append((head, "\n".join(buf)))
    return [(h, re.sub(r"(?m)^---\s*$", "", b).strip()) for h, b in parts]


def _md():
    try:
        from markdown_it import MarkdownIt
    except ImportError:
        raise SystemExit("build_site: needs markdown-it-py (pip install markdown-it-py)")
    return MarkdownIt("commonmark", {"html": True}).enable("table")


def site_url(url, domain=None):
    """Where the page is served: the custom domain (docs/CNAME), else GitHub Pages' own address for the repository."""
    if domain:
        return f"https://{domain.strip().strip('/')}/"
    m = re.match(r"https://github\.com/([^/]+)/([^/]+)$", url or "")
    return f"https://{m.group(1).lower()}.github.io/{m.group(2)}/" if m else None


SHORT = re.compile(r"<!--\s*short:\s*(.+?)\s*-->", re.S)


def short(text):
    """The website's one line for a piece of the README, kept beside it as <!-- short: ... --> (GitHub does not show it), and
    the text without it. Sam, 16 Dec 2026: "It's still very text heavy": the README keeps the full story for GitHub, the
    site says each thing in a line. None when the piece has no short line: the site then shows the README's own words."""
    m = SHORT.search(text)
    if not m:
        return None, text
    return " ".join(re.split(r"\n\s*- ", m.group(1), maxsplit=1)[0].split()), SHORT.sub("", text)


def points(text):
    """The few bullets a feature's short line carries ("- " lines inside the same comment), for its card on the site
    (Sam, 16 Dec 2026: "for each of the what it does, maybe you can add a few bullet points")."""
    m = SHORT.search(text)
    return [" ".join(b.split()) for b in re.findall(r"(?m)^\s*- (.+)$", m.group(1))] if m else []


# A feature whose README part says this shows its screenshot on the site; the rest are cards (Sam, 16 Dec 2026: "one for
# each element is probably a bit much"). With no feature marked, every screenshot shows.
SCREEN = "<!-- site: screenshot -->"
DEMO = re.compile(r"<!--\s*demo:\s*(\S+)\s*-->\n?")   # where the live demo shows a feature


ICONS = {   # line icons for the hero animation, in the app's style (24-unit grid, drawn in currentColor)
    "assistant": '<path d="M11 3l1.7 4.6L17.3 9.3l-4.6 1.7L11 15.6 9.3 11 4.7 9.3l4.6-1.7z"/><path d="M18.5 14.5l.8 2 2 .8-2 .8-.8 2-.8-2-2-.8 2-.8z"/>',
    "actions": '<path d="M13 2.5L4.5 13.5H11l-1 8 8.5-11H12z"/>',
    "tasks": '<path d="M3.5 6.5l1.6 1.6 3-3M3.5 15.5l1.6 1.6 3-3M11.5 6h9M11.5 10h6M11.5 15h9M11.5 19h6"/>',
    "initiatives": '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.8"/><circle cx="12" cy="12" r="1.2"/>',
    "meetings": '<rect x="3.5" y="5" width="17" height="15.5" rx="2"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
    "inbox": '<path d="M3.5 13.5L6.5 5h11l3 8.5V19a1.5 1.5 0 0 1-1.5 1.5H5A1.5 1.5 0 0 1 3.5 19z"/><path d="M3.5 13.5h5l1 2.5h5l1-2.5h5"/>',
    "messages": '<path d="M3.5 4.5h12v9h-7l-5 4z"/><path d="M18.5 8.5h2v11l-3.5-2.8H10.5v-3"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>',
    "refresh": '<path d="M20 11a8 8 0 0 0-14.6-4.6L3.5 8.5M3.5 4v4.5H8M4 13a8 8 0 0 0 14.6 4.6l1.9-2.1M20.5 20v-4.5H16"/>',
    "moon": '<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>',
    "mail": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3.5 7l8.5 6 8.5-6"/>',
    "mic": '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21"/>',
    "reply": '<path d="M9.5 14.5L4.5 9.5l5-5"/><path d="M4.5 9.5h10a5.5 5.5 0 0 1 5.5 5.5v4.5"/>',
    "replyall": '<path d="M12 14.5l-5-5 5-5M7.5 14.5l-5-5 5-5"/><path d="M7 9.5h8a5.5 5.5 0 0 1 5.5 5.5v4.5"/>',
    "forward": '<path d="M14.5 14.5l5-5-5-5"/><path d="M19.5 9.5h-10A5.5 5.5 0 0 0 4 15v4.5"/>',
    "brief": '<path d="M6 3.5h9l4 4v13H6z"/><path d="M14.5 3.5v4.5H19M9 12h7M9 15.5h7"/>',
    "send": '<path d="M20.5 3.5L10 14M20.5 3.5l-6.5 17-4-6.5-6.5-4z"/>',
    "promise": '<path d="M12 21s-7.5-4.6-7.5-10.4A4.1 4.1 0 0 1 12 8.3a4.1 4.1 0 0 1 7.5 2.3C19.5 16.4 12 21 12 21z"/>',
    "pen": '<path d="M4 20l1-4.5L16 4.5l3.5 3.5-11 11z"/>',
    "copy": '<rect x="8.5" y="8.5" width="12" height="12" rx="2"/><path d="M15.5 8.5V5a1.5 1.5 0 0 0-1.5-1.5H5A1.5 1.5 0 0 0 3.5 5v9A1.5 1.5 0 0 0 5 15.5h3.5"/>',
    "outlook": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3.5 7l8.5 6 8.5-6"/><path d="M15 15.5h6"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "x": '<path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "arrow": '<path d="M5 12h14M13 6l6 6-6 6"/>',
    "up": '<path d="M12 19V5M6 11l6-6 6 6"/>',
    "ask": '<path d="M12 20.5a8.5 8.5 0 1 0-7.6-4.7L3.5 20.5l4.7-.9A8.5 8.5 0 0 0 12 20.5z"/>',
}
CURSOR = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 3l14 8.2-6.2 1.5L9.6 19z" fill="#0a0a0a" stroke="#fff" '
          'stroke-width="1.6" stroke-linejoin="round"/></svg>')
PAUSE = ('<svg class="i-pause" viewBox="0 0 16 16" aria-hidden="true"><path d="M5 3.5v9M11 3.5v9" stroke="currentColor" stroke-width="2" '
         'stroke-linecap="round"/></svg><svg class="i-play" viewBox="0 0 16 16" aria-hidden="true"><path d="M5 3.2v9.6L12.6 8z" '
         'fill="currentColor"/></svg>')
# The hero animation's three scenes (Sam, 16 Dec 2026: "an animated view of what the app does that's digestible", then
# "cleaner and more like the actual app"). The people and subjects are made up, like the screenshots'.
STORY = ("Reads overnight", "One list by morning", "Replies, facts checked")
RAIL = (("assistant", "Assistant"), ("actions", "Actions"), ("tasks", "Tasks"), ("initiatives", "Initiatives"),
        ("meetings", "Meetings"), ("inbox", "Inbox"), ("messages", "Messages"))
PHASES = (("mail", "Mail", 128, "new emails"), ("meetings", "Calendar", 9, "meetings today"),
          ("messages", "Teams and Slack", 42, "messages"), ("mic", "Call notes", 6, "recordings"),
          ("reply", "Replies", 4, "drafted for you"), ("brief", "Briefs", 3, "meetings prepared"))
REPLY = ("Hi Priya,\n\nHappy to own the product section. You'll have the outline by Wednesday: the three bets for 2027 and "
         "what we stop to fund them.\n\nWould 20 minutes on Thursday help before it goes to the board?")


def _u(css):
    """In the animation's styles "1.3u" is 1.3 of its unit (--u: 1% of the screen's width on a laptop, 2.55% on a phone)."""
    return re.sub(r"(?<![\w.#-])(-?\d*\.?\d+)u\b", lambda m: "var(--u)" if m.group(1) == "1" else f"calc({m.group(1)} * var(--u))", css)


DEMO_CSS = _u("""
/* the hero animation: SleePO itself, simplified (Sam, 16 Dec 2026: "cleaner and more like the actual app"): the app's top
   bar, sidebar, square cards, grey tags and lime buttons in its palette and type, sized in u (1% of the screen's width, about
   2.5% on a phone, whose screen turns portrait) so it scales like a picture and stays readable */
.demo { --u: 1cqw; --bg: #fafafa; --pn: #fff; --p2: #f3f3f3; --ink: #0a0a0a; --i2: #1c1c1c; --i3: #6e6e70; --ln: #e4e4e4;
  color: var(--ink); font: 400 1.3u/1.4 "Inter", sans-serif; background: var(--bg); text-align: left; }
.demo .dark { --bg: #17181a; --pn: #1e1f22; --p2: #26272b; --ink: #ececec; --i2: #dcdcdc; --i3: #9a9b9f; --ln: #34353a; }
:where(.demo) p { margin: 0; }   /* :where, so each part's own margin wins */
:where(.demo) b { font-weight: 600; }
.demo .scene { position: absolute; inset: 0; opacity: 0; visibility: hidden; transition: opacity .6s ease, visibility 0s linear .6s; }
.demo .scene.on { opacity: 1; visibility: visible; transition: opacity .6s ease; }
.demo svg.i { width: 1.45u; height: 1.45u; flex: none; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round;
  stroke-linejoin: round; }
.dapp { position: absolute; inset: 0; display: grid; grid-template: 5.2u 1fr / 7.6u minmax(0, 1fr); background: var(--bg); color: var(--ink); }
.dtop { grid-column: 1 / -1; display: flex; align-items: center; gap: 2u; padding: 0 1.8u; background: var(--pn); border-bottom: 1px solid var(--ln); }
.dbrand { display: flex; align-items: center; gap: .8u; font: 700 1.55u/1 "Unbounded", sans-serif; letter-spacing: -.02em; }
.dbrand img { display: block; width: 2.5u; height: 2.5u; }
.dsearch { display: flex; align-items: center; gap: .8u; width: 36u; margin: 0 auto; padding: .7u 1.3u; border: 1px solid var(--ln);
  border-radius: 99u; color: var(--i3); font-size: 1.2u; }
.dright { display: flex; align-items: center; gap: 1.3u; color: var(--i2); }
.dme { display: grid; place-items: center; width: 2.9u; height: 2.9u; border-radius: 50%; border: 1px solid var(--ln); background: var(--p2);
  font-size: 1.05u; font-weight: 600; }
.drail { display: flex; flex-direction: column; align-items: center; gap: 1.15u; padding-top: 1.5u; border-right: 1px solid var(--ln); }
.dri { display: flex; flex-direction: column; align-items: center; gap: .3u; font-size: 1u; color: var(--i2); }
.dri .tile { position: relative; display: grid; place-items: center; width: 4.4u; height: 3.5u; border-radius: 1u; }
.dri .tile svg.i { width: 2u; height: 2u; stroke-width: 1.6; }
.dri.on { color: var(--ink); font-weight: 600; }
.dri.on .tile { background: var(--accent); color: #0a0a0a; }
.dri .badge { position: absolute; top: -.6u; right: -.2u; display: grid; place-items: center; min-width: 1.7u; height: 1.7u; padding: 0 .4u;
  border-radius: 99u; border: 1px solid var(--ln); background: var(--pn); color: var(--ink); font: 600 .9u/1 "Inter", sans-serif; }
.dri .badge.hot { border-color: var(--hot); background: var(--hot); color: #fff; }
.dmain { min-width: 0; overflow: hidden; padding: 2.4u 3u; }
.dpill { position: relative; display: inline-flex; align-items: center; gap: .55u; padding: .55u 1.25u; border-radius: 99u; font-size: 1.15u;
  font-weight: 600; white-space: nowrap; color: var(--ink); }
.dpill.lime { background: var(--accent); color: #0a0a0a; }
.dpill.black { background: #0a0a0a; color: #fff; }
.dpill.line { border: 1px solid var(--ln); background: var(--pn); }
.dtag { display: inline-flex; align-items: center; padding: .25u .85u; border-radius: 99u; background: var(--p2); color: var(--i2);
  font-size: 1.05u; font-style: normal; white-space: nowrap; }
.dtag.hot { color: var(--hot); }
.dav { flex: none; display: grid; place-items: center; width: 3u; height: 3u; border-radius: 50%; border: 1px solid var(--ln);
  background: var(--pn); color: var(--i2); font-size: 1.05u; font-weight: 600; }
.dav.lime { border-color: var(--accent); background: var(--accent); color: #0a0a0a; }
.dcard { border: 1px solid var(--ln); background: var(--pn); }
.dmuted { color: var(--i3); }
.demo .cursor { position: absolute; left: 62%; top: 58%; z-index: 2; width: 2.6u; height: 2.6u; opacity: 0; pointer-events: none; }
.demo .cursor svg { display: block; width: 100%; height: 100%; filter: drop-shadow(0 .3u .5u rgba(0,0,0,.35)); }
.demo .cursor::before { content: ""; position: absolute; left: -.9u; top: -.9u; width: 2.2u; height: 2.2u; border-radius: 50%;
  border: .25u solid #0a0a0a; opacity: 0; }

/* 1: the morning refresh, in the app's dark mode */
.night .dmain { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 1u; padding-bottom: 3.5u; }
.night .clock { font: 700 4.4u/1 "Unbounded", sans-serif; letter-spacing: -.03em; font-variant-numeric: tabular-nums; }
.night .reading { margin-bottom: 1.4u; color: var(--i3); font-size: 1.35u; }
.drefresh { width: 46u; }
.drefresh .dh { display: flex; align-items: center; gap: .9u; padding: 1.2u 1.8u; border-bottom: 1px solid var(--ln); }
.drefresh .dh .dmuted { margin-left: auto; font-size: 1.1u; }
.dphases { list-style: none; margin: 0; padding: .6u 0; }
.dphases li { display: grid; grid-template-columns: 2u 11u minmax(0, 1fr) 1.7u; align-items: center; gap: .9u; padding: .7u 1.8u;
  color: var(--i3); font-size: 1.2u; }
.dphases li b { color: var(--ink); }
.dphases em { margin-right: .4u; font-style: normal; font-weight: 600; color: var(--ink); font-variant-numeric: tabular-nums; }
.dphases li.busy svg.i, .dphases li.done svg.i { color: var(--accent); }
.dphases .st { position: relative; justify-self: end; width: 1.6u; height: 1.6u; border-radius: 50%; border: .2u solid var(--ln); }
.dphases li.busy .st { border-top-color: var(--accent); animation: d-spin .8s linear infinite; }
.dphases li.done .st { border-color: var(--accent); background: var(--accent); }
.dphases li.done .st::after { content: ""; position: absolute; left: .38u; top: .12u; width: .38u; height: .7u; border: solid #0a0a0a;
  border-width: 0 .18u .18u 0; transform: rotate(45deg); }
.night .t2, .night.finished .t1 { display: none; }
.night.finished .t2 { display: inline; }

/* 2: Actions, the first page: the few things that need you now */
.dhead { display: flex; align-items: baseline; gap: 1.2u; margin-bottom: 1.4u; }
.dhead b { font-size: 2.9u; font-weight: 650; line-height: 1; letter-spacing: -.02em; }
.dhead span { color: var(--i3); font-size: 1.45u; }
.dask { display: flex; align-items: center; gap: 1u; padding: .45u .5u .45u .8u; border-radius: 99u; background: var(--accent); color: #0a0a0a; }
.dask img { display: block; width: 2.1u; height: 2.1u; }
.dask .field { flex: 1; min-width: 0; overflow: hidden; padding: .55u 1.3u; border-radius: 99u; background: #fff; color: #707072;
  font-size: 1.15u; white-space: nowrap; text-overflow: ellipsis; }
.dask .a { display: inline-flex; align-items: center; gap: .5u; padding: 0 .7u; font-size: 1.15u; font-weight: 600; white-space: nowrap; }
.list .dask, .dlist { max-width: 80u; }
.list .dask { margin-bottom: 1.8u; }
.drow { display: flex; gap: 1.4u; padding: 1.3u 1.7u; }
.drow + .drow { border-top: 1px solid var(--ln); }
.drow .dav { width: 3.9u; height: 3.9u; font-size: 1.3u; }
.drow .dav svg.i { width: 1.8u; height: 1.8u; }
.drow .rt, .dm .rt { display: flex; flex: 1; flex-direction: column; gap: .25u; min-width: 0; }
.drow .t, .dm .t { display: flex; gap: 1u; font-size: 1.25u; }
.drow .t { font-size: 1.6u; }
.drow .t b, .dm .t b { flex: 1; min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.drow .t time, .dm .t time { color: var(--i3); font-size: 1.05u; white-space: nowrap; }
.drow .t time { font-size: 1.25u; }
.drow .s, .dm .s { overflow: hidden; color: var(--i2); font-size: 1.1u; white-space: nowrap; text-overflow: ellipsis; }
.drow .s { font-size: 1.35u; }
.drow .f { display: flex; align-items: center; gap: .6u; margin-top: .5u; }
.drow .dtag { font-size: 1.2u; }
.drow .acts { display: flex; align-items: center; gap: 1.1u; margin-left: auto; color: var(--i3); font-size: 1.25u; }
.drow .dpill { padding: .5u 1.3u; font-size: 1.25u; }

/* 3: the Inbox, the email open with its reply already written */
.reply .dmain { display: grid; grid-template-columns: 27u minmax(0, 1fr); padding: 0; }
.dmails { overflow: hidden; padding-top: 1.6u; border-right: 1px solid var(--ln); background: var(--pn); }
.dseg { display: inline-flex; gap: .2u; margin: 0 1.5u 1.1u; padding: .3u; border-radius: 99u; background: var(--p2); font-size: 1.1u; }
.dseg span { display: inline-flex; align-items: center; gap: .45u; padding: .4u 1u; border-radius: 99u; color: var(--i2); }
.dseg span.on { background: var(--pn); color: var(--ink); font-weight: 600; box-shadow: 0 0 0 1px var(--ln); }
.dchips { display: flex; gap: .5u; padding: 0 1.5u 1.1u; border-bottom: 1px solid var(--ln); }
.dchip { padding: .3u .9u; border-radius: 99u; border: 1px solid var(--ln); font-size: 1u; white-space: nowrap; }
.dchip.on { border-color: #0a0a0a; background: #0a0a0a; color: #fff; }
.dchip i { font-style: normal; color: var(--hot); }
.dday { padding: .8u 1.5u .5u; font-size: 1.05u; font-weight: 600; }
.dm { display: flex; gap: 1u; padding: .95u 1.5u; border-top: 1px solid var(--ln); }
.dm.on { background: var(--p2); box-shadow: inset .25u 0 0 var(--accent); }
.dm .s b { color: var(--ink); }
.dm .f { margin-top: .3u; color: var(--i3); font-size: 1u; }
.dneed { display: inline-flex; align-items: center; gap: .4u; padding: .15u .75u; border-radius: 99u; border: 1px solid rgba(224,0,111,.35);
  background: rgba(224,0,111,.06); color: var(--hot); font-size: 1u; white-space: nowrap; }
.dneed::before { content: ""; width: .55u; height: .55u; border-radius: 50%; background: var(--hot); }
.dread { position: relative; min-width: 0; overflow: hidden; padding: 1.3u 2.2u; }
.dtb { display: flex; align-items: center; gap: 1.6u; margin-bottom: 1.2u; font-size: 1.15u; white-space: nowrap; }
.dtb > span { display: inline-flex; align-items: center; gap: .5u; }
.dsubj { margin-bottom: 1.3u; font-size: 1.45u; font-weight: 600; }
.dpanel { padding: 0 1.6u 1.4u; border: 1px solid var(--ln); border-radius: 1.2u; background: var(--pn); }
.dtabs { display: flex; gap: 2u; margin-bottom: 1.3u; border-bottom: 1px solid var(--ln); font-size: 1.15u; }
.dtabs span { display: inline-flex; align-items: center; gap: .5u; padding: 1.05u 0 .95u; color: var(--i2); white-space: nowrap; }
.dtabs span.on { color: var(--ink); font-weight: 600; box-shadow: inset 0 -.25u 0 var(--accent); }
.ddraft { padding: 1.3u 1.6u; border: 1px dashed #b5b5b5; border-radius: 1u; }
.ddraft .dh { display: flex; gap: 1u; }
.ddraft .who { display: flex; flex: 1; flex-wrap: wrap; align-items: center; gap: .3u .7u; font-size: 1.1u; }
.ddraft .who b { font-size: 1.25u; }
.ddraft .who .to { flex-basis: 100%; color: var(--i2); }
.ddraft .ready { display: inline-flex; align-items: center; gap: .35u; margin-left: auto; color: var(--i3); }
.dtyped { min-height: 10.4u; margin: 1u 0 0 4u; color: var(--i2); font-size: 1.25u; line-height: 1.55; white-space: pre-line; }
.dtyped.typing::after { content: ""; display: inline-block; width: .16u; height: 1.6u; margin-left: .15u; vertical-align: -.25u;
  background: var(--ink); animation: caret 1s steps(1) infinite; }
.ddraft .btns { display: flex; gap: 1.1u; margin: 1.1u 0 0 4u; }
.dfacts { display: flex; align-items: center; gap: .8u; margin-top: 1.1u; padding: .95u 1.5u; border: 1px solid var(--ln); border-radius: 1u;
  font-size: 1.2u; white-space: nowrap; }
.dfacts span { min-width: 0; overflow: hidden; color: var(--i3); text-overflow: ellipsis; }
.dpanel .dask { margin: 1.1u 0 0; }
.dtoast { position: absolute; left: 50%; bottom: 2.2u; display: inline-flex; align-items: center; gap: .7u; padding: .85u 1.6u;
  border-radius: 99u; background: #0a0a0a; color: #fff; font-size: 1.1u; white-space: nowrap; opacity: 0; transform: translateX(-50%);
  box-shadow: 0 1u 2.4u -1u rgba(0,0,0,.45); }
.dtoast svg.i { color: var(--accent); }

@media (prefers-reduced-motion: no-preference) {
  .night.on .clock { animation: d-rise .7s var(--ease) .1s both; }
  .night.on .reading { animation: d-rise .7s var(--ease) .2s both; }
  .night.on .drefresh { animation: d-rise .8s var(--ease) .35s both; }
  .night:not(.finished) .spinic svg { animation: d-spin 1.1s linear infinite; }
  .list.on .dhead { animation: d-rise .6s var(--ease) .1s both; }
  .list.on .dask { animation: d-rise .6s var(--ease) .2s both; }
  .list.on .dlist { animation: d-rise .6s var(--ease) .3s both; }
  .list.on .drow { animation: d-rise .6s var(--ease) both; animation-delay: calc(.45s + var(--i) * .22s); }
  .list.on .cursor { animation: d-cursor 1.1s var(--ease) 2.9s both; }
  .list.on .cursor::before { animation: d-click .6s ease-out 4.05s both; }
  .list.on .target { animation: d-ping 1s ease-out 4.05s both; }
  .reply.on .dm { animation: d-rise .5s var(--ease) both; animation-delay: calc(.1s + var(--i) * .07s); }
  .reply.on .dpanel { animation: d-rise .7s var(--ease) .3s both; }
  .reply.on .dfacts { animation: d-rise .5s var(--ease) .9s both; }
  .reply.on .ddraft .btns { animation: d-rise .5s var(--ease) 3.3s both; }
  .reply.on .cursor { animation: d-cursor 1.1s var(--ease) 3.8s both; }
  .reply.on .cursor::before { animation: d-click .6s ease-out 4.95s both; }
  .reply.on .target { animation: d-ping 1s ease-out 4.95s both; }
  .reply.on .dtoast { animation: d-toast .6s var(--ease) 5.2s both; }
}
@keyframes d-rise { from { opacity: 0; transform: translateY(1.4u); } to { opacity: 1; transform: none; } }
@keyframes d-cursor { from { opacity: 0; transform: translate(12u, 9u); } 25% { opacity: 1; } to { opacity: 1; transform: none; } }
@keyframes d-click { from { opacity: .9; transform: scale(.4); } to { opacity: 0; transform: scale(1.6); } }
@keyframes d-ping { from { box-shadow: 0 0 0 0 rgba(200,255,0,.9); } to { box-shadow: 0 0 0 1.4u rgba(200,255,0,0); } }
@keyframes d-toast { from { opacity: 0; transform: translate(-50%, 1.2u); } to { opacity: 1; transform: translate(-50%, 0); } }
@keyframes d-spin { to { transform: rotate(360deg); } }
@keyframes caret { 50% { opacity: 0; } }
@media (max-width: 560px) {
  .demo { --u: 2.55cqw; }
  .dapp { grid-template-columns: minmax(0, 1fr); }
  .drail, .dsearch, .dright .moon, .dmails, .dtb .more, .dtabs .more, .dask .a, .drefresh .dh .dmuted, .drow .acts .opt { display: none; }
  .dright { margin-left: auto; }
  .dmain { padding: 2.2u 2u; }
  .drefresh { width: 100%; }
  .reply .dmain { grid-template-columns: minmax(0, 1fr); }
  .dread { padding: 1.6u 2u; }
  .dtyped, .ddraft .btns { margin-left: 0; }
}
""")


class Page:
    def __init__(self, repo, url, domain=None):
        self.repo, self.url, self.md = Path(repo), url, _md()
        self.site = site_url(url, domain)
        self.live = (self.repo / "docs" / "demo" / "index.html").exists()
        self.anchors = {}

    # ------------------------------------------------------------ text
    def paths(self, s):
        s = re.sub(r'(src|href)="docs/', r'\1="', s)
        if self.site:
            s = s.replace(f'href="{self.site}', 'href="./')
        return re.sub(r'href="#([\w\-]+)"', lambda m: f'href="#{self.anchors.get(m.group(1), m.group(1))}"', s)

    def block(self, text):
        return self.paths(self.md.render(text))

    def inline(self, text):
        return self.paths(self.md.renderInline(text.strip()))

    def line(self, s):
        """A short line as a paragraph."""
        return f"<p>{self.inline(s)}</p>"

    def code(self, s):
        """Every code block gets a Copy button; a long one shows its first lines, with Show all (Copy takes it all)."""
        def box(m):
            long = m.group(0).count("\n") > 8
            return (f'<div class="code{" long" if long else ""}"><button type="button" class="copy">Copy</button>{m.group(0)}'
                    + ('<button type="button" class="more">Show all</button>' if long else "") + "</div>")
        return re.sub(r"(?s)<pre>.*?</pre>", box, s)

    def img(self, rel, alt, cls="", lazy=True):
        size = ""
        p = self.repo / "docs" / rel
        try:
            with open(p, "rb") as f:
                head = f.read(24)
            if head[:8] == b"\x89PNG\r\n\x1a\n":
                w, h = struct.unpack(">II", head[16:24])
                size = f' width="{w // 2}" height="{h // 2}"'
        except OSError:
            pass
        return (f'<img src="{html.escape(rel)}" alt="{html.escape(alt)}"{size}' + (' loading="lazy"' if lazy else "")
                + (f' class="{cls}"' if cls else "") + ">")

    def shot(self, rel, alt, lazy=True):
        return f'<figure class="shot"><div class="chrome"><i></i><i></i><i></i></div>{self.img(rel, alt, lazy=lazy)}</figure>'

    def mark(self, decor=False, size=72):
        """The logo drawn inline, so its zz can drift up as it sleeps; the logo file as it is when it has no zz. decor: a
        second one, which screen readers skip."""
        label = ('aria-hidden="true"' if decor else
                 'role="img" aria-label="SleePO logo: a sleeping face on a bright lime square"')
        try:
            svg = (self.repo / "docs" / "logo.svg").read_text()
        except OSError:
            return f'<img class="mark" src="logo.svg" alt="{"" if decor else "SleePO logo"}" width="{size}" height="{size}">'
        svg = re.sub(r"<\?xml[^>]*>\s*", "", svg).strip()
        head, sep, tail = svg.partition("<!-- zz -->")
        if sep:   # the two paths after the comment are the big z and the small one
            n = 0

            def tag(m):
                nonlocal n
                n += 1
                return f'<path class="z{n}" ' if n <= 2 else m.group(0)
            svg = head + sep + re.sub(r"<path ", tag, tail)
        return svg.replace("<svg ", f'<svg class="mark" width="{size}" height="{size}" {label} ', 1)

    def zs(self):
        """Three z's that float up from the logo as it sleeps (hidden when motion is reduced)."""
        return '<span class="zs" aria-hidden="true"><i>z</i><i>z</i><i>z</i></span>'

    @staticmethod
    def sky():
        """The hero's night: three layers of stars, each one element whose box-shadows are the stars (cheap to draw, and
        each layer twinkles at its own pace), and a shooting star now and then. Placed by a fixed seed, so every build
        draws the same sky."""
        rnd = random.Random(26)
        layers = []
        for k, n, colour in ((1, 80, "rgba(255,255,255,.5)"), (2, 44, "rgba(255,255,255,.75)"), (3, 16, "rgba(236,255,180,.95)")):
            dots = ",".join(f"{rnd.uniform(0, 100):.1f}vw {rnd.randint(0, 1000)}px {colour}" for _ in range(n))
            layers.append(f'<i class="s{k}" style="box-shadow:{dots}"></i>')
        return '<div class="sky" aria-hidden="true">' + "".join(layers) + '<b class="shoot"></b></div>'

    @staticmethod
    def words(tagline):
        """The headline a word at a time, so the words can arrive one after another; the last word is lime."""
        if "<" in tagline:
            return tagline
        ws = tagline.split()
        return " ".join(f'<span class="w{" last" if i == len(ws) - 1 else ""}" style="--i:{i}">{w}</span>' for i, w in enumerate(ws))

    # ------------------------------------------------------------ the hero animation
    def story(self):
        """The three scenes' names above the laptop: which one is playing, how far through it is, and a click to jump to
        one; a pause button (moving content longer than five seconds needs one)."""
        on = ' class="on"'
        tabs = "".join(f'<button type="button" data-go="{i}"{on if i == 1 else ""}><span class="track"><i></i></span>'
                       f'<span class="lab"><em>{i + 1:02d}</em>{html.escape(t)}</span></button>' for i, t in enumerate(STORY))
        return (f'<div class="story">{tabs}<button type="button" class="pause" aria-label="Pause the animation">{PAUSE}</button>'
                "</div>")

    def demo(self):
        """The laptop shows what SleePO does instead of a screenshot (Sam, 16 Dec 2026: the screenshot is "too much
        information and nobody's gonna look at it ... an animated view of what the app does that's digestible", then "make
        it look cleaner and more like the actual app"): three scenes drawn in HTML and CSS in the app's own frame (top bar,
        sidebar, square cards, tags, lime buttons), so they stay sharp at any size and weigh next to nothing. Overnight the
        morning refresh reads everything; by morning Actions lists what needs you; the first reply is already written, for
        you to open in Outlook and send. Without script, or with reduced motion, the Actions scene shows as it is and the
        names above switch scenes. Real screenshots are in the features below."""
        def i(k):
            return f'<svg class="i" viewBox="0 0 24 24" aria-hidden="true">{ICONS[k]}</svg>'
        logo = '<img src="logo.svg" alt="">'
        cursor = f'<i class="cursor">{CURSOR}</i>'

        def shell(active, main, dark=False):
            badges = {"meetings": '<i class="badge">4</i>', "inbox": '<i class="badge hot">2</i>'}
            rail = "".join(f'<span class="dri{" on" if k == active else ""}"><span class="tile">{i(k)}{badges.get(k, "")}</span>{label}</span>'
                           for k, label in RAIL)
            refresh = (f'<span class="dpill lime"><span class="spinic">{i("refresh")}</span><span class="t1">Refreshing</span>'
                       '<span class="t2">Up to date</span></span>') if dark else f'<span class="dpill lime">{i("refresh")}Refresh</span>'
            return (f'<div class="dapp{" dark" if dark else ""}"><div class="dtop"><span class="dbrand">{logo}SleePO</span>'
                    f'<span class="dsearch">{i("search")}Search</span><span class="dright"><span class="moon">{i("moon")}</span>'
                    f'{refresh}<span class="dme">JM</span></span></div><aside class="drail">{rail}</aside>'
                    f'<div class="dmain">{main}</div></div>')

        def row(n, av, title, when, sub, tags, acts):
            return (f'<div class="drow" style="--i:{n}">{av}<div class="rt"><p class="t"><b>{title}</b><time>{when}</time></p>'
                    f'<p class="s">{sub}</p><div class="f">{tags}<span class="acts">{acts}</span></div></div></div>')

        tag = lambda t, c="": f'<i class="dtag{" " + c if c else ""}">{t}</i>'   # noqa: E731
        lime = lambda t, extra="": f'<span class="dpill lime{extra}">{t}</span>'  # noqa: E731
        phases = "".join(f'<li data-at="{500 + n * 600}" data-for="750">{i(k)}<b>{name}</b><span><em data-to="{count}">{count}</em>'
                         f'{what}</span><span class="st"></span></li>' for n, (k, name, count, what) in enumerate(PHASES))
        night = (f'<p class="clock">06:58</p><p class="reading">Reading while you sleep</p><div class="drefresh dcard">'
                 f'<div class="dh">{i("refresh")}<b>Morning refresh</b><span class="dmuted">started 05:30</span></div>'
                 f'<ul class="dphases">{phases}</ul></div>')
        rows = "".join((
            row(0, '<span class="dav">PR</span>', "Board pre-read: the three bets", "2 h ago", "Priya Raman",
                tag("CEO", "hot") + tag("Draft ready"), i("x") + lime("Review the reply" + cursor, " target")),
            row(1, '<span class="dav">LF</span>', "RE: Halcyon Freight: cut-over date", "2 h ago", "Lena Fischer",
                tag("Outside your company") + tag("Draft ready"), i("x") + lime("Review the reply")),
            row(2, '<span class="dav">ES</span>', "Which tier should we quote?", "52 min ago", "Elena Sorensen on Teams", "",
                f'<span class="opt">Open</span>{i("check")}' + lime(i("assistant") + "Draft a reply")),
            row(3, f'<span class="dav lime">{i("tasks")}</span>', "Take the add-on price to Ruth", "", "You said it on Friday's call",
                tag("Due Thursday", "hot") + tag("On your list"), i("check") + f'<span class="dpill line">{i("assistant")}Do it in chat</span>')))
        actions = (f'<div class="dhead"><b>Actions</b><span>Monday 30 November</span></div>'
                   f'<div class="dask">{logo}<span class="field">Ask SleePO anything…</span><span class="a">{i("ask")}Ask</span>'
                   f'<span class="a">{i("meetings")}Prep my next meeting</span></div><div class="dlist dcard">{rows}</div>')
        mails = (("KT", "Kai Tanaka", "09:30", "Design-partner feedback: summary", f'{i("reply")}Replied'),
                 ("LF", "Lena Fischer", "08:12", "RE: Halcyon Freight: cut-over date", '<span class="dneed">Needs response</span>'),
                 ("PR", "Priya Raman", "07:48", "Board pre-read: the three bets", '<span class="dneed">Needs response</span>'),
                 ("DA", "Diego Alvarez", "Fri", "FYI: Larkspur renewal signed", ""),
                 ("RA", "Ruth Adeyemi", "Fri", "Enterprise tier: discount guardrails", f'{i("reply")}Replied'))
        rows = "".join(f'<div class="dm{" on" if who.startswith("Priya") else ""}" style="--i:{n}"><span class="dav">{av}</span>'
                       f'<div class="rt"><p class="t"><b>{who}</b><time>{t}</time></p><p class="s"><b>{subj}</b></p>'
                       f'<p class="f">{foot}</p></div></div>' for n, (av, who, t, subj, foot) in enumerate(mails))
        inbox = (f'<div class="dmails"><div class="dseg"><span class="on">{i("inbox")}Inbox</span><span>{i("pen")}Drafts</span>'
                 f'<span>{i("send")}Sent</span></div><div class="dchips"><span class="dchip on">All</span><span class="dchip">Unread 3</span>'
                 f'<span class="dchip"><i>●</i> Needs response 2</span></div><p class="dday">Today</p>{rows}</div>'
                 f'<div class="dread"><div class="dtb">{lime(i("reply") + "Reply")}<span class="more">{i("replyall")}Reply all</span>'
                 f'<span class="more">{i("forward")}Forward</span><span>{i("brief")}Brief me</span><span class="more">{i("outlook")}Open in Outlook</span></div>'
                 '<p class="dsubj">Board pre-read: the three bets</p><div class="dpanel">'
                 f'<div class="dtabs"><span class="on">{i("reply")}Draft response</span><span>{i("brief")}Create document</span>'
                 f'<span class="more">{i("tasks")}Create task</span></div>'
                 f'<div class="ddraft"><div class="dh"><span class="dav">JM</span><p class="who"><b>You</b>{tag(i("pen") + "Draft")}'
                 f'<span class="dmuted">written for you · 06:12</span><span class="ready">{i("check")}ready to send</span>'
                 f'<span class="to">to Priya Raman</span></p></div><p class="dtyped">{html.escape(REPLY)}</p>'
                 f'<div class="btns"><span class="dpill black">{i("copy")}Copy</span>'
                 f'<span class="dpill line target">{i("outlook")}Open in Outlook{cursor}</span></div></div>'
                 f'<div class="dfacts">{i("search")}<b>5 facts checked</b><span>Thursday\'s leadership notes, the merged roadmap, your calendar</span></div>'
                 f'<div class="dask">{logo}<span class="field">What should change? e.g. shorter, warmer</span>'
                 f'<span class="a">{i("up")}Revise</span><span class="a more">{i("refresh")}Write new</span></div></div>'
                 f'<div class="dtoast">{i("check")}Opened in Outlook. Nothing is sent until you press send.</div></div>')
        said = ("An animation of SleePO at work: overnight its morning refresh reads your mail, calendar, chats and call notes; "
                "by morning the Actions page lists the few things that need you; the reply to the first email is already written, its "
                "facts checked, ready for you to open in Outlook and send.")
        return (f'<figure class="macbook"><div class="lid"><div class="screen"><div class="frame demo" role="img" aria-label="{said}">'
                f'<div class="scene night" aria-hidden="true">{shell("actions", night, dark=True)}</div>'
                f'<div class="scene list on" aria-hidden="true">{shell("actions", actions)}</div>'
                f'<div class="scene reply" aria-hidden="true">{shell("inbox", inbox)}</div>'
                '</div></div></div><div class="base"></div></figure>')

    # ------------------------------------------------------------ the README
    def read(self):
        readme = self.repo / "README.md"
        if not readme.exists():
            raise SystemExit(f"build_site: no README.md in {self.repo}")
        text = fill(readme.read_text(), self.url).replace(site_url(self.url) or SITE, self.site or "")
        top, *rest = split(text, 2)
        found = {}
        for key, start in NEED.items():
            hit = [(h, b) for h, b in rest if h.startswith(start)]
            if not hit:
                raise SystemExit(f"build_site: the README has no section starting \"## {start}\": the website needs it "
                                 "(rename it in scripts/build_site.py NEED if the heading changed)")
            found[key] = hit[0]
            self.anchors[slug(hit[0][0])] = key
        for h, _ in rest:
            self.anchors.setdefault(slug(h), slug(h))
        return top[1], found, dict(rest)

    def hero(self, top):
        m = re.search(r"<b>(.+?)</b>\s*<br>\s*(.+?)</p>", top, re.S)
        if not m:
            raise SystemExit("build_site: the README's opening has no <b>tagline</b><br>summary paragraph")
        tagline, lede = m.group(1).strip(), " ".join(m.group(2).split())
        lede = short(top)[0] or lede
        badges = []
        b = re.search(r'<p align="center">\s*([^<]*·[^<]*?)\s*</p>', top)
        if b:
            badges = [x.strip() for x in b.group(1).replace("&nbsp;", " ").split("·") if x.strip()]
        shot = re.search(r'<img src="docs/(screenshots/[^"]+)" alt="([^"]*)"', top)
        return tagline, lede, badges, shot.groups() if shot else None

    def card(self, title, text):
        s, rest = short(text)
        return f'<div class="card"><h3>{self.inline(title)}</h3><p>{self.inline(s or " ".join(rest.split()))}</p></div>'

    def pillars(self, body):
        intro, _, items = body.partition("\n- ")
        s, intro = short(intro)
        lead = f'<p class="statement">{self.inline(s)}</p>' if s else self.block(intro).replace("<p>", '<p class="statement">', 1)
        cards = []
        for item in re.split(r"\n- ", "- " + items if items else ""):
            m = re.match(r"-?\s*\*\*(.+?)\*\*\s*(.*)", item.strip(), re.S)
            if m:
                cards.append(self.card(m.group(1), m.group(2)))
        return lead, cards

    def features(self, body):
        """The features the README marks with a screenshot first, as large rows with it; the others as cards in a grid. Each
        says its short line and its bullets, numbered in the order shown."""
        found, more = [], []
        for head, text in split(body, 3)[1:]:
            if head.lower().startswith("and more"):
                for item in re.split(r"(?m)^- ", text)[1:]:
                    m = re.match(r"\*\*(.+?)\*\*\s*(.*)", item.strip(), re.S)
                    if m:
                        more.append(self.card(m.group(1), m.group(2)))
                continue
            s, rest = short(text)
            at, rest = DEMO.search(text), DEMO.sub("", rest)
            shot = re.search(r'<img src="docs/(screenshots/[^"]+)" alt="([^"]*)"', rest)
            words = self.line(s) if s else self.block(re.sub(r'<p align="center">.*?</p>', "", rest.replace(SCREEN, ""), flags=re.S).strip())
            pts = points(text)
            if pts:
                words += '<ul class="pts">' + "".join(f"<li>{self.inline(x)}</li>" for x in pts) + "</ul>"
            if at and self.live:
                words += f'<p class="try"><a href="demo/{html.escape(at.group(1))}">Try it in the demo<span aria-hidden="true">→</span></a></p>'
            found.append((head, words, shot.groups() if shot else None, SCREEN in text))
        if not found:
            raise SystemExit("build_site: \"What it does\" has no ### features")
        marked = any(f[3] for f in found)
        wide = [f for f in found if f[2] and (f[3] or not marked)]
        rest = [f for f in found if f not in wide]
        rows, cards = [], []
        for n, (head, words, shot, _) in enumerate(wide + rest):
            idx = f'<span class="idx">{n + 1:02d}</span>'
            if n < len(wide):
                rows.append(f'<article class="feature{" flip" if n % 2 else ""}" id="{slug(head)}"><div class="text">{idx}'
                            f'<h3>{self.inline(head)}</h3>{words}</div>{self.shot(*shot)}</article>')
            else:
                cards.append(f'<article class="card fcard" id="{slug(head)}">{idx}<h3>{self.inline(head)}</h3>{words}</article>')
        return rows, cards, more

    def roles(self, body):
        """What someone in each job might ask: the section's line, then its bullets as cards."""
        s, rest = short(body)
        lead, *items = re.split(r"(?m)^- ", rest)
        asks = [m for m in (re.match(r"\*\*(.+?)\.?\*\*\s*(.*)", x.strip(), re.S) for x in items) if m]
        return self.line(s) if s else self.block(lead), [self.card(m.group(1), f"“{' '.join(m.group(2).split()).strip(chr(34))}”") for m in asks]

    def apps(self, body):
        """The recommended apps as one quiet line each, at the end of the install steps (Sam, 16 Dec 2026: "somewhere else on
        the page not like front and center")."""
        s, intro = short(body.split("<table", 1)[0])
        rows = []
        for tr in re.findall(r"<tr>(.*?)</tr>", body, re.S):
            icon = re.search(r'src="docs/(apps/[^"]+)"', tr)
            link = re.search(r'href="([^"]+)"', tr)
            cell = re.search(r'<td valign="top">(.*?)</td>', tr, re.S)
            name = re.search(r"<b><a[^>]*>(.+?)</a></b>", tr)
            if not (cell and name):
                continue
            line, inner = short(cell.group(1))
            what = re.search(r"</b>:\s*([^<]+)", inner)   # "Granola: meeting notes and transcripts"
            rows.append({"icon": icon.group(1) if icon else None, "link": link.group(1) if link else "", "name": name.group(1),
                         "line": line or (what.group(1).strip() if what else "")})
        if not rows:
            raise SystemExit("build_site: the recommended apps table has no rows")
        return s or re.sub(r"<[^>]+>", "", self.md.render(intro)).strip(), rows

    def private(self, body):
        cards = [self.card(m.group(1), m.group(2)) for m in re.finditer(r"(?m)^\|\s*\*\*(.+?)\*\*\s*\|\s*(.+?)\s*\|\s*$", body)]
        if not cards:
            raise SystemExit("build_site: \"Private by design\" has no | **point** | text | rows")
        return cards

    def install(self, body):
        """Each step's short line and its commands to copy; the full guide stays on GitHub."""
        parts = split(body, 3)
        s, rest = short(parts[0][1])
        intro, steps = (self.line(s) if s else self.block(rest)), []
        for head, text in parts[1:]:
            m = re.match(r"Step\s+(\d+):\s*(.+)", head)
            num, title = (m.group(1), m.group(2)) if m else ("", head)
            mark = f'<span class="num">{num}</span>' if num else '<span class="num dot"></span>'
            s, text = short(text)
            inner = (self.line(s) + "".join(self.block(c) for c in re.findall(r"(?ms)^```.*?^```[ \t]*$", text))) if s else self.block(text)
            steps.append(f'<li class="step{" numbered" if num else ""}">{mark}<div><h3>{self.inline(title)}</h3>'
                         f'{self.code(inner)}</div></li>')
        return intro, steps

    def faq(self, body):
        out = []
        for m in re.finditer(r"(?ms)^\*\*(.+?)\*\*\s*(.+?)(?=^\*\*|\Z)", body):
            out.append(f'<details><summary>{self.inline(m.group(1))}</summary><p>{self.inline(" ".join(m.group(2).split()))}</p></details>')
        return out

    def changes(self):
        """The newest entries in full, each under its date (Sam, 16 Dec 2026: "a bit more comprehensive")."""
        p = self.repo / "CHANGELOG.md"
        if not p.exists():
            return []
        out = []
        for head, body in split(p.read_text(), 2)[1:CHANGES + 1]:
            out.append(f'<div class="change"><h3>{html.escape(head)}</h3><div>{self.block(body)}</div></div>')
        return out

    def newest(self):
        """The newest changelog entry's heading (its date), for the hero's "New" pill; None without a changelog."""
        p = self.repo / "CHANGELOG.md"
        entries = split(p.read_text(), 2)[1:] if p.exists() else []
        return entries[0][0] if entries else None

    # ------------------------------------------------------------ the page
    def build(self):
        top, s, rest = self.read()
        tagline, lede, badges, hero_shot = self.hero(top)
        why_lead, pillars = self.pillars(s["why"][1])
        features, fcards, more = self.features(s["features"][1])
        roles_lead, roles = self.roles(s["roles"][1])
        apps_lead, apps = self.apps(s["apps"][1])
        private = self.private(s["private"][1])
        start_intro, steps = self.install(s["install"][1])
        faq = self.faq(s["faq"][1])
        changes = self.changes()
        url = html.escape(self.url)
        guide = f'{url}#{slug(s["install"][0])}'
        plain = re.sub(r"<[^>]+>", "", lede)
        title = re.sub(r"<[^>]+>", "", tagline).rstrip(".")
        said = html.escape(html.unescape(re.sub(r"<[^>]+>", "", tagline)))   # the headline as one phrase, for screen readers
        newest = self.newest() if changes else None
        news = (f'<p class="newsrow"><a class="news" href="#new"><b>New</b><span>Updated {html.escape(newest)}</span>'
                '<span class="arr" aria-hidden="true">→</span></a></p>') if newest else ""
        recommended = "".join(
            f'<a class="rec" href="{html.escape(a["link"])}">' + (self.img(a["icon"], "", "appicon") if a["icon"] else "")
            + f'<span><b>{a["name"]}</b> {self.inline(a["line"])}</span></a>' for a in apps)

        licence = f' · <a href="{url}/blob/main/LICENSE">MIT licence</a>' if (self.repo / "LICENSE").exists() else ""
        share = ""   # a link shared in Slack, Teams or LinkedIn shows the page's title, words and main screenshot
        if self.site:
            site = html.escape(self.site)
            share = f'<link rel="canonical" href="{site}">\n<meta property="og:url" content="{site}">\n'
            card = "share.png" if (self.repo / "docs" / "share.png").exists() else hero_shot and hero_shot[0]
            if card:
                share += (f'<meta property="og:image" content="{site}{html.escape(card)}">\n'
                          '<meta name="twitter:card" content="summary_large_image">\n')
        install = '<a class="btn {} lg" href="#install">Install on your Mac</a>'.format
        code = f'<a class="btn {{}} lg" href="{url}">{GITHUB}View on GitHub</a>'.format
        start, close, top_button = install("primary") + code("outline"), install("dark") + code("outline-dark"), '<a class="btn primary" href="#install">Install</a>'
        if self.live:   # look first, install after
            look = '<a class="btn {} lg" href="demo/">Try the live demo</a>'.format
            start, close = look("primary") + install("outline"), look("dark") + install("outline-dark")
            top_button = '<a class="btn primary" href="demo/">Live demo</a>'
        h = [HEAD.replace("/*$DEMO*/", DEMO_CSS.strip()).replace("$TITLE", html.escape(f"SleePO · {title}")).replace("$DESC", html.escape(plain)).replace("$SHARE\n", share)]
        h.append(f"""<header class="top"><div class="wrap bar">
<a class="brand" href="#"><img src="logo.svg" alt="" width="28" height="28"><span>SleePO</span></a>
<nav><a href="#features">Features</a><a href="#private">Privacy</a><a href="#install">Install</a><a href="#faq">Questions</a></nav>
<div class="cta"><a class="btn ghost" href="{url}">{GITHUB}<span>GitHub</span></a>{top_button}</div>
</div></header>
<main>
<section class="hero">
{self.sky()}
<div class="wrap">
<div class="markwrap">{self.mark()}{self.zs()}</div>
{news}
<h1 aria-label="{said}">{self.words(tagline)}</h1>
<p class="lede">{lede}</p>
<div class="actions">{start}</div>
{'<p class="fine">The real app, on an invented company. No sign-up.</p>' if self.live else ""}
{('<ul class="badges">' + "".join(f"<li>{html.escape(b)}</li>" for b in badges) + "</ul>") if badges else ""}
{self.story()}
{self.demo()}
</div>
<div class="horizon" aria-hidden="true"></div>
</section>

<section id="why"><div class="wrap">
<h2>{self.inline(s["why"][0])}</h2>
<div class="intro">{why_lead}</div>
<div class="grid three">{"".join(pillars)}</div>
</div></section>

<section id="features"><div class="wrap">
<h2>{self.inline(s["features"][0])}</h2>
{"".join(features)}
{('<div class="grid two fcards">' + "".join(fcards) + "</div>") if fcards else ""}
{('<h3 class="sub">And more</h3><div class="grid three">' + "".join(more) + "</div>") if more else ""}
</div></section>

<section id="roles" class="soft"><div class="wrap">
<h2>{self.inline(s["roles"][0])}</h2>
<div class="intro">{roles_lead}</div>
<div class="grid four asks">{"".join(roles)}</div>
</div></section>

<section id="private" class="band"><div class="wrap">
<h2>{self.inline(s["private"][0])}</h2>
<div class="grid three">{"".join(private)}</div>
</div></section>

<section id="install"><div class="wrap">
<h2>{self.inline(s["install"][0])}</h2>
<div class="intro">{start_intro}</div>
<ol class="steps">{"".join(steps)}</ol>
<div class="apps" id="apps"><span class="apps-lead">{self.inline(apps_lead)}</span>{recommended}</div>
<p class="more-link">The full guide, with what to do when something goes wrong, is in the <a href="{guide}">README on GitHub</a>.</p>
</div></section>
""")
        if changes:
            h.append(f"""<section id="new" class="soft"><div class="wrap">
<h2>What's new</h2>
<div class="changes">{"".join(changes)}</div>
<p class="more-link"><a href="{url}/blob/main/CHANGELOG.md">Everything that changed</a></p>
</div></section>
""")
        if faq:
            h.append(f"""<section id="faq"><div class="wrap narrow">
<h2>{self.inline(s["faq"][0])}</h2>
{"".join(faq)}
</div></section>
""")
        h.append(f"""<section class="final"><div class="wrap">
<div class="markwrap">{self.mark(decor=True)}{self.zs()}</div>
<h2>{tagline}</h2>
<div class="actions">{close}</div>
</div></section>
</main>
<footer><div class="wrap foot">
<span class="brand small"><img src="logo.svg" alt="" width="20" height="20"><span>SleePO</span></span>
<span>Code only, no data{licence} · Updated {date.today().strftime("%-d %b %Y")}</span>
<a href="{url}">GitHub</a>
<span class="names">Product names and logos belong to their owners.</span>
</div></footer>
<script>{SCRIPT}</script>
</body>
</html>
""")
        return "".join(h)


def build(repo, url=None, domain=None):
    """Write docs/index.html (and docs/.nojekyll) in the repository folder; returns the page's path. With a domain, also
    docs/CNAME, which is how GitHub Pages keeps a custom domain when it publishes from a branch (Sam, 25 Nov 2026: sleepo.ai):
    a push without it would take the domain off the site."""
    repo = Path(repo)
    url = url or git_url(repo)
    if not url:
        raise SystemExit("build_site: no GitHub address: pass --url or give the folder a git remote")
    page = Page(repo, url, domain).build()
    out = repo / "docs" / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    (out.parent / ".nojekyll").write_text("")   # GitHub Pages serves the folder as it is
    if domain:
        (out.parent / "CNAME").write_text(domain.strip().strip("/") + "\n")
    return out


GITHUB = ('<svg class="gh" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path fill="currentColor" d="M8 0C3.58 0 0 '
          '3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94'
          '-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89'
          '-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53'
          '-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07'
          '-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"/></svg>')

SCRIPT = """
(function () {
  var motion = !matchMedia('(prefers-reduced-motion: reduce)').matches;
  var IO = 'IntersectionObserver' in window;

  // the header is clear over the night sky and light once you are past it
  var top = document.querySelector('.top'), hero = document.querySelector('.hero');
  if (top && hero && IO) {
    new IntersectionObserver(function (e) { top.classList.toggle('light', !e[0].isIntersecting); },
      { rootMargin: '-64px 0px 0px 0px' }).observe(hero);
  }

  // sections rise into view as you scroll; cards in a row follow one another
  if (motion && IO) {
    var els = document.querySelectorAll('main section:not(.hero) h2, .intro, .card, .feature .text, .feature .shot, .step, .change, details, h3.sub, .final .markwrap');
    var io = new IntersectionObserver(function (seen) {
      seen.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } });
    }, { rootMargin: '0px 0px -8% 0px', threshold: 0.08 });
    els.forEach(function (el) {
      var same = Array.prototype.filter.call(el.parentElement.children, function (c) { return c.className === el.className; });
      var i = same.indexOf(el);
      if (i > 0) {   // the delay is for the entrance only: hover effects must not wait for it
        el.style.transitionDelay = Math.min(i, 5) * 90 + 'ms';
        el.addEventListener('transitionend', function () { el.style.transitionDelay = ''; }, { once: true });
      }
    });
    els.forEach(function (el) { el.classList.add('reveal'); io.observe(el); });
  }

  // the Why statement lights up word by word as it scrolls up the page
  var st = document.querySelector('.statement');
  if (st && motion) {
    var words = [];
    (function wrap(node) {
      Array.prototype.slice.call(node.childNodes).forEach(function (c) {
        if (c.nodeType === 1) return wrap(c);
        if (c.nodeType !== 3) return;
        var frag = document.createDocumentFragment();
        c.textContent.split(/(\\s+)/).forEach(function (t) {
          if (!t) return;
          if (/^\\s+$/.test(t)) return frag.appendChild(document.createTextNode(t));
          var s = document.createElement('span');
          s.className = 'w'; s.textContent = t; words.push(s); frag.appendChild(s);
        });
        c.parentNode.replaceChild(frag, c);
      });
    })(st);
    st.classList.add('lit');
    var shown = -1, queued = false;
    var paint = function () {
      queued = false;
      var r = st.getBoundingClientRect(), vh = window.innerHeight;
      var p = (vh * 0.88 - r.top) / (vh * 0.5 + r.height * 0.6);
      var n = Math.max(0, Math.min(words.length, Math.round(p * words.length)));
      if (n === shown) return;
      words.forEach(function (w, i) { w.classList.toggle('on', i < n); });
      shown = n;
    };
    var ask = function () { if (!queued) { queued = true; requestAnimationFrame(paint); } };
    addEventListener('scroll', ask, { passive: true });
    addEventListener('resize', ask);
    paint();
  }

  // a soft lime light follows the pointer across cards
  if (matchMedia('(hover: hover)').matches) {
    document.querySelectorAll('.card').forEach(function (c) {
      c.addEventListener('pointermove', function (e) {
        var r = c.getBoundingClientRect();
        c.style.setProperty('--mx', (e.clientX - r.left) + 'px');
        c.style.setProperty('--my', (e.clientY - r.top) + 'px');
      });
    });
  }

  // the hero animation: three scenes on a loop; the names above jump to one, the round button pauses it, and it stops
  // while off screen. Reduced motion: the Actions scene stays, and the names switch scenes.
  var demo = document.querySelector('.demo'), story = document.querySelector('.story');
  if (demo && story) {
    var scenes = demo.querySelectorAll('.scene'), tabs = story.querySelectorAll('button[data-go]'), hold = story.querySelector('.pause');
    var LEN = [5600, 5400, 7800], cur = 1, timer = null, held = !motion, away = false;
    var typed = demo.querySelector('.dtyped'), full = typed ? typed.textContent : '', typing = null, typeStart = null;
    var phases = demo.querySelectorAll('.dphases li'), clock = demo.querySelector('.clock'), ticking = null;
    var two = function (n) { return (n < 10 ? '0' : '') + n; };
    var tick = function (t) {   // t ms into the night: each phase counts up and ticks in its own moment, the clock runs to 06:58
      var all = true;
      phases.forEach(function (li) {
        var p = Math.max(0, Math.min(1, (t - +li.getAttribute('data-at')) / +li.getAttribute('data-for'))), n = li.querySelector('em');
        n.textContent = Math.round((1 - Math.pow(1 - p, 3)) * +n.getAttribute('data-to'));
        li.classList.toggle('busy', p > 0 && p < 1);
        li.classList.toggle('done', p >= 1);
        if (p < 1) all = false;
      });
      var m = 330 + Math.round(Math.max(0, Math.min(1, t / 4200)) * 88);
      if (clock) clock.textContent = two(Math.floor(m / 60)) + ':' + two(m % 60);
      scenes[0].classList.toggle('finished', all);
    };
    var night = function (delay) {
      clearInterval(ticking);
      var t0 = performance.now() + delay;
      tick(0);
      ticking = setInterval(function () { var t = performance.now() - t0; tick(t); if (t > 4600) clearInterval(ticking); }, 50);
    };
    var settle = function () {   // every scene as it ends, for when it is shown without motion or left early
      clearInterval(ticking); clearInterval(typing); clearTimeout(typeStart);
      tick(1e9);
      if (typed) { typed.textContent = full; typed.classList.remove('typing'); }
    };
    var type = function () {
      typed.textContent = ''; typed.classList.add('typing');
      var i = 0;
      typeStart = setTimeout(function () {
        typing = setInterval(function () {
          i += 2; typed.textContent = full.slice(0, i);
          if (i >= full.length) { clearInterval(typing); typed.classList.remove('typing'); }
        }, 26);
      }, 700);
    };
    var show = function (i, extra) {
      var len = LEN[i] + (extra || 0);
      cur = i; settle();
      scenes.forEach(function (s) { s.classList.remove('on'); });
      void demo.offsetWidth;   // so the scene's own animations start again
      scenes[i].classList.add('on');
      tabs.forEach(function (t, k) { t.classList.toggle('on', k === i); t.classList.toggle('done', k < i); });
      story.style.setProperty('--len', len + 'ms');
      if (motion && !held) { if (i === 0) night(extra || 0); if (i === 2 && typed) type(); }
      clearTimeout(timer);
      if (!held && !away) timer = setTimeout(function () { show((i + 1) % scenes.length); }, len);
    };
    tabs.forEach(function (t, k) { t.addEventListener('click', function () { show(k); }); });
    hold.addEventListener('click', function () {
      held = !held;
      story.classList.toggle('paused', held);
      hold.setAttribute('aria-label', held ? 'Play the animation' : 'Pause the animation');
      if (held) { clearTimeout(timer); settle(); } else show(cur);
    });
    if (IO) new IntersectionObserver(function (e) {
      var was = away; away = !e[0].isIntersecting;
      if (away) clearTimeout(timer); else if (was && !held) show(cur);
    }, { threshold: 0.25 }).observe(demo);
    story.classList.add('ready');
    if (motion) show(0, 1500); else { story.classList.add('still'); show(1); }   // the first night waits for the lid to open
  }

  document.querySelectorAll('.code .more').forEach(function (b) {
    b.addEventListener('click', function () {
      var open = b.parentElement.classList.toggle('open');
      b.textContent = open ? 'Show less' : 'Show all';
    });
  });

  document.querySelectorAll('.code .copy').forEach(function (b) {
    b.addEventListener('click', function () {
      var t = b.nextElementSibling.innerText;
      var done = function () { b.textContent = 'Copied'; b.classList.add('done'); setTimeout(function () { b.textContent = 'Copy'; b.classList.remove('done'); }, 1600); };
      if (navigator.clipboard) navigator.clipboard.writeText(t).then(done, function () {});
    });
  });
})();
"""

HEAD = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>$TITLE</title>
<meta name="description" content="$DESC">
<meta property="og:title" content="SleePO">
<meta property="og:description" content="$DESC">
<meta property="og:type" content="website">
$SHARE
<meta name="theme-color" content="#06070a">
<link rel="icon" href="logo.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Unbounded:wght@500;700&display=swap" rel="stylesheet">
<style>
:root { color-scheme: light; --bg:#fafafa; --panel:#ffffff; --panel2:#f3f3f3; --ink:#0a0a0a; --ink2:#1c1c1c; --ink3:#555; --line:#e4e4e4;
  --dim:#c6c6c6; --accent:#c8ff00; --hot:#e0006f; --night:#06070a; --band:#0a0a0a; --bandink:#f4f4f4;
  --shadow: 0 24px 60px -24px rgba(0,0,0,.28); --ease: cubic-bezier(.2,.7,.2,1); interpolate-size: allow-keywords; }
@media (prefers-color-scheme: dark) {
  :root { color-scheme: dark; --bg:#121315; --panel:#1a1b1e; --panel2:#1d1e21; --ink:#ececec; --ink2:#dcdcdc; --ink3:#a6a6a8; --line:#2e2f34;
    --dim:#46474c; --band:#0b0b0c; --bandink:#ececec; --shadow: 0 24px 60px -24px rgba(0,0,0,.7); }
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; scroll-padding-top: 72px; }
body { margin: 0; background: var(--bg); color: var(--ink); font: 16px/1.6 "Inter", -apple-system, "Segoe UI", Helvetica, Arial, sans-serif;
  -webkit-font-smoothing: antialiased; }
img { max-width: 100%; height: auto; }
a { color: inherit; font-weight: 500; text-decoration: underline; text-decoration-color: var(--accent); text-decoration-thickness: .38em;
  text-underline-offset: -.2em; text-decoration-skip-ink: none; }
a:hover { background: var(--accent); color: #0a0a0a; text-decoration: none; }
::selection { background: var(--accent); color: #0a0a0a; }
.wrap { max-width: 1120px; margin: 0 auto; padding: 0 24px; }
.wrap.narrow { max-width: 820px; }
h1, h2 { font-family: "Unbounded", "Inter", sans-serif; letter-spacing: -.02em; line-height: 1.1; }
h1 { font-size: clamp(36px, 5.6vw, 68px); font-weight: 700; margin: 22px auto 22px; max-width: 1040px; }
h2 { font-size: clamp(28px, 4vw, 44px); font-weight: 700; margin: 0 0 24px; }
h3 { font-size: 19px; font-weight: 650; margin: 0 0 8px; line-height: 1.3; }
p { margin: 0 0 12px; }
code { font: 14px ui-monospace, SFMono-Regular, Menlo, monospace; background: var(--panel2); padding: 1px 5px; }
kbd { font: 13px ui-monospace, SFMono-Regular, Menlo, monospace; border: 1px solid var(--line); border-bottom-width: 2px; padding: 1px 6px;
  background: var(--panel); border-radius: 6px; }
section { padding: clamp(72px, 8vw, 108px) 0; }
section.soft { background: var(--panel2); }
.intro { max-width: 760px; font-size: 18px; color: var(--ink2); margin-bottom: 40px; }

/* header: clear over the night sky, light once past it, a thin lime bar for how far you have read */
.top { position: sticky; top: 0; z-index: 20; color: #f2f3f5; background: rgba(6,7,10,.5);
  -webkit-backdrop-filter: blur(14px) saturate(1.5); backdrop-filter: blur(14px) saturate(1.5);
  border-bottom: 1px solid rgba(255,255,255,.07); transition: background-color .4s ease, border-color .4s ease, color .4s ease; }
.top.light { color: var(--ink); background: color-mix(in srgb, var(--bg) 84%, transparent); border-bottom-color: var(--line); }
.bar { display: flex; align-items: center; gap: 24px; height: 60px; }
.brand { display: inline-flex; align-items: center; gap: 10px; font: 700 18px "Unbounded", sans-serif; text-decoration: none; }
.brand:hover { background: none; color: inherit; }
.brand.small { font-size: 14px; gap: 8px; }
nav { display: flex; gap: 24px; margin-left: 12px; }
nav a { font-weight: 500; text-decoration: none; color: inherit; opacity: .74; padding: 3px 0; transition: opacity .2s ease, box-shadow .2s ease; }
nav a:hover { background: none; color: inherit; opacity: 1; box-shadow: inset 0 -2px 0 var(--accent); }
.cta { margin-left: auto; display: flex; gap: 8px; }
.top .btn.ghost { color: inherit; }
.top .btn.ghost:hover { background: rgba(127,127,127,.16); color: inherit; }

/* pills */
.btn { position: relative; isolation: isolate; overflow: hidden; display: inline-flex; align-items: center; gap: 8px; border-radius: 999px;
  padding: 8px 16px; font-weight: 600; font-size: 15px; text-decoration: none; border: 1px solid transparent; white-space: nowrap; line-height: 1.2;
  transition: transform .2s ease, background-color .2s ease, color .2s ease, border-color .2s ease, box-shadow .25s ease; }
.btn.lg { padding: 13px 24px; font-size: 16px; }
.btn.primary { background: var(--accent); color: #0a0a0a; }
.btn.primary:hover { background: #d4ff3a; color: #0a0a0a; }
.btn.primary::after { content: ""; position: absolute; inset: 0; z-index: -1; transform: translateX(-110%);
  background: linear-gradient(110deg, transparent 35%, rgba(255,255,255,.75) 50%, transparent 65%); }
.btn.primary:hover::after { transform: translateX(110%); transition: transform .8s ease; }
.btn.ghost { color: var(--ink); }
.btn.ghost:hover { background: var(--panel2); color: var(--ink); }
.btn.outline { border-color: var(--ink); color: var(--ink); background: transparent; }
.btn.outline:hover { background: var(--ink); color: var(--bg); }
.btn.dark { background: #0a0a0a; color: #c8ff00; }
.btn.dark:hover { background: #222; color: #c8ff00; }
.btn.outline-dark { border-color: #0a0a0a; color: #0a0a0a; }
.btn.outline-dark:hover { background: #0a0a0a; color: #c8ff00; }
.gh { flex: none; }

/* hero: the night SleePO works through, ending in a lime dawn */
.hero { position: relative; isolation: isolate; overflow: hidden; text-align: center; color: #f2f3f5; margin-top: -61px;
  padding: 136px 0 60px; background: radial-gradient(90% 60% at 50% -12%, #171b26 0%, rgba(23,27,38,0) 70%), var(--night); }
.sky { position: absolute; inset: 0; z-index: -2; pointer-events: none;
  -webkit-mask-image: linear-gradient(#000 25%, transparent 78%); mask-image: linear-gradient(#000 25%, transparent 78%); }
.sky i { position: absolute; top: 0; left: 0; width: 1px; height: 1px; border-radius: 50%; }
.sky .s2 { width: 1.5px; height: 1.5px; }
.sky .s3 { width: 2px; height: 2px; }
.shoot { position: absolute; top: 9%; left: 74%; width: 130px; height: 1px; opacity: 0;
  background: linear-gradient(90deg, #fff, rgba(255,255,255,0)); transform: rotate(-20deg); }
.horizon { position: absolute; z-index: -1; left: 50%; bottom: 0; width: max(1700px, 150%); height: 440px; border-radius: 50%;
  transform: translate(-50%, 74%); background: var(--bg); }
.horizon::before { content: ""; position: absolute; inset: 0; border-radius: 50%;
  box-shadow: 0 0 0 1px rgba(200,255,0,.7), 0 -6px 26px rgba(200,255,0,.45), 0 -40px 120px 6px rgba(200,255,0,.22); }
.markwrap { position: relative; width: fit-content; margin: 0 auto; }
.mark { display: block; overflow: visible; }
.hero .markwrap .mark { box-shadow: 0 0 0 1px rgba(255,255,255,.1), 0 0 64px -4px rgba(200,255,0,.55); }
.zs { position: absolute; left: 80%; top: -4px; pointer-events: none; }
.zs i { position: absolute; left: 0; top: 0; opacity: 0; font: 700 15px/1 "Unbounded", sans-serif; font-style: normal; color: var(--accent); }
.zs i:nth-child(2) { font-size: 19px; }
.zs i:nth-child(3) { font-size: 12px; }
.newsrow { margin: 28px 0 0; }
.news { display: inline-flex; align-items: center; gap: 10px; padding: 4px 14px 4px 4px; border-radius: 999px; font-size: 14px;
  text-decoration: none; color: #d6d9df; border: 1px solid rgba(255,255,255,.13); background: rgba(255,255,255,.04);
  transition: background-color .2s ease, border-color .2s ease; }
.news b { background: var(--accent); color: #0a0a0a; border-radius: 999px; padding: 2px 10px; font-size: 12px; }
.news .arr { transition: transform .25s var(--ease); }
.news:hover { background: rgba(255,255,255,.09); border-color: rgba(200,255,0,.45); color: #fff; }
.news:hover .arr { transform: translateX(3px); }
.hero h1 { color: #fff; }
.hero h1 .w { display: inline-block; }
.hero h1 .last { color: var(--accent); text-shadow: 0 0 44px rgba(200,255,0,.45); }
.lede { font-size: clamp(17px, 2vw, 21px); color: #aeb3bd; max-width: 720px; margin: 0 auto 32px; }
.actions { display: flex; flex-wrap: wrap; gap: 12px; justify-content: center; }
.hero .btn.primary { box-shadow: 0 12px 36px -12px rgba(200,255,0,.75); }
.hero .btn.primary:hover { box-shadow: 0 14px 44px -10px rgba(200,255,0,.9); }
.hero .btn.outline { border-color: rgba(255,255,255,.28); color: #fff; }
.hero .btn.outline:hover { background: #fff; border-color: #fff; color: #0a0a0a; }
.fine { margin: 14px 0 0; color: #8b909a; font-size: 14px; }
.badges { list-style: none; padding: 0; margin: 30px 0 52px; display: flex; flex-wrap: wrap; gap: 8px; justify-content: center; }
.badges li { display: inline-flex; align-items: center; gap: 8px; border: 1px solid rgba(255,255,255,.12); background: rgba(255,255,255,.035);
  color: #d6d9df; border-radius: 999px; padding: 5px 14px; font-size: 14px; font-weight: 500; }
.badges li::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: var(--accent); box-shadow: 0 0 8px var(--accent); }
.appicon { width: 20px; height: 20px; max-width: none; flex: none; }   /* max-width: 100% let a flex row squash the icons */

/* screenshots */
.shot { position: relative; margin: 0; background: var(--panel); border: 1px solid var(--line); border-radius: 12px; overflow: hidden;
  box-shadow: 0 30px 60px -30px rgba(0,0,0,.32), 0 12px 24px -14px rgba(0,0,0,.12);
  transition: translate .5s var(--ease), box-shadow .5s var(--ease), border-color .5s ease; }
.shot .chrome { display: flex; gap: 6px; padding: 10px 12px; border-bottom: 1px solid var(--line); background: var(--panel2); }
.shot .chrome i { width: 10px; height: 10px; border-radius: 50%; background: var(--line); transition: background-color .3s ease; }
.shot img { display: block; width: 100%; }
/* the main screenshot on a laptop, drawn in CSS */
.macbook { position: relative; isolation: isolate; max-width: 1080px; margin: 0 auto; padding: 0 5.5% 12px; perspective: 2200px; }
.macbook::before { content: ""; position: absolute; z-index: -1; left: 4%; right: 4%; top: 8%; bottom: -4%;
  background: radial-gradient(closest-side, rgba(200,255,0,.38), rgba(200,255,0,0)); filter: blur(60px); }
.macbook .lid { position: relative; background: #0b0b0c; padding: 2.3% 2.3% 2.9%; transform-origin: 50% 100%;
  border-radius: clamp(10px, 1.7vw, 22px) clamp(10px, 1.7vw, 22px) 0 0;
  box-shadow: inset 0 0 0 1px #3b3c41, 0 0 0 1.5px #a9abb0, 0 30px 60px -30px rgba(0,0,0,.45); }
.macbook .lid::before { content: ""; position: absolute; top: 0.9%; left: 50%; width: 0.6%; aspect-ratio: 1; border-radius: 50%;
  background: #24262b; transform: translateX(-50%); box-shadow: inset 0 0 0 1px #34363c; }
.macbook .screen { position: relative; overflow: hidden; background: #000; aspect-ratio: 16 / 10; border-radius: 2px;
  container-type: inline-size; }
.macbook .screen .frame { position: absolute; inset: 0; }
.macbook .screen::after { content: ""; position: absolute; inset: 0; pointer-events: none; transform: translateX(-120%);
  background: linear-gradient(105deg, transparent 38%, rgba(255,255,255,.22) 50%, transparent 62%); }
.macbook .base { position: relative; margin: 0 -5.5%; padding-bottom: 2.3%;
  background: linear-gradient(180deg, #f4f4f6 0%, #dcdde0 30%, #b3b5ba 72%, #85878c 100%);
  border-radius: 2px 2px 50% 50% / 2px 2px 100% 100%; box-shadow: 0 22px 34px -16px rgba(0,0,0,.5); }
.macbook .base::before { content: ""; position: absolute; top: 0; left: 50%; width: 12%; height: 40%; transform: translateX(-50%);
  background: linear-gradient(180deg, #a9abb0, #cfd0d4); border-radius: 0 0 10px 10px; }
.macbook .base::after { content: ""; position: absolute; top: 0; left: 5.5%; right: 5.5%; height: 1px; background: rgba(0,0,0,.28); }
/* the hero animation: a simplified SleePO in three scenes, sized in --u (1% of the screen's width, twice that on a phone,
   whose screen turns portrait) so it scales like a picture and stays readable */
.story { display: flex; align-items: flex-end; gap: 14px; max-width: 780px; margin: 0 auto 30px; visibility: hidden; }
.story.ready { visibility: visible; }
.story button { font: inherit; cursor: pointer; }
.story button[data-go] { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 10px; padding: 0; border: 0; background: none;
  color: #8b909a; text-align: left; font-size: 14px; font-weight: 500; transition: color .3s ease; }
.story button[data-go]:hover, .story button.on { color: #fff; }
.story .track { display: block; height: 2px; border-radius: 2px; background: rgba(255,255,255,.14); overflow: hidden; }
.story .track i { display: block; height: 100%; background: var(--accent); transform-origin: 0 50%; transform: scaleX(0); }
.story button.done .track i, .story.still button.on .track i, .story.paused button.on .track i { transform: scaleX(1); }
.story .lab em { font: 600 12px ui-monospace, SFMono-Regular, Menlo, monospace; font-style: normal; color: var(--accent); margin-right: 8px; }
.story .pause { flex: none; display: grid; place-items: center; width: 30px; height: 30px; margin-bottom: -6px; padding: 0; border-radius: 50%;
  border: 1px solid rgba(255,255,255,.16); background: rgba(255,255,255,.04); color: #dfe2e7; transition: border-color .2s ease; }
.story .pause:hover { border-color: rgba(200,255,0,.6); }
.story .pause svg { width: 12px; height: 12px; }
.story .i-play, .story.paused .i-pause, .story.still .pause { display: none; }
.story.paused .i-play { display: block; }
/*$DEMO*/

/* cards: square, with a soft lime light under the pointer */
.grid { display: grid; gap: 16px; }
.grid.three { grid-template-columns: repeat(3, 1fr); }
.grid.two { grid-template-columns: repeat(2, 1fr); }
.grid.four { grid-template-columns: repeat(4, 1fr); }
.card { position: relative; isolation: isolate; overflow: hidden; background: var(--panel); border: 1px solid var(--line); padding: 26px;
  transition: translate .35s var(--ease), border-color .3s ease, box-shadow .35s var(--ease); }
.card::after { content: ""; position: absolute; inset: 0; z-index: -1; pointer-events: none; opacity: 0; transition: opacity .35s ease;
  background: radial-gradient(340px circle at var(--mx, 50%) var(--my, 0%), rgba(200,255,0,.16), transparent 65%); }
.card h3 { display: flex; gap: 10px; align-items: baseline; }
.card h3::before { content: ""; flex: none; width: 10px; height: 10px; background: var(--accent); transform: translateY(-1px);
  transition: transform .35s var(--ease); }
.card p:last-child { margin-bottom: 0; }
.card p { color: var(--ink2); }
h3.sub { font: 700 22px "Unbounded", sans-serif; margin: 80px 0 22px; }
@media (hover: hover) {
  .card:hover { translate: 0 -3px; border-color: color-mix(in srgb, var(--accent) 65%, var(--line));
    box-shadow: 0 22px 44px -28px rgba(0,0,0,.3); }
  .card:hover::after { opacity: 1; }
  .card:hover h3::before { transform: translateY(-1px) rotate(45deg) scale(1.15); }
  .shot:hover { translate: 0 -6px; border-color: rgba(200,255,0,.7);
    box-shadow: 0 0 0 1px rgba(200,255,0,.5), 0 40px 80px -34px rgba(0,0,0,.4), 0 0 70px -24px rgba(200,255,0,.6); }
  .shot:hover .chrome i:nth-child(1) { background: #ff5f57; }
  .shot:hover .chrome i:nth-child(2) { background: #febc2e; }
  .shot:hover .chrome i:nth-child(3) { background: #28c840; }
}

/* why: the first paragraph as a statement */
.statement { font: 600 clamp(22px, 2.7vw, 34px)/1.36 "Inter", sans-serif; letter-spacing: -.015em; color: var(--ink); margin-bottom: 22px; }
#why .intro { max-width: 980px; }
#why .intro p:not(.statement) { max-width: 760px; }
.statement .w { transition: color .35s ease; }
.statement.lit .w { color: var(--dim); }
.statement.lit .w.on { color: var(--ink); }

/* features */
.feature { display: grid; grid-template-columns: 5fr 7fr; gap: 64px; align-items: center; margin: 0 0 120px; }
.feature.flip { grid-template-columns: 7fr 5fr; }
.feature.flip .text { order: 2; }
.idx { display: flex; align-items: center; gap: 12px; margin-bottom: 16px; color: var(--ink3);
  font: 600 13px ui-monospace, SFMono-Regular, Menlo, monospace; }
.idx::after { content: ""; width: 36px; height: 2px; background: var(--accent); }
.feature .text h3 { font: 700 26px/1.2 "Unbounded", sans-serif; margin-bottom: 16px; letter-spacing: -.01em; }
.feature .text p { font-size: 17px; color: var(--ink2); }
.feature.solo { grid-template-columns: 1fr; border-left: 6px solid var(--accent); padding: 4px 0 4px 28px; max-width: 840px; }
.feature:last-of-type { margin-bottom: 0; }

/* the recommended apps: one quiet line at the end of the install steps */
.apps { display: flex; flex-wrap: wrap; align-items: center; gap: 10px 28px; margin-top: 40px; padding-top: 22px; border-top: 1px solid var(--line);
  color: var(--ink3); font-size: 15px; }
.apps-lead { flex-basis: 100%; font-weight: 600; color: var(--ink2); }
.rec { display: inline-flex; align-items: center; gap: 10px; text-decoration: none; font-weight: 400; color: var(--ink3); }
.rec b { color: var(--ink); font-weight: 600; }
.rec:hover { background: none; color: var(--ink); }
.rec:hover b { box-shadow: inset 0 -2px 0 var(--accent); }
.rec .appicon { width: 24px; height: 24px; border-radius: 6px; }

/* privacy band: dark, a faint grid and a lime glow */
.band { position: relative; isolation: isolate; overflow: hidden; background: var(--band); color: var(--bandink); }
.band::before { content: ""; position: absolute; inset: 0; z-index: -1;
  background-image: linear-gradient(rgba(255,255,255,.05) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.05) 1px, transparent 1px);
  background-size: 56px 56px; background-position: center top;
  -webkit-mask-image: radial-gradient(ellipse 75% 70% at 50% 0%, #000 15%, transparent 72%); mask-image: radial-gradient(ellipse 75% 70% at 50% 0%, #000 15%, transparent 72%); }
.band::after { content: ""; position: absolute; z-index: -1; left: 50%; top: -260px; width: 960px; height: 520px; translate: -50% 0;
  background: radial-gradient(closest-side, rgba(200,255,0,.15), rgba(200,255,0,0)); }
.band h2 { color: #fff; }
.band .card { background: rgba(255,255,255,.025); border-color: #26272b; }
.band .card h3 { color: #fff; }
.band .card p { color: #c9c9cc; }
.band a { color: #fff; }
@media (hover: hover) {
  .band .card:hover { border-color: rgba(200,255,0,.45); box-shadow: 0 0 0 1px rgba(200,255,0,.12), 0 24px 60px -28px rgba(200,255,0,.35); }
}

/* install: a timeline whose line fills as you read */
.steps { list-style: none; padding: 0; margin: 0; display: grid; gap: 0; }
.step { position: relative; display: grid; grid-template-columns: 36px 1fr; gap: 26px; padding: 0 0 48px; }
.step::before, .step::after { content: ""; position: absolute; left: 17px; top: 46px; bottom: 8px; width: 2px; border-radius: 2px;
  background: var(--line); }
.step::after { background: var(--accent); transform-origin: top; transform: scaleY(0); }
.step:last-child { padding-bottom: 0; }
.step:last-child::before, .step:last-child::after { display: none; }
.step .num { position: relative; z-index: 1; width: 36px; height: 36px; border-radius: 50%; background: var(--accent); color: #0a0a0a;
  display: grid; place-items: center; font: 700 15px "Unbounded", sans-serif; box-shadow: 0 0 0 6px var(--bg), 0 0 22px -4px rgba(200,255,0,.8); }
.step .num.dot { background: var(--bg); border: 2px solid var(--ink); width: 20px; height: 20px; margin: 8px; box-shadow: 0 0 0 6px var(--bg); }
.step h3 { font-size: 20px; margin: 5px 0 10px; }
.step ul, .step ol { padding-left: 22px; color: var(--ink2); }
.step ul { list-style: disc; }
.step li { margin: 6px 0; }
.step > div > :last-child { margin-bottom: 0; }
.code { position: relative; margin: 14px 0 18px; }
.code pre { margin: 0; background: #0f0f10; color: #ececec; padding: 18px 20px; padding-right: 92px; overflow-x: auto; border-radius: 10px;
  border: 1px solid #222326; font: 13.5px/1.6 ui-monospace, SFMono-Regular, Menlo, monospace; white-space: pre-wrap; word-break: break-word; }
.code pre code { background: none; padding: 0; font: inherit; color: inherit; }
.code .copy { position: absolute; top: 10px; right: 10px; border: 0; border-radius: 999px; background: var(--accent); color: #0a0a0a;
  font: 600 13px "Inter", sans-serif; padding: 6px 13px; cursor: pointer; transition: transform .15s ease, background-color .2s ease; }
.code .copy:hover { background: #d4ff3a; }
.code .copy:active { transform: scale(.94); }
.code .copy.done { background: #fff; }
.code.long pre { max-height: 168px; overflow: hidden; -webkit-mask-image: linear-gradient(#000 55%, transparent);
  mask-image: linear-gradient(#000 55%, transparent); }
.code.long.open pre { max-height: none; overflow-x: auto; -webkit-mask-image: none; mask-image: none; }
.code .more { display: block; margin: 8px auto 0; border: 1px solid var(--line); border-radius: 999px; background: var(--panel); color: var(--ink2);
  font: 600 13px "Inter", sans-serif; padding: 6px 14px; cursor: pointer; }
.code .more:hover { border-color: var(--ink); color: var(--ink); }
.more-link { margin-top: 28px; color: var(--ink3); }

/* what's new */
.changes { max-width: 960px; padding: 6px 34px; background: var(--panel); border: 1px solid var(--line); }
.change { display: grid; grid-template-columns: 140px 1fr; gap: 28px; padding: 26px 0; }
.change + .change { border-top: 1px solid var(--line); }
.change h3 { margin: 2px 0 0; font: 600 14px/1.5 ui-monospace, SFMono-Regular, Menlo, monospace; color: var(--ink3); }
.change ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 14px; }
.change li { color: var(--ink2); font-size: 16px; line-height: 1.6; }
.change li p { margin: 0; }
.change strong { color: var(--ink); }
.pts { list-style: none; margin: 18px 0 0; padding: 0; display: grid; gap: 10px; }
.pts li { position: relative; padding-left: 22px; color: var(--ink2); line-height: 1.5; }
.pts li::before { content: ""; position: absolute; left: 3px; top: .62em; width: 7px; height: 7px; background: var(--accent);
  box-shadow: 0 0 0 1px var(--ink); }
.feature .try, .fcard > .try { margin: 22px 0 0; }
.fcard { display: flex; flex-direction: column; align-items: flex-start; }
.fcard > .pts + .try { margin-top: auto; padding-top: 22px; }
.try a { display: inline-flex; gap: 8px; font-weight: 600; }
.try a span { transition: transform .25s var(--ease); }
.try a:hover span { transform: translateX(3px); }
.fcards { margin-top: 16px; }
.feature + .fcards { margin-top: 88px; }
.asks .card p { font-size: 17px; line-height: 1.5; }
.fcard { padding: 30px 30px 32px; }
.fcard .idx { margin-bottom: 14px; }
.fcard h3 { margin: 0 0 10px; font: 700 20px/1.25 "Unbounded", sans-serif; letter-spacing: -.01em; }
.fcard h3::before { display: none; }
.fcard > p { margin: 0; color: var(--ink2); }

/* questions */
details { border-bottom: 1px solid var(--line); padding: 20px 0; }
summary { cursor: pointer; font-weight: 650; font-size: 18px; list-style: none; display: flex; justify-content: space-between; align-items: center;
  gap: 16px; }
summary::-webkit-details-marker { display: none; }
summary::after { content: "+"; flex: none; display: grid; place-items: center; width: 30px; height: 30px; border-radius: 50%;
  border: 1px solid var(--line); font: 400 20px/1 "Inter", sans-serif; color: var(--ink2);
  transition: transform .35s var(--ease), background-color .2s ease, border-color .2s ease, color .2s ease; }
summary:hover::after, details[open] summary::after { background: var(--accent); border-color: var(--accent); color: #0a0a0a; }
details[open] summary::after { transform: rotate(45deg); }
details p { margin: 12px 0 0; color: var(--ink2); max-width: 720px; }

/* closing call to action and footer */
.final { position: relative; isolation: isolate; overflow: hidden; background: var(--accent); color: #0a0a0a; text-align: center;
  padding: clamp(80px, 10vw, 128px) 0; }
.final::before { content: ""; position: absolute; inset: 0; z-index: -1; background: radial-gradient(rgba(0,0,0,.11) 1px, transparent 1.6px) 0 0 / 22px 22px;
  -webkit-mask-image: radial-gradient(ellipse 60% 70% at 50% 50%, transparent 30%, #000 100%); mask-image: radial-gradient(ellipse 60% 70% at 50% 50%, transparent 30%, #000 100%); }
.final .mark { box-shadow: 0 0 0 2px #0a0a0a, 6px 6px 0 #0a0a0a; }
.final .zs i { color: #0a0a0a; }
.final h2 { color: #0a0a0a; font-size: clamp(30px, 4.6vw, 54px); margin: 30px auto 34px; max-width: 920px; }
.final a:hover { background: #0a0a0a; }
footer { border-top: 1px solid var(--line); padding: 28px 0; color: var(--ink3); font-size: 14px; }
.foot { display: flex; flex-wrap: wrap; gap: 16px 28px; align-items: center; }
.foot a { margin-left: auto; }
.names { flex-basis: 100%; }

/* motion: none of it when the viewer asks for reduced motion */
@media (prefers-reduced-motion: no-preference) {
  .sky .s1 { animation: twinkle 7s ease-in-out infinite; }
  .sky .s2 { animation: twinkle 4.6s ease-in-out 1.2s infinite; }
  .sky .s3 { animation: twinkle 6.2s ease-in-out 2.4s infinite; }
  .shoot { animation: shoot 12s linear 4s infinite; }
  .hero .markwrap .mark { animation: rise .9s var(--ease) both, breathe 5s ease-in-out 1.2s infinite; }
  .mark .z1, .mark .z2 { animation: snooze 2.6s ease-in-out infinite; }
  .mark .z2 { animation-delay: .7s; }
  .zs i { animation: float-z 5.4s ease-out infinite; }
  .zs i:nth-child(1) { animation-delay: 1.2s; }
  .zs i:nth-child(2) { animation-delay: 3s; }
  .zs i:nth-child(3) { animation-delay: 4.8s; }
  .newsrow { animation: rise .8s var(--ease) .08s both; }
  .hero h1 .w { animation: word 1s var(--ease) both; animation-delay: calc(.18s + var(--i) * 75ms); }
  .hero .lede { animation: rise .9s var(--ease) .6s both; }
  .hero .actions, .hero .fine { animation: rise .9s var(--ease) .7s both; }
  .hero .badges { animation: rise .9s var(--ease) .78s both; }
  .story { animation: rise .9s var(--ease) .84s both; }
  .macbook { animation: rise 1.1s var(--ease) .65s both; }
  .macbook .lid { animation: lid-open 1.7s cubic-bezier(.16,.8,.24,1) .75s both; }
  .macbook .screen .frame { animation: screen-on 1s ease 1.65s both; }
  .macbook .screen::after { animation: sweep 1.5s ease 2.4s both; }
  .macbook::before { animation: glow 2.4s ease 1.6s both; }
  .horizon::before { animation: dawn 2.8s ease 1.3s both, pulse 7s ease-in-out 4.1s infinite; }
  .reveal { opacity: 0; transform: translateY(22px);
    transition: opacity .8s ease, transform .9s var(--ease), translate .35s var(--ease), border-color .3s ease, box-shadow .35s var(--ease); }
  .reveal.in { opacity: 1; transform: none; }
  .feature .shot.reveal { transform: perspective(1600px) rotateY(-12deg) rotateX(5deg) translateY(44px) scale(.97);
    transition: opacity 1s ease, transform 1.3s var(--ease), translate .5s var(--ease), box-shadow .5s var(--ease), border-color .5s ease; }
  .feature.flip .shot.reveal { transform: perspective(1600px) rotateY(12deg) rotateX(5deg) translateY(44px) scale(.97); }
  .feature .shot.reveal.in { transform: none; }
  .step.reveal .num { transform: scale(.3); transition: transform .7s cubic-bezier(.3,1.6,.5,1) .15s; }
  .step.reveal.in .num { transform: none; }
  .story button.on .track i { animation: fill-x var(--len, 5s) linear both; }
  .story.paused button.on .track i { animation: none; }
  details::details-content { block-size: 0; overflow: clip; transition: block-size .4s var(--ease), content-visibility .4s allow-discrete; }
  details[open]::details-content { block-size: auto; }
  .btn.primary:hover { transform: translateY(-1px); }
  @supports (animation-timeline: scroll()) {
    .top::after { content: ""; position: absolute; left: 0; right: 0; bottom: -1px; height: 2px; background: var(--accent);
      transform-origin: 0 50%; transform: scaleX(0); animation: grow linear both; animation-timeline: scroll(root); }
    .step::after { animation: grow-down linear both; animation-timeline: view(); animation-range: cover 25% cover 60%; }
  }
}
@keyframes twinkle { 0%, 100% { opacity: 1; } 50% { opacity: .25; } }
@keyframes shoot { 0% { opacity: 0; transform: translate(0, 0) rotate(-20deg); } 1.5% { opacity: 1; }
  7% { opacity: 0; transform: translate(-340px, 124px) rotate(-20deg); } 100% { opacity: 0; transform: translate(-340px, 124px) rotate(-20deg); } }
@keyframes breathe { 0%, 100% { transform: scale(1); } 50% { transform: scale(1.04); } }
@keyframes snooze { 0%, 100% { transform: translate(0, 0); opacity: 1; } 55% { transform: translate(1.4px, -2px); opacity: .2; } }
@keyframes float-z { 0% { opacity: 0; transform: translate(0, 6px) scale(.6) rotate(-10deg); } 18% { opacity: .95; }
  100% { opacity: 0; transform: translate(30px, -64px) scale(1.25) rotate(14deg); } }
@keyframes word { from { opacity: 0; transform: translateY(.4em); filter: blur(12px); } to { opacity: 1; transform: none; filter: none; } }
@keyframes rise { from { opacity: 0; transform: translateY(18px); } to { opacity: 1; transform: none; } }
@keyframes lid-open { from { transform: rotateX(-34deg); } to { transform: rotateX(0); } }
@keyframes screen-on { from { opacity: 0; filter: brightness(1.6); } to { opacity: 1; filter: none; } }
@keyframes sweep { from { transform: translateX(-120%); } to { transform: translateX(120%); } }
@keyframes glow { from { opacity: 0; } to { opacity: 1; } }
@keyframes dawn { from { opacity: 0; } to { opacity: 1; } }
@keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: .7; } }
@keyframes grow { to { transform: scaleX(1); } }
@keyframes grow-down { to { transform: scaleY(1); } }
@keyframes fill-x { from { transform: scaleX(0); } to { transform: scaleX(1); } }

@media (max-width: 900px) {
  nav { display: none; }
  .grid.three, .grid.two, .change { grid-template-columns: 1fr; }
  .change { gap: 8px; }
  .changes { padding: 4px 22px; }
  .grid.four { grid-template-columns: repeat(2, 1fr); }
  .story .lab { font-size: 13px; }
  .feature, .feature.flip { grid-template-columns: 1fr; gap: 28px; margin-bottom: 76px; }
  .feature.flip .text { order: 0; }
  .hero { padding-top: 112px; }
  .horizon { height: 300px; }
}
@media (max-width: 560px) {
  .wrap { padding: 0 18px; }
  .cta .btn.ghost span { display: none; }
  .step { gap: 16px; }
  .grid.four { grid-template-columns: 1fr; }
  .macbook { padding: 0 4% 0; }
  .macbook .base { display: none; }
  .macbook .lid { padding: 3.2%; border-radius: 26px; }
  .macbook .lid::before { display: none; }
  .macbook .screen { aspect-ratio: 4 / 5; border-radius: 16px; }
  .story { gap: 8px; align-items: flex-start; }
  .demo .ready { display: none; }
  .story .lab em { display: block; margin: 0 0 2px; }
  .code pre { padding-right: 20px; padding-top: 48px; }
  .foot a { margin-left: 0; }
  .badges { margin-bottom: 36px; }
}
</style>
</head>
<body>
"""


if __name__ == "__main__":
    args = sys.argv[1:]
    repo = Path(args[args.index("--repo") + 1]).expanduser() if "--repo" in args else Path.cwd()
    url = args[args.index("--url") + 1] if "--url" in args else None
    domain = args[args.index("--domain") + 1] if "--domain" in args else None
    print(f"build_site: wrote {build(repo, url, domain)}")
