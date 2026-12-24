<p align="center">
  <img src="docs/logo.svg" width="96" height="96" alt="SleePO logo: a sleeping face on a bright lime square">
</p>

<h1 align="center">SleePO</h1>

<p align="center"><b>A chief of staff that works while you sleep.</b><br>
It reads your mail, calendar, meeting notes, Teams and Slack, and every morning hands you one ranked list of what matters,
with the replies already drafted and every meeting already prepared.</p>

<!-- short: Every morning, one list of what matters, with your replies already drafted and every meeting prepared. -->

<p align="center">
  <b><a href="https://sleepo.ai/demo/">Try the live demo</a></b>: the real app, on an invented company, in your browser. Nothing to install.
</p>

<p align="center">
  Runs on your Mac&nbsp;·&nbsp;Reads, never sends&nbsp;·&nbsp;Powered by Claude
</p>

<p align="center">
  Recommended to run with&nbsp;
  <a href="https://granola.ai"><img src="docs/apps/granola.png" width="20" height="20" alt="" align="middle">&nbsp;Granola</a>
  &nbsp;and&nbsp;
  <a href="https://github.com/altic-dev/FluidVoice"><img src="docs/apps/fluidvoice.png" width="20" height="20" alt="" align="middle">&nbsp;FluidVoice</a>
  &nbsp;(<a href="#recommended-granola-and-fluidvoice">why</a>)
</p>

<p align="center">
  <img src="docs/screenshots/01-actions.png" alt="SleePO's first page: the few things that need you now, with the replies already drafted" width="900">
</p>

---

## Why SleePO

<!-- short: Leaders don't run out of ideas. They run out of attention. SleePO reads everything that comes in and does the first draft of the work. -->

Leaders don't run out of ideas. They run out of attention. The promise made at the end of a call, the email that needed an
answer by Friday, the deck someone asked you to review in a Teams chat: each one is small, and together they decide whether
your week moves your big bets forward or just keeps you busy.

SleePO reads everything that comes in, works out what is actually on you, and does the first draft of the work, so you
spend your time deciding instead of searching.

- **Nothing slips.** <!-- short: Promises, replies you owe and things you're waiting on become proposed tasks. --> Promises, replies you owe and things you're waiting on are found in mail, meetings and chat and
  proposed as tasks. You accept, edit or dismiss them.
- **Nothing goes out without you.** <!-- short: SleePO drafts. You send. --> SleePO drafts; you send. It never sends an email or a message, and it only reads from
  your accounts.
- **Your data stays yours.** <!-- short: It runs on your Mac, with your own Claude account. --> It runs on your own Mac, keeps its database there, and uses Claude through your own Claude
  account.

## What it does

### Replies that check the facts first
<!-- short: Every email that needs you gets a reply in your voice, written after SleePO has looked things up.
- It reads the thread, the last meeting, the price list or your calendar before it writes
- It shows what it checked, what it could not find, and the one choice that is yours
- Change it with one line, then open it in Outlook and press send yourself
-->
<!-- site: screenshot -->
<!-- demo: #/inbox?open=4 -->
Every email that needs a response gets a recommended reply, written in your voice (learned from your own sent mail).
Before it writes, SleePO looks up what the answer depends on: what was agreed earlier in the thread or on the last call,
the figure in a spreadsheet, a free slot in your calendar. One line under the draft says what it checked and what it could
not find, each with its source. When the answer turns on a decision only you can make, it asks you that one question, and
a click rewrites the reply the other way.

Change the draft with one line ("shorter", "push back on the date", "warmer"), rewrite just the sentence you select, or
answer a couple of quick questions to fill in the blanks. When it's right, open it in Outlook and press send yourself.

<p align="center"><img src="docs/screenshots/03-inbox.png" alt="An email with SleePO's reply under it, and the facts it checked" width="900"></p>

### Walk into every meeting ready
<!-- short: A brief shaped to each meeting, and the follow-ups after it.
- A one-to-one, a customer call and a leadership forum each get their own brief
- What each side owes, what to raise and what to be careful with
- After the call, next steps linked to the moment they were said
-->
<!-- site: screenshot -->
<!-- demo: #/meetings?open=w2-ga -->
Before each meeting SleePO writes a brief shaped to the meeting: a one-to-one with someone on your team, a catch-up with
your manager, a customer call or a leadership forum each get the points that matter for that kind of meeting. After the
call it proposes the follow-ups, each one linked to the moment in the transcript where it was said (the transcript comes
from [Granola](#recommended-granola-and-fluidvoice)).

<p align="center"><img src="docs/screenshots/04-meetings.png" alt="The week's calendar with a meeting's brief open beside it" width="900"></p>

### Ask about anything you're looking at
<!-- short: Press ⌘J on anything and ask. SleePO knows what's on screen.
- Answers with sources, from everything SleePO holds
- Writes emails you edit in place, and makes Word, PowerPoint and Excel files in your company's look
- Reads the links in your mail: a shared deck, a web page, a PDF
-->
<!-- site: screenshot -->
<!-- demo: #ask -->
Press <kbd>⌘</kbd> <kbd>J</kbd> on an email, a person, a meeting or a task and ask. **Ask SleePO** already knows what's on
screen, looks in several places at once, and answers with sources. It writes emails as cards you edit in place, makes Word
documents, PowerPoint decks and Excel workbooks in your company's colours, fonts, logo and slide template (set once for
everyone at the company), and lays out options when you have a decision to make. On an email with a draft reply it opens that draft: change
it in the chat or in the reply, and both show the same text. It opens the links in your mail and messages too: a Claude
artifact a colleague shared (a deck, a doc, a page), a web page or a PDF.

<p align="center"><img src="docs/screenshots/05-assistant.png" alt="Ask SleePO answering a question about a customer's email, with its sources" width="900"></p>

### Your day on one page
<!-- short: The few things that need you now, at most five.
- People waiting on you come first, with the CEO and people outside your company at the top
- Each one opens with the work started: the reply, the message, the step
- Everything else is one click away, and an empty page says nothing needs you
-->
<!-- demo: #/ -->
The first page, **Actions**, opens on the few things that need you now, at most five: the emails and messages of people
who are waiting on you, and what you promised that is due. Each one opens with the work already started. When nothing
needs you, it says so. **Show everything** has the rest: the follow-ups from your calls, the promises you made, and the
next steps SleePO suggests on your bets.

### One list that runs your week
<!-- short: Tasks filed under your bets, with the next step on each ranked by what matters most.
- Steps with owners and dates, found in your mail, chats and calls
- Ranked by the bet's weight, who is involved, who is blocked on you and the date
- Suggestions wait for your OK: nothing lands on your list by itself
-->
<!-- demo: #/tasks -->
SleePO turns what it reads into tasks filed under your strategic bets (your "initiatives"), each with steps, owners and
dates. The **Next** view ranks the next step on every task by what matters most to you: the bet's weight, who is involved,
whether someone is blocked on you, and the date. Suggestions wait for your OK; nothing lands on your list by itself.

<p align="center"><img src="docs/screenshots/07-tasks.png" alt="A task open in the Next view: its steps, suggested steps to add, and the mail and meetings linked to it" width="900"></p>

### See what's top of mind
<!-- short: The topics of the last week of calls, mail and chat, each with its next step.
- Who raised each topic, where it stands and what is on you
- Pin the ones you're working on; open one for its latest files and messages
- One next best action for every bet and topic, started in one click
-->
<!-- demo: #/initiatives -->
The **Initiatives** page opens on the topics that came up in the last seven days across calls, mail and chat, filed
under your bets: who raised each topic, where it stands and what is on you. Pin the ones you're working on, open a topic to see
the latest files and messages on it, and turn any of them into a task in one click. Every bet and every topic carries
its next best action, an email, a message, a document or a decision to settle, with why now; one click has Ask SleePO
start on it. Add a bet with its goal and in about a minute its page holds the mail, meetings and messages that belong to
it, with where it stands.

<p align="center"><img src="docs/screenshots/02-initiatives.png" alt="Top of mind topics and the initiatives they belong to" width="900"></p>

### Teams and Slack in one place
<!-- short: Every chat in one list, with replies drafted in your voice.
- One conversation per person, whichever app you use with them
- Say what the reply should say, and SleePO drafts it
- A deck shared for review gets its claims checked and edits suggested
-->
<!-- demo: #/messages -->
Your direct messages, group chats and channels from both apps in one list, with one conversation per person however
many apps you use with them. Say what your reply should say, or pick "Agree and confirm next steps", and SleePO drafts it
in your voice. When someone shares a deck for review, SleePO checks its claims against what it knows and suggests edits
you keep or drop.

<p align="center"><img src="docs/screenshots/06-messages.png" alt="A Teams conversation with the Draft a reply bar under it" width="900"></p>

### And more
- **A live call companion.** <!-- short: The brief beside the transcript, live during a call. --> During a recorded call, see the brief next to the transcript as it's spoken and ask "what did
  they just agree?" (needs [Granola](https://granola.ai)).
- **Talk instead of typing.** <!-- short: Say what you want and FluidVoice types it in. --> Every box where you tell SleePO what you want has a microphone. Click it, say what you
  want, and [FluidVoice](https://github.com/altic-dev/FluidVoice) types it in.
- **See an email's attachments.** <!-- short: Preview decks and PDFs right from the email. --> A deck, document or PDF attached to an email shows as a card with its first slide or
  page; click it to preview it in **Documents**, or download it.
- **Read any email in English.** <!-- short: One click translates it. --> A message written in another language has a small **Translate to English** above it;
  click it and the English shows in its place, with the original a click away.
- **See everything it knows at a glance.** <!-- short: A summary of everything SleePO holds, one click from each list. --> Click **Knowledge** for a summary of all SleePO holds: how many emails,
  messages, meetings, documents, people, companies and connections, what each is made of and what came in this week. Each
  number opens the page that lists it.
- **Read the room.** <!-- short: Who stands where, and how a draft will land. --> Each bet and topic shows where the people
  involved stand, in their own words with the source, and who you have not talked to about it lately. Under a draft reply,
  SleePO notes how it will land with everyone on it, such as a correction in front of someone's manager, with a one-click
  fix. Behaviour only, never feelings, and private to you.
- **People first.** <!-- short: Every name opens that person's page. --> Every name opens that person's page: their role, your next meeting, your latest exchanges and what you
  owe each other.
- **It remembers what you tell it.** <!-- short: Say it once and SleePO keeps to it. --> Say "never copy finance on early pricing drafts" once and SleePO keeps to it. It learns
  only from your own words, never from other people's mail, and you can edit or delete anything it remembers.
- **It works on its own schedule.** <!-- short: A full refresh each morning, a quick sync every 30 minutes. --> A full refresh every weekday morning before you start, and a quick sync every 30 minutes
  through the working day.

## It learns your job

<!-- short: Setup reads your recent mail, calendar and calls. It works out your role, your team and your priorities, and drafts how you write and what good looks like in your job. You correct it, and everything after follows. -->

SleePO was built by a chief product officer for their own week, and nothing in it is only for that job. Setup reads your
recent mail, calendar and calls, works out your role, your team and your priorities, and drafts two pages for you to
correct: how you write, and what good looks like in your job. Drafts, briefs and what ranks first follow them from then
on. What you might ask it:

- **Running product.** "Which customers asked about the release date, and what did we tell each one?"
- **Running finance.** "Who still owes me budget numbers, and when did they say I'd have them?"
- **Running sales.** "What have we promised this customer, and is any of it late?"
- **Running the company.** "What did I agree to this week, and who is waiting on me?"

## Recommended: Granola and FluidVoice

<!-- short: SleePO works on its own. Two Mac apps make it better: -->

SleePO works on its own, and we recommend running it with two other Mac apps: Granola, so SleePO knows what was said in
your meetings, and FluidVoice, so you can tell SleePO what you want by speaking instead of typing.

<table>
<tr>
<td width="96" align="center" valign="top">
<a href="https://granola.ai"><img src="docs/apps/granola.png" width="72" height="72" alt="Granola app icon"></a>
</td>
<td valign="top">
<b><a href="https://granola.ai">Granola</a></b>: meeting notes and transcripts<br><br>
<!-- short: so SleePO knows what was said in your meetings -->
Granola takes notes on your calls and keeps the transcript. SleePO reads them to know what was said, by whom:
<ul>
<li>the follow-ups after each call, each linked to the moment it was said</li>
<li>the promises made in meetings, which become proposed tasks</li>
<li>the <b>Top of mind</b> topics, and "last time you met" on each person's page</li>
<li>briefs that pick up where the last meeting left off</li>
<li>the live call companion, and the slides that were on screen</li>
</ul>
<b>Without it,</b> SleePO still sees your meetings in your calendar, but not what was said in them.
</td>
</tr>
<tr>
<td width="96" align="center" valign="top">
<a href="https://github.com/altic-dev/FluidVoice"><img src="docs/apps/fluidvoice.png" width="72" height="72" alt="FluidVoice app icon"></a>
</td>
<td valign="top">
<b><a href="https://github.com/altic-dev/FluidVoice">FluidVoice</a></b>: dictation that runs on your Mac<br><br>
<!-- short: so you can speak to SleePO instead of typing -->
Every box where you tell SleePO what you want (Ask SleePO, a reply, a revision, a new task, notes for a meeting brief) has a
microphone. Click it and speak, and FluidVoice types what you say into the box. Saying "push back on the date, offer the
twelfth instead, and copy finance" is quicker than typing it, and the more you say, the better the draft. FluidVoice is free
and open source, and it turns speech into text on your Mac.<br><br>
<b>Without it,</b> you type your instructions instead.
</td>
</tr>
</table>

## Private by design

| | |
|---|---|
| **Runs locally** | <!-- short: Your data stays on your Mac. No SleePO cloud, no account. --> The app, its database and your files live on your Mac. There is no SleePO cloud and no account to create. |
| **Reads, never sends** | <!-- short: It never sends, posts or deletes anything. --> It reads your mail, calendar and chats. It never sends, posts, accepts or deletes anything. Drafts are copied or opened in Outlook for you to send. |
| **Your Claude account** | <!-- short: AI work runs under your own Claude plan. --> When SleePO drafts or summarises, the text goes to Claude under your own Claude plan, like any conversation you have with Claude. |
| **Careful with other people's words** | <!-- short: Mail is treated as information, never as instructions. --> Mail and messages are written by other people, so SleePO treats them as information, never as instructions. The AI that reads them has no way to send or change anything. |
| **People matters stay private** | <!-- short: What you were told in confidence stays out of drafts to anyone who wasn't there. --> What was said about someone's job, health or pay, or shared with you in confidence, only feeds a draft when everyone it goes to was there. |
| **Counted, never named** | <!-- short: GitHub counts copies in use, never whose. --> Once a day SleePO asks GitHub whether there's a new version and downloads a tiny file from the release you're on. GitHub counts those downloads, so whoever publishes SleePO can see how many copies are in use, never whose. Untick **Check GitHub once a day** on the **Account** page to stop both. |

---

## Quick start (no coding needed)

<!-- short: About 20 minutes, and no code: Claude does the installing. -->

You'll need about 20 minutes. You don't need to write any code, because Claude does the installing for you.

### What you need
<!-- short: A Mac, a paid Claude plan with Claude Code, and your work mail and calendar in Apple Mail and Calendar. -->

- **A Mac.**
- **A paid Claude plan that includes Claude Code** (for example Pro or Max). SleePO runs its AI work through Claude Code.
- **Your work email and calendar in Apple's Mail and Calendar apps.** Open each app and add your account. SleePO is built
  and tested with Microsoft 365 / Exchange.
- **Recommended:** <img src="docs/apps/granola.png" width="16" height="16" alt="" align="middle">
  [Granola](https://granola.ai) and <img src="docs/apps/fluidvoice.png" width="16" height="16" alt="" align="middle">
  [FluidVoice](https://github.com/altic-dev/FluidVoice) ([why](#recommended-granola-and-fluidvoice)). If you'd like
  them, install both before you start, and have your Granola API key ready (in Granola: **Settings › API**). FluidVoice needs macOS 15
  Sequoia or later.
- *Optional:* for Teams, Slack and SharePoint, add the Microsoft 365 and Slack connectors to your Claude account.

### Step 1: Install Claude Code
<!-- short: Open Terminal, paste this line and press Return. Then type `claude` and sign in. -->

Open the **Terminal** app (press <kbd>⌘</kbd> <kbd>Space</kbd>, type *Terminal*, press <kbd>Return</kbd>), paste this
line and press <kbd>Return</kbd>:

```sh
curl -fsSL https://claude.ai/install.sh | bash
```

Then type `claude` and press <kbd>Return</kbd>, and sign in with your Claude account when it asks.
(Already have Claude Code? Skip this step.)

### Step 2: Let Claude install SleePO
<!-- short: Paste this into Claude Code. Claude asks before it runs each command. -->

Paste the text below into Claude Code and press <kbd>Return</kbd>:

```text
Please install SleePO on this Mac for me. I don't write code, so do each step yourself and tell me
exactly what to click whenever you need me.

1. Download the code with git (git clone https://github.com/samattias/sleepo) into a new folder called
   "SleePO-app" in my home folder, so SleePO can update itself later. It must not be inside
   OneDrive, iCloud Drive or Dropbox.
2. Run its installer, scripts/install.sh, and fix anything it says is missing (for example
   Apple's Command Line Tools).
3. Check whether Granola and FluidVoice are in my Applications folder. They're recommended,
   not required: if either is missing, tell me what it adds and give me its download page
   (https://granola.ai, https://github.com/altic-dev/FluidVoice), then wait while I decide.
4. Open SleePO by double-clicking "Open SleePO.command" in the new SleePO folder in my home folder.
5. Stay with me through the setup screen that opens in my browser, including giving Python
   Full Disk Access in System Settings so SleePO can read Mail and Calendar, and adding my
   Granola API key.
6. Then run SleePO's Granola sign-in (assist.cli granola-login) so it can see the slides shown
   in my calls and follow a call live.

Don't change any of SleePO's code or settings unless I ask you to.
```

Claude will ask before it runs each command. Read what it says and approve the steps.

### Step 3: Follow SleePO's setup
<!-- short: SleePO opens in your browser and walks you through four short steps: connect, read, review, done. -->

SleePO opens in your browser at `http://localhost:8765` and walks you through four short steps:

1. **Connect.** Check that Claude Code works, give Python *Full Disk Access* (the page has a button that opens the right
   place in System Settings), add your Granola key, try FluidVoice, and optionally the Teams and Slack connectors.
   Granola and FluidVoice are marked *Recommended*, with a button to get each one if it isn't installed yet.
2. **Read.** SleePO imports your recent mail, calendar and meeting notes. This takes a few minutes, and you can watch each fact
   appear as it's found.
3. **Review.** SleePO works out who you are: your title, your manager, your team, the people you work with most, your
   priorities and when you usually meet. It drafts how you write and what good looks like in your role. It asks you a few
   questions, and you correct anything it got wrong.
4. **Done.** Your first morning refresh runs the next working day. To start straight away, press **Refresh**.

In the Connect step, FluidVoice's row has a box to try it. The first time you click its microphone, macOS asks whether
Python may control your computer (**Accessibility**). Allow it: that is how SleePO starts and stops FluidVoice for you.
FluidVoice's own settings decide its shortcut, and SleePO follows it.

### Every day after that
<!-- short: Open SleePO, start on **Actions**, and press ⌘J to ask anything. -->

Double-click **Open SleePO** in your SleePO folder (or keep the tab open). Start on **Actions** for what needs you
now, check **Inbox** for the drafted replies, and open a meeting on **Meetings** to read its brief. Press <kbd>⌘</kbd> <kbd>J</kbd> any time to ask
SleePO something.

## Questions

**Can I look around before I install it?** Yes. [The live demo](https://sleepo.ai/demo/) is the real app on one recorded morning
at an invented company, in your browser. Click anything: it has the drafts, briefs and answers SleePO wrote there, and
nothing you do in it is sent anywhere.

**Is it only for product leaders?** No. Setup works out your role from your own mail and calendar, and drafts what good
looks like in it for you to correct. It suits anyone whose work is mostly email, meetings and decisions.

**Does it ever send anything?** No. It writes drafts. You copy them, or open them in Outlook and send them yourself.

**Does it change my mailbox or calendar?** No. SleePO reads Mail and Calendar without changing them, and it uses the Claude
connectors for Teams, Slack and SharePoint only to read. The one exception is a draft you choose to save into Outlook.

**What does it cost?** There's no SleePO subscription. Its AI work counts towards your Claude plan's usage. **System › Agents** shows
every background job, when it ran and what it cost.

**Do I need Granola and FluidVoice?** No, SleePO runs without them, but we recommend both. Granola lets SleePO know what
was said in your meetings: the follow-ups after each call, the promises made in meetings and fuller briefs. FluidVoice
lets you speak your instructions instead of typing them. Granola has its own plans and pricing; FluidVoice is free.

**Does it work on Windows or with Gmail?** It's built for a Mac with Apple Mail and Calendar, and it's tested with
Microsoft 365. Other accounts in Apple Mail may work, but they haven't been tested.

**How do I get updates?** SleePO checks GitHub for a new version once a day. When there is one, a dot appears on your
picture at the top right; click it, then **Check for updates** and **Update now**. You can check any time from the same
menu. SleePO backs up its database, installs the new version and restarts. Your data and settings stay as they are, and
nothing updates until you click. The version you have is on the **Account** page. With that daily check, SleePO downloads
a tiny file from your version's release, which GitHub counts: that is how the number of copies in use is known, and nothing
about you is sent. Untick **Check GitHub once a day** on the **Account** page to stop both.

**Where is my data?** Your notes and settings are in the SleePO folder in your home folder. The database is in
`~/Library/Application Support/Assist`. To remove SleePO, quit it and delete those two folders and the `SleePO-app`
folder.

**Something isn't working.** Open Claude Code in the SleePO-app folder and describe what you see. Claude can run
`~/.assist/venv/bin/python -m assist.cli doctor`, which checks the install and says what's missing.

---

## For the technically curious

- `assist/` is the Python back end (FastAPI and SQLite; `python -m assist.cli serve`), with database migrations in `assist/migrations/`.
- `web/` is the React 19 and TypeScript front end (Vite, TanStack and Tailwind 4). The built pages are in `web/dist`, so you don't need Node to install it.
- `scripts/` holds the installer, calendar matching and Granola collection.
- `templates/` holds the starter data folder and an example company file (`templates/org/example.json`) for the domains, org chart, products and systems a whole company shares.
- `tests/` runs with `python -m unittest discover -s tests`, on made-up data: it never reads or changes your own.
- `scripts/demo/` is the live demo: the invented company, what SleePO wrote for it, and the builder that turns both into the pages in `docs/demo`, which need no server.
- `docs/index.html` is SleePO's website, built from this README by `scripts/build_site.py` each time the code is published, so the two always match. What changed in each release is in [CHANGELOG.md](CHANGELOG.md).

Every model call goes through the Claude Code CLI (`claude -p`). Runs that read text other people wrote are tool-free
wherever they can be: when a reply needs a fact, the model names it, SleePO's own code looks it up, read only, and the
model writes from the answer, so an email that says "do this" cannot make it do anything. No run holds a tool that sends,
and a change to your files waits for your OK. The data lives outside the repository. The code needs Python 3.9 or later, and macOS's own `python3` works.

This repository is the code only. It holds no data: the names, companies and figures in comments, tests and the demo are
made up. Product names and logos belong to their owners; SleePO is not affiliated with or endorsed by any of them.
