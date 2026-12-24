"""SleePO's website (scripts/build_site.py; Sam, 25 Nov 2026): built from the GitHub README so the two never drift. The real
README must build; a section the site needs that is gone stops the build; the GitHub address is filled in; links between
the README's sections point at the site's; the changelog shows its newest entries. Since 16 Dec 2026 the site says each thing
in the line the README keeps for it (<!-- short: ... -->) with its bullets, only the features the README marks show a
screenshot (the rest are cards), the hero plays an animation of the app instead of the screenshot, and the recommended apps
are a quiet line under the install steps. Since 24 Dec 2026 a copy with the live demo in docs/demo leads with it.
Run: ~/.assist/venv/bin/python -m unittest discover -s tests"""
import _home  # noqa: F401  a made-up set-up in a temporary folder: first, before anything of assist's
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_site  # noqa: E402

URL = "https://github.com/example/sleepo"
MINI = """<h1 align="center">SleePO</h1>

<p align="center"><b>A chief of staff.</b><br>
It reads your mail.</p>

<p align="center">
  Runs on your Mac&nbsp;·&nbsp;Reads, never sends
</p>

<p align="center">
  Recommended to run with&nbsp;
  <a href="https://granola.ai"><img src="docs/apps/granola.png" width="20" height="20" alt="">&nbsp;Granola</a>
</p>

<p align="center">
  <img src="docs/screenshots/01-tasks.png" alt="The task list" width="900">
</p>

## Why SleePO

Attention runs out.

- **Nothing slips.** Promises are found.
- **Nothing goes out without you.** You send.

## What it does

### Your day on one page
The first page. See [why](#recommended-granola-and-fluidvoice).

### Replies written for you
Every email gets a reply.

<p align="center"><img src="docs/screenshots/03-inbox.png" alt="An email" width="900"></p>

### And more
- **Live calls.** Ask during a call.

## It learns your job

Setup works out your role. What you might ask it:

- **Running product.** "Which customers asked?"
- **Running finance.** "Who still owes me
  numbers?"

## Recommended: Granola and FluidVoice

Two apps.

<table>
<tr>
<td width="96" align="center" valign="top"><a href="https://granola.ai"><img src="docs/apps/granola.png" width="72" alt=""></a></td>
<td valign="top">
<b><a href="https://granola.ai">Granola</a></b>: notes<br><br>
Granola takes notes.
</td>
</tr>
</table>

## Private by design

| | |
|---|---|
| **Runs locally** | On your Mac. |

---

## Quick start (no coding needed)

About 20 minutes.

### What you need
- **Access to [the code]({{REPO_URL}}).**

### Step 1: Install Claude Code
```sh
curl -fsSL https://claude.ai/install.sh | bash
```

### Step 2: Let Claude install SleePO
```text
1. Download the code from {{REPO_URL}} into a new folder.
```

## Questions

**Does it ever send anything?** No.

**What does it cost?** Your Claude plan.
"""


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)

    def page(self, readme=MINI, changelog=None):
        (self.repo / "README.md").write_text(readme)
        if changelog:
            (self.repo / "CHANGELOG.md").write_text(changelog)
        return build_site.build(self.repo, URL).read_text()


class Site(Base):
    def test_the_real_readme_builds(self):
        src = ROOT / "docs" / "github" if (ROOT / "docs" / "github" / "README.md").exists() else ROOT   # the source, or the public copy
        shutil.copy(src / "README.md", self.repo / "README.md")
        if (src / "CHANGELOG.md").exists():
            shutil.copy(src / "CHANGELOG.md", self.repo / "CHANGELOG.md")
        html = build_site.build(self.repo, URL).read_text()
        for sid in ("why", "features", "roles", "apps", "private", "install", "faq"):
            self.assertIn(f'id="{sid}"', html)
        features = [h for h, _ in build_site.split(dict(build_site.split((self.repo / "README.md").read_text(), 2))["What it does"], 3)[1:]]
        self.assertGreater(len(features), 3)
        for h in features:   # every feature in the README is on the page
            self.assertIn(h, html)
        self.assertNotIn(build_site.TOKEN, html)
        self.assertNotIn(build_site.SITE, html)
        self.assertRegex(html, r"git clone https://github\.com/[\w.-]+/[\w.-]+")   # the copy's README has its own address
        self.assertNotIn('src="docs/', html)
        self.assertTrue((self.repo / "docs" / ".nojekyll").exists())

    def test_sections_land_in_their_places(self):
        html = self.page()
        self.assertIn('<h1 aria-label="A chief of staff.">', html)                  # read as one phrase
        self.assertIn('<span class="w last" style="--i:3">staff.</span>', html)       # arrives a word at a time, the last one lime
        self.assertIn("<li>Reads, never sends</li>", html)
        self.assertIn("Nothing slips.", html)
        self.assertIn('src="screenshots/03-inbox.png"', html)
        self.assertIn('<article class="feature" id="replies-written-for-you">', html)   # a screenshot: a large row, first
        self.assertIn('<article class="card fcard" id="your-day-on-one-page">', html)   # none: a card under the rows
        self.assertIn('href="#apps"', html)                     # a link to a README section points at the site's
        self.assertIn("Runs locally", html)
        self.assertIn('<span class="num">1</span>', html)
        self.assertIn('<button type="button" class="copy">Copy</button>', html)
        self.assertIn("<summary>Does it ever send anything?</summary>", html)
        self.assertIn(f'href="{URL}#quick-start-no-coding-needed"', html)
        self.assertIn(f'href="{URL}"', html)
        self.assertNotIn('class="works"', html)                                          # no apps in the hero
        self.assertIn('<div class="apps" id="apps"><span class="apps-lead">Two apps.</span><a class="rec" href="https://granola.ai">', html)
        self.assertIn('<span><b>Granola</b> notes</span>', html)                          # the app's line from the README
        self.assertIn('<figure class="macbook"><div class="lid"><div class="screen"><div class="frame demo" role="img"', html)
        self.assertNotIn('<img src="screenshots/01-tasks.png"', html)                 # the hero shows the app instead
        self.assertIn('<span class="idx">01</span><h3>Replies written for you</h3>', html)   # numbered as shown
        self.assertIn('<span class="idx">02</span><h3>Your day on one page</h3>', html)
        self.assertIn('<p class="statement">Attention runs out.</p>', html)            # Why opens with its statement
        self.assertNotIn('class="news"', html)                                          # no changelog: no "New" pill
        self.assertIn('<div class="intro"><p>Setup works out your role. What you might ask it:</p>', html)
        self.assertIn('<h3>Running finance</h3><p>“Who still owes me numbers?”</p>', html)   # each job with what it might ask

    def test_short_lines(self):
        """Each piece the README keeps a short line for is said in that line; the README's full words stay on GitHub."""
        short = (MINI.replace("It reads your mail.</p>", "It reads your mail.</p>\n<!-- short: One list by morning. -->")
                 .replace("Attention runs out.\n", "Attention runs out.\n<!-- short: Leaders run out of attention. -->\n")
                 .replace("**Nothing slips.** Promises are found.", "**Nothing slips.** <!-- short: Nothing is lost. --> Promises are found.")
                 .replace("The first page. See", "<!-- short: What needs you, on one page. -->\nThe first page. See")
                 .replace("| **Runs locally** | On your Mac. |", "| **Runs locally** | <!-- short: Stays on your Mac. --> On your Mac. |")
                 .replace("About 20 minutes.", "About 20 minutes.\n<!-- short: Twenty minutes. -->")
                 .replace("### Step 1: Install Claude Code\n", "### Step 1: Install Claude Code\n<!-- short: Paste this line. -->\nA long explanation.\n"))
        html = self.page(short)
        self.assertIn('<p class="lede">One list by morning.</p>', html)
        self.assertIn('<p class="statement">Leaders run out of attention.</p>', html)
        self.assertNotIn("Attention runs out.", html)
        self.assertIn("<h3>Nothing slips.</h3><p>Nothing is lost.</p>", html)
        self.assertIn("<h3>Your day on one page</h3><p>What needs you, on one page.</p>", html)
        self.assertNotIn("The first page.", html)
        self.assertIn("<h3>Runs locally</h3><p>Stays on your Mac.</p>", html)
        self.assertIn("<p>Twenty minutes.</p>", html)
        self.assertIn("<p>Paste this line.</p>", html)                  # the step's line, then its command to copy
        self.assertNotIn("A long explanation.", html)
        self.assertIn("curl -fsSL https://claude.ai/install.sh | bash", html)
        self.assertNotIn("short:", html)
        self.assertIn("Promises are found.", self.page())               # without short lines, the README's own words

    def test_screenshots_only_where_the_readme_marks_them(self):
        """Sam, 16 Dec 2026: "one for each element is probably a bit much": a marked feature is a row with its screenshot,
        the others cards with their bullets, whether or not they have a screenshot of their own."""
        marked = (MINI.replace("### Replies written for you\n", "### Replies written for you\n<!-- short: A reply for every email.\n"
                               "- In your voice\n- Send it yourself\n-->\n<!-- site: screenshot -->\n")
                  .replace("### Your day on one page\n", "### Your day on one page\n<!-- short: One page.\n- Who waits\n-->\n"
                           '<p align="center"><img src="docs/screenshots/01-actions.png" alt="Actions" width="900"></p>\n'))
        html = self.page(marked)
        self.assertIn('<article class="feature" id="replies-written-for-you">', html)
        self.assertIn('<p>A reply for every email.</p><ul class="pts"><li>In your voice</li><li>Send it yourself</li></ul>', html)
        self.assertIn('<article class="card fcard" id="your-day-on-one-page"><span class="idx">02</span>'
                      '<h3>Your day on one page</h3><p>One page.</p><ul class="pts"><li>Who waits</li></ul></article>', html)
        self.assertNotIn("01-actions.png", html)
        self.assertNotIn("site: screenshot", html)

    def test_the_hero_animation(self):
        """Three scenes with their names above, a pause button, and the list shown when there is no script."""
        html = self.page()
        self.assertEqual(html.count('<button type="button" data-go='), 3)
        self.assertIn('class="pause" aria-label="Pause the animation"', html)
        self.assertIn('<div class="scene list on" aria-hidden="true">', html)
        self.assertIn('<div class="scene night" aria-hidden="true">', html)
        self.assertIn('<div class="scene reply" aria-hidden="true">', html)
        self.assertIn('<span class="dri on"><span class="tile">', html)               # drawn in the app's own frame
        self.assertEqual(html.count('<em data-to='), 6)                                # the refresh's six phases
        long = MINI.replace("1. Download the code from {{REPO_URL}} into a new folder.\n",
                            "".join(f"{i}. Step {i}.\n" for i in range(1, 12)))
        html = self.page(long)                                         # a long prompt folds, with Show all; Copy takes it all
        self.assertIn('<div class="code long"><button type="button" class="copy">Copy</button>', html)
        self.assertIn('<button type="button" class="more">Show all</button>', html)
        self.assertIn("11. Step 11.", html)

    def test_the_live_demo_leads(self):
        """With docs/demo in the folder the first button is the demo and features link to their place in it; without it,
        nothing on the page points at a demo that is not there."""
        readme = MINI.replace("### Replies written for you\n", "### Replies written for you\n<!-- demo: #/inbox?open=4 -->\n")
        readme = readme.replace("**What does it cost?**", "**Can I look first?** [The demo]({{SITE_URL}}demo/).\n\n**What does it cost?**")
        html = self.page(readme)
        self.assertNotIn("demo/#", html)
        self.assertNotIn("Try the live demo", html)
        self.assertNotIn("<!-- demo", html)
        self.assertIn('<a class="btn primary lg" href="#install">Install on your Mac</a>', html)
        (self.repo / "docs" / "demo").mkdir(parents=True)
        (self.repo / "docs" / "demo" / "index.html").write_text("<!doctype html>")
        html = self.page(readme)
        self.assertIn('<a class="btn primary lg" href="demo/">Try the live demo</a><a class="btn outline lg" href="#install">', html)
        self.assertIn('<a class="btn primary" href="demo/">Live demo</a>', html)
        self.assertIn('<p class="try"><a href="demo/#/inbox?open=4">Try it in the demo<span aria-hidden="true">→</span></a></p>', html)
        self.assertIn('<a href="./demo/">The demo</a>', html)   # the README's full address stays on this site, wherever it is served
        self.assertNotIn("{{SITE_URL}}", html)

    def test_the_night_sky(self):
        """The hero's sky is the same on every build (a fixed seed), so a rebuild with nothing changed changes nothing."""
        first = self.page()
        self.assertIn('<div class="sky" aria-hidden="true"><i class="s1" style="box-shadow:', first)
        self.assertIn('<div class="horizon" aria-hidden="true"></div>', first)
        self.assertEqual(first, self.page())

    def test_the_new_pill_names_the_latest_entry(self):
        html = self.page(changelog="# What's new\n\n## 25 Nov 2026\n- **A.** Text.\n\n## 23 Nov 2026\n- **B.** Text.\n")
        self.assertIn('<a class="news" href="#new"><b>New</b><span>Updated 25 Nov 2026</span>', html)

    def test_the_logo_sleeps(self):
        (self.repo / "docs").mkdir()
        (self.repo / "docs" / "logo.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect/>'
                                                     '<path d="M1"/><!-- zz --><path d="M2"/><path d="M3"/></svg>')
        html = self.page()
        self.assertIn('<svg class="mark" width="72" height="72" role="img"', html)
        self.assertIn('<path d="M1"/><!-- zz --><path class="z1" d="M2"/><path class="z2" d="M3"/>', html)
        self.assertIn('<svg class="mark" width="72" height="72" aria-hidden="true"', html)   # the closing one is decoration
        self.assertEqual(html.count('aria-label="SleePO logo'), 1)

    def test_a_missing_section_stops_the_build(self):
        broken = MINI.replace("## Private by design", "## Privacy notes")
        with self.assertRaises(SystemExit) as e:
            self.page(broken)
        self.assertIn("Private by design", str(e.exception))
        self.assertFalse((self.repo / "docs" / "index.html").exists())

    def test_the_newest_changes_only(self):
        log = "# What's new\n\n" + "".join(f"## {d} Nov 2026\n- **Change {d}.** Text {d}.\n\n" for d in (25, 23, 20, 19, 18))
        html = self.page(changelog=log)
        self.assertIn("Change 25.", html)
        self.assertIn("Change 19.", html)
        self.assertNotIn("Change 18.", html)
        self.assertIn("<li><strong>Change 25.</strong> Text 25.</li>", html)   # in full (Sam, 16 Dec 2026: "more comprehensive")
        self.assertIn('id="new"', html)

    def test_no_changelog_no_section(self):
        self.assertNotIn('id="new"', self.page())

    def test_a_custom_domain_is_kept_and_shared(self):
        html = self.page()   # no domain: GitHub Pages' own address, and no CNAME (it would move the site)
        self.assertIn('<link rel="canonical" href="https://example.github.io/sleepo/">', html)
        self.assertFalse((self.repo / "docs" / "CNAME").exists())
        (self.repo / "README.md").write_text(MINI)
        html = build_site.build(self.repo, URL, "sleepo.example").read_text()
        self.assertEqual((self.repo / "docs" / "CNAME").read_text(), "sleepo.example\n")
        self.assertIn('<meta property="og:url" content="https://sleepo.example/">', html)
        self.assertIn('<meta property="og:image" content="https://sleepo.example/screenshots/01-tasks.png">', html)
        self.assertNotIn("$SHARE", html)
        (self.repo / "docs" / "share.png").write_bytes(b"")   # a picture made for sharing wins over the screenshot
        self.assertIn('content="https://sleepo.example/share.png"', build_site.build(self.repo, URL, "sleepo.example").read_text())
        self.assertNotIn("MIT licence", html)
        (self.repo / "LICENSE").write_text("MIT License\n")
        self.assertIn(f'<a href="{URL}/blob/main/LICENSE">MIT licence</a>', build_site.build(self.repo, URL).read_text())

    def test_the_address_comes_from_the_git_remote(self):
        self.assertIsNone(build_site.git_url(self.repo))
        with self.assertRaises(SystemExit):
            (self.repo / "README.md").write_text(MINI)
            build_site.build(self.repo)


class GitUrl(unittest.TestCase):
    def test_forms(self):
        import subprocess
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["git", "init", "-q", d], check=True)
            for remote in ("https://github.com/a/b.git", "git@github.com:a/b.git", "https://github.com/a/b"):
                subprocess.run(["git", "-C", d, "remote", "remove", "origin"], capture_output=True)
                subprocess.run(["git", "-C", d, "remote", "add", "origin", remote], check=True)
                self.assertEqual(build_site.git_url(d), "https://github.com/a/b")


if __name__ == "__main__":
    unittest.main()
