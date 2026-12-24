"""The invented company behind SleePO's live demo and the README's pictures (24 Dec 2026).

Nobody and nothing in this file is real: Northwind Labs makes workflow software, Jamie Morgan runs its product team, and it is
always Monday 30 November 2026, 10:04 in London. build.py puts all of this into a new, empty SleePO in a temporary
folder, lets SleePO do its own work on it, and records what its pages show.

What is here is what a company would have anyway: people, companies, bets, mail, Teams and Slack, calendar, recorded meetings
and files. What SleePO makes of it (statuses, briefs, follow-ups, recommended replies, summaries, answers) is not written here:
it is SleePO's own work on this material, done once by build.py --write and kept in state.json.
"""
import json
import random
from datetime import datetime, timedelta, timezone

NOW = datetime(2026, 11, 30, 10, 4, tzinfo=timezone.utc)   # London is on UTC in November
ME = "Jamie Morgan"
D = "northwind.example"

PROFILE = dict(full_name=ME, emails=[f"jamie.morgan@{D}"], aliases=["jamie morgan", "jamie"], role="Chief Product Officer", role_short="CPO",
               pronouns="they/them", timezone="Europe/London", signoff="-Jamie", spelling="British", meeting_days="mon,tue,wed,thu",
               meeting_hours="12:00-17:30", meeting_minutes=30, manager="Priya Raman", manager_title="CEO", plan_title="2027 plan")
ORG = {"name": "Northwind Labs", "domains": [D], "address_pattern": "{first}.{last}@" + D, "site": D, "company_names": ["northwind"],
       "about": {"what": "workflow software", "strategy": "workflow software; about 250 customers, $24M ARR", "review": "a workflow software company"},
       "products": [["studio", "Northwind Studio", r"\bNorthwind Studio\b|\bStudio\b", False], ["connect", "Northwind Connect", r"\bNorthwind Connect\b", False],
                    ["flowpilot", "Flowpilot", r"\bFlowpilot\b", False]]}

ORGS = [   # name, kind, domain, what it is to us
    ("Northwind Labs", "internal", D, None),
    ("Halcyon Freight", "customer", "halcyonfreight.example", "customer"),
    ("Fernhill Bank", "customer", "fernhillbank.example", "customer"),
    ("Larkspur Retail", "customer", "larkspurretail.example", "customer"),
    ("Aldermoor Health", "customer", "aldermoorhealth.example", "prospect"),
    ("Kestrel Systems", "partner", "kestrelsystems.example", "partner"),
]

PEOPLE = [   # name, title, company, manager, department, place
    (ME, "Chief Product Officer", "Northwind Labs", "Priya Raman", "Product", "London"),
    ("Priya Raman", "Chief Executive Officer", "Northwind Labs", None, "Executive", "London"),
    ("Marcus Feld", "VP Engineering", "Northwind Labs", ME, "Engineering", "Berlin"),
    ("Noah Whitaker", "Director of Product Management", "Northwind Labs", ME, "Product", "London"),
    ("Theo Blake", "Head of Design", "Northwind Labs", ME, "Design", "Manchester"),
    ("Kai Tanaka", "Senior Product Manager, AI", "Northwind Labs", "Noah Whitaker", "Product", "London"),
    ("Rafael Costa", "Principal Architect", "Northwind Labs", "Marcus Feld", "Engineering", "Lisbon"),
    ("Elena Sorensen", "VP Sales EMEA", "Northwind Labs", "Priya Raman", "Sales", "Copenhagen"),
    ("Ruth Adeyemi", "Finance Director", "Northwind Labs", "Priya Raman", "Finance", "London"),
    ("Diego Alvarez", "Head of Customer Success", "Northwind Labs", "Priya Raman", "Customer Success", "Madrid"),
    ("Clara Holloway", "VP Marketing", "Northwind Labs", "Priya Raman", "Marketing", "London"),
    ("Owen Price", "Alliances Director", "Kestrel Systems", None, None, "Dublin"),
    ("Lena Fischer", "Head of Operations", "Halcyon Freight", None, None, "Hamburg"),
    ("Anke Petersen", "Dispatch Lead", "Halcyon Freight", None, None, "Hamburg"),
    ("Sofia Marchetti", "Chief Information Officer", "Aldermoor Health", None, None, "Milan"),
]

BETS = [
    dict(slug="flowpilot", name="Flowpilot AI assistant", weight=5, owner=ME, health="on track",
         goal="Flowpilot generally available in March, with 25 design-partner customers using it every week",
         key_people=["Kai Tanaka", "Marcus Feld", "Rafael Costa"], themes=["AI", "assistant"],
         regex=r"(?i)flowpilot|\bAI assistant|design[- ]partner|workflow suggestion|inference",
         plan="Ship an AI assistant customers rely on every week",
         about="Flowpilot is the AI assistant inside Northwind Studio: it drafts workflows from a description and suggests the next step while people build.",
         was=("on track", "Beta is with 18 design partners; the scope for general availability is decided on Friday 4 December.")),
    dict(slug="enterprise-tier", name="Enterprise tier & pricing", weight=4, owner=ME, health="at risk",
         goal="A new Enterprise tier priced, packaged and on the price list for the Q1 renewals",
         key_people=["Ruth Adeyemi", "Elena Sorensen", "Clara Holloway"], themes=["pricing", "packaging"],
         regex=r"(?i)enterprise tier|pricing|packaging|price list|discount|guardrail",
         plan="Grow net revenue retention to 115%",
         about="A third tier above Team and Business, for customers who need single sign-on, audit logs, data residency and a named success manager.",
         was=("at risk", "The price list is drafted; the discount ceiling is not agreed between Finance and Sales.")),
    dict(slug="platform-2", name="Platform 2.0 migration", weight=4, owner="Marcus Feld", health="on track",
         goal="Every customer on the new multi-region platform by June, at 99.95% uptime",
         key_people=["Marcus Feld", "Rafael Costa", "Diego Alvarez"], themes=["platform", "reliability"],
         regex=r"(?i)platform 2|migrat|multi-region|uptime|cut-?over|runbook|freeze",
         plan="A platform enterprises trust",
         about="The move from the single-region platform to the new multi-region one, customer by customer, with no downtime during business hours.",
         was=("on track", "212 of 252 customers are migrated; the last 40 need a plan by 9 December.")),
    dict(slug="partners", name="Partner ecosystem", weight=3, owner=ME, health="on track",
         goal="Kestrel Systems reselling Northwind Studio, and three certified partners by Q2",
         key_people=["Owen Price", "Elena Sorensen", "Noah Whitaker"], themes=["partners", "marketplace"],
         regex=r"(?i)kestrel|reseller|marketplace|certified partner|partner council",
         plan="Reach new markets through partners",
         about="Selling and delivering Northwind Studio through partners, starting with Kestrel Systems as the first reseller.",
         was=("on track", "Kestrel's reseller terms are agreed in principle; the product terms and the margin split are open.")),
    dict(slug="plan-2027", name="2027 roadmap & budget", weight=3, owner=ME, health="on track",
         goal="A board-approved 2027 roadmap and R&D budget by 17 December",
         key_people=["Priya Raman", "Ruth Adeyemi", "Noah Whitaker"], themes=["roadmap", "budget"],
         regex=r"(?i)roadmap|budget|2027 plan|board pack|pre-read|three bets",
         plan="One roadmap, funded and understood",
         about="One roadmap for 2027 across product, design and engineering, funded within the R&D envelope the board approves in December.",
         was=("on track", "The board pre-read is outlined; the team roadmaps are merged into one view.")),
]


def at(day, clock):
    """'11-30', '08:12' -> that moment in London (UTC in winter)."""
    month, d = map(int, day.split("-"))
    h, m = map(int, clock.split(":"))
    return datetime(2026, month, d, h, m, tzinfo=timezone.utc)


# ---------------------------------------------------------------- mail
DISCOUNT_MODEL = """Enterprise tier discount model
Scenario | Standard ceiling | Multi-year ceiling | Gross margin on the tier
A | 20% | 20% | 79%
B | 20% | 25% (exception) | 76%
C | 20% | 30% | 73%
Floor agreed with the board: 75%
Assumptions: list price EUR 68 per seat per month; 41 renewals in Q1; 14 expected to ask for a multi-year deal; support cost EUR 9 per seat."""
FEEDBACK = """Flowpilot design-partner feedback: interviews with 14 of 18 partners, 9 to 26 November 2026
1. What they use: describing a workflow and getting a first draft (14 of 14), explaining an existing workflow (9 of 14).
2. What they ask for: workflow suggestions, the next step proposed while they build (11 of 14); templates by industry (5 of 14); a German interface (3 of 14).
3. Would they pay for suggestions: six were asked, four said yes as an add-on, two expected it in the seat price.
4. What worries them: data residency in the EU (2 of 14: Halcyon Freight and Fernhill Bank); who sees the prompts (4 of 14).
5. Use: weekly active use is 64% of beta seats in the week of 23 November, 41% four weeks before."""
RUNBOOK = """Halcyon Freight: cut-over runbook, version 2, 27 November 2026 (Diego Alvarez)
Option 1, everything at once: Wednesday 16 December, 20:00 CET. Dispatch API and reporting move together. Four hours, read-only for the first two.
Option 2, in two steps. Step A: reporting workloads, any evening, no effect on dispatch, about 90 minutes. Step B: dispatch API, 20:00 CET, about three hours.
Rollback: both options can be reversed within 24 hours. Contact during the cut-over: Diego Alvarez, Rafael Costa.
Open: Halcyon's change freeze is 14 December to 10 January; parallel running of the dispatch API is possible for up to 72 hours at no cost."""

MAIL = [   # id, folder, from, to, cc, subject, when, text, conversation, read, attachments
    ("m-01", "sent", ME, ["Lena Fischer"], ["Diego Alvarez"], "Halcyon Freight: Platform 2.0 cut-over date", at("11-20", "15:20"),
     "Hi Lena,\n\nThanks for the call earlier. As discussed, we'd like to move Halcyon to the new multi-region platform on Wednesday 16 December, starting at "
     "20:00 CET so the switch happens outside your dispatch hours.\n\nDiego will send the runbook next week. Please let me know if that date works for your team.\n\nThanks,\n-Jamie",
     "halcyon", 1, []),
    ("m-02", "inbox", "Diego Alvarez", ["Lena Fischer"], [ME, "Anke Petersen"], "RE: Halcyon Freight: Platform 2.0 cut-over date", at("11-24", "15:10"),
     "Hi Lena,\n\nAs promised, here is the runbook for the cut-over, with the timings and the people to call on the night. Happy to go through it on Monday.\n\nBest,\nDiego",
     "halcyon", 1, [("Halcyon cut-over runbook.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", 88211, RUNBOOK)]),
    ("m-03", "inbox", "Anke Petersen", ["Diego Alvarez"], [ME, "Lena Fischer"], "AW: Umstellung auf Platform 2.0: zwei Punkte aus der Disposition", at("11-27", "10:40"),
     "Hallo Diego,\n\nvielen Dank für das Runbook. Wir haben es heute im Team durchgesprochen. Zwei Punkte aus der Disposition:\n\n"
     "- Während der Umstellung brauchen wir mindestens eine Stunde Parallelbetrieb, damit keine Sendung verloren geht.\n"
     "- Die Berichte können jederzeit umziehen, am besten vor dem 14. Dezember.\n\nAm Montag bin ich im Termin dabei.\n\nViele Grüße\nAnke Petersen\nLeiterin Disposition, Halcyon Freight",
     "halcyon-dispatch", 1, []),
    ("m-04", "inbox", "Lena Fischer", [ME], ["Diego Alvarez"], "RE: Halcyon Freight: Platform 2.0 cut-over date", at("11-30", "08:12"),
     "Hi Jamie,\n\nThanks for the runbook. Our dispatch leads tell me 16 December falls inside our peak-season freeze: no system changes between 14 December and 10 January.\n\n"
     "Could we move the cut-over to the week of 18 January? Or move only our reporting workloads before the freeze, and the dispatch API after it?\n\n"
     "I'm seeing our CTO on Friday, so an answer by Thursday would really help.\n\nBest regards,\nLena",
     "halcyon", 0, []),
    ("m-05", "inbox", "Priya Raman", [ME], [], "Board pre-read: the three bets", at("11-30", "07:48"),
     "Jamie,\n\nFollowing Thursday's leadership meeting: can you own the product section of the December board pre-read? I'd like the three bets for 2027, "
     "what we stop doing to fund them, and the one metric we'll report for each.\n\nCould you send me a first draft by Wednesday 9 December? Happy to review an outline before then if that helps.\n\nPriya",
     "board", 0, []),
    ("m-06", "inbox", "Kai Tanaka", [ME], ["Noah Whitaker"], "Flowpilot design-partner feedback: summary", at("11-30", "09:30"),
     "Hi Jamie,\n\nAttached is the summary of interviews with 14 of our 18 design partners. Headlines:\n\n- Workflow suggestions are the most-asked feature (11 of 14).\n"
     "- Weekly active use is at 64% of beta seats.\n- Two partners raised data residency for the EU region.\n\nHappy to walk you through it before Friday's GA decision.\n\nKai",
     "feedback", 0, [("Flowpilot design-partner feedback.pdf", "application/pdf", 812345, FEEDBACK)]),
    ("m-07", "sent", ME, ["Kai Tanaka"], [], "RE: Flowpilot design-partner feedback: summary", at("11-30", "09:45"),
     "Thanks Kai, this is exactly what we need for 15:30.\n\n-Jamie", "feedback", 1, []),
    ("m-08", "inbox", "Ruth Adeyemi", [ME], ["Elena Sorensen"], "Enterprise tier: discount guardrails", at("11-27", "16:40"),
     "Hi Jamie,\n\nAhead of Thursday: I've modelled the three discount levels on the Enterprise tier. At a 30% ceiling on multi-year deals, gross margin on the tier drops below our 75% floor.\n\n"
     "Can we agree a 20% standard ceiling with a 25% exception that needs my sign-off? The model is attached.\n\nRuth",
     "discount", 1, [("Enterprise tier discount model.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", 48211, DISCOUNT_MODEL)]),
    ("m-09", "sent", ME, ["Ruth Adeyemi"], ["Elena Sorensen"], "RE: Enterprise tier: discount guardrails", at("11-27", "17:05"),
     "Thanks Ruth, very clear. Let's settle it on Thursday; I'll bring a view on the exception process.\n\n-Jamie", "discount", 1, []),
    ("m-10", "inbox", "Owen Price", [ME], ["Elena Sorensen"], "Kestrel reseller: product questions", at("11-27", "11:20"),
     "Hi Jamie,\n\nGreat to see the reseller terms come together. Before our partner council on 8 December, two product questions from my team:\n\n"
     "1. What are the API rate limits on Northwind Connect for the Enterprise tier?\n2. Could you share a roadmap slide we can show to our first three target accounts?\n\nThanks,\nOwen",
     "kestrel", 1, []),
    ("m-11", "inbox", "Sofia Marchetti", [ME], [], "Security review follow-up", at("11-26", "15:02"),
     "Dear Jamie,\n\nThank you for walking our security team through the platform this afternoon. To close our review we need your SOC 2 bridge letter covering "
     "the period since your last report.\n\nCould you send it by Friday 4 December?\n\nKind regards,\nSofia Marchetti\nCIO, Aldermoor Health",
     "aldermoor", 1, []),
    ("m-12", "sent", ME, ["Sofia Marchetti"], [], "RE: Security review follow-up", at("11-26", "15:40"),
     "Dear Sofia,\n\nThank you, and thanks to your team for the questions. I'll send the bridge letter by Friday 4 December.\n\nBest regards,\n-Jamie", "aldermoor", 1, []),
    ("m-13", "inbox", "Clara Holloway", [ME], ["Kai Tanaka"], "Flowpilot launch messaging: first draft", at("11-27", "09:45"),
     "Hi Jamie,\n\nFirst draft of the launch messaging for Flowpilot is in the shared folder. Could you check the three proof points are ones product is comfortable standing behind?\n\nClara",
     "messaging", 1, []),
    ("m-14", "sent", ME, ["Clara Holloway"], [], "RE: Flowpilot launch messaging: first draft", at("11-27", "10:20"),
     "Thanks Clara. Two of the three proof points are solid; I'll send you a source for the time-saved claim.\n\n-Jamie", "messaging", 1, []),
    ("m-15", "inbox", "Diego Alvarez", [ME, "Elena Sorensen", "Noah Whitaker", "Marcus Feld"], [], "FYI: Larkspur renewal signed", at("11-27", "17:30"),
     "All,\n\nFYI: Larkspur Retail signed their three-year renewal this afternoon, including Flowpilot seats from GA. Thanks to everyone who joined the exec review.\n\nDiego",
     "larkspur", 1, []),
    ("m-16", "sent", ME, ["Marcus Feld"], [], "Cut-over risk list for Thursday", at("11-27", "12:10"),
     "Hi Marcus,\n\nFor Thursday's cut-over review, could you bring the risk list for the last 40 customers, grouped by region and by the customer's freeze dates?\n\nThanks,\n-Jamie",
     "risk", 1, []),
    ("m-17", "inbox", "Clara Holloway", [ME, "Priya Raman", "Marcus Feld", "Noah Whitaker", "Theo Blake", "Elena Sorensen", "Ruth Adeyemi", "Diego Alvarez"], [],
     "All-hands on 10 December: agenda", at("11-27", "14:05"),
     "Hi all,\n\nThe agenda for the December all-hands is in the shared folder. Each leader has five minutes; please send me your three slides by Monday 7 December.\n\nClara",
     "allhands", 1, []),
    ("m-18", "inbox", "Noah Whitaker", [ME], ["Theo Blake", "Marcus Feld"], "2027 roadmap: the merged view", at("11-27", "15:05"),
     "Hi Jamie,\n\nThe three team roadmaps are now in one view, in the planning folder. Two things I'd stop to fund the bets: the on-premise installer (4% of customers, 11% of our release effort) "
     "and the old reporting module once Platform 2.0 is done.\n\nComments by Wednesday would be great.\n\nNoah", "roadmap", 1, []),
    ("m-19", "inbox", "Elena Sorensen", [ME], ["Diego Alvarez"], "Fernhill Bank: renewal on 4 January", at("11-26", "09:20"),
     "Hi Jamie,\n\nFernhill renews on 4 January and wants to talk about the new tier on Wednesday 2 December. They asked about audit logs and EU data residency, not about price. "
     "Could you join for the product part?\n\nElena", "fernhill", 1, []),
    ("m-20", "sent", ME, ["Elena Sorensen"], ["Diego Alvarez"], "RE: Fernhill Bank: renewal on 4 January", at("11-26", "09:55"),
     "Yes, happy to join. I'll cover audit logs and residency, you take the commercials.\n\n-Jamie", "fernhill", 1, []),
    ("m-21", "inbox", "Theo Blake", [ME], ["Noah Whitaker"], "Onboarding: two options for the setup checklist", at("11-25", "10:30"),
     "Hi Jamie,\n\nTwo options for the setup checklist: a short one (four steps, three weeks of design) or a guided one that uses Flowpilot (eight weeks). "
     "The short one fits Q1 whatever happens with GA. I'll bring both to Wednesday's critique.\n\nTheo", "onboarding", 1, []),
    ("m-22", "inbox", "Rafael Costa", [ME, "Kai Tanaka"], ["Marcus Feld"], "Flowpilot: how we measure inference cost", at("11-24", "11:05"),
     "Hi both,\n\nThis week I'm running the beta's real traffic through the new model for three days. You'll have cost per active seat on Monday, and the curve at five times the volume by Friday.\n\nRafael",
     "inference", 1, []),
    ("m-23", "sent", ME, ["Kai Tanaka"], [], "RE: Flowpilot beta usage", at("11-25", "16:05"),
     "Thanks Kai, this is great progress. Let's keep the GA decision on Friday 4 December and use your summary as the pre-read.\n\n-Jamie", "beta", 1, []),
    ("m-24", "inbox", "Priya Raman", [ME, "Marcus Feld", "Elena Sorensen", "Ruth Adeyemi", "Diego Alvarez", "Clara Holloway"], [], "Leadership meeting on Thursday: agenda", at("11-25", "08:30"),
     "All,\n\nTwo topics on Thursday: the December board, and the Enterprise tier. Please read Ruth's note on the R&D envelope before we meet.\n\nPriya", "leadership", 1, []),
    ("m-25", "inbox", "Owen Price", ["Elena Sorensen"], [ME], "Kestrel reseller agreement: agreed terms", at("11-19", "14:15"),
     "Hi Elena,\n\nOur legal team is happy with the reseller agreement as it stands. What is left on our side is the margin split and the product annex.\n\nOwen", "kestrel-terms", 1, []),
    ("m-26", "sent", ME, ["Theo Blake", "Noah Whitaker"], [], "Q1 design capacity", at("11-18", "13:20"),
     "Hi both,\n\nCould you show me what design can take on in Q1 if Flowpilot ships in March? One page is enough.\n\nThanks,\n-Jamie", "capacity", 1, []),
]
NEWSLETTERS = [   # from outside, never written to: kept out of the list by the app's own rule
    ("n-01", "Fieldnotes Weekly", "hello@fieldnotes.example", "Five product teams on saying no", at("11-30", "06:05"),
     "This week: how five product teams decide what to stop.\n\nRead online. You receive this email because you subscribed. Unsubscribe."),
    ("n-02", "Ledgerline", "billing@ledgerline.example", "Your November invoice is ready", at("11-28", "07:00"),
     "Hello,\n\nYour invoice for November is ready to download.\n\nThis is an automated message, please do not reply. Unsubscribe from billing notices."),
]

# ---------------------------------------------------------------- Teams and Slack
MARCUS, KAI, GA, COUNCIL = "19:marcus-jamie@unq.gbl.spaces", "D0NWKAI", "19:flowpilotga@thread.v2", "C0NWCOUNCIL"
RUTH, THEO, ELENA, CLARA = "19:ruth-jamie@unq.gbl.spaces", "19:theo-jamie@unq.gbl.spaces", "19:elena-jamie@unq.gbl.spaces", "D0NWCLARA"
DIEGO, CUTOVER, NOAH = "19:diego-jamie@unq.gbl.spaces", "19:cutover@thread.tacv2", "D0NWNOAH"
CHAT = [   # app, conversation id, its name, kind, author, when, text
    ("teams", DIEGO, "1:1 chat Diego Alvarez", "dm", "Diego Alvarez", at("11-27", "17:55"),
     "Runbook for Halcyon is updated for both options. I'll bring it to Monday's call with Lena."),
    ("teams", CUTOVER, "Teams channel: Cut-over", "channel", "Rafael Costa", at("11-30", "07:55"), "Weekend batch: 6 more customers migrated, all checks green. 212 of 252 done."),
    ("teams", CUTOVER, "Teams channel: Cut-over", "channel", "Marcus Feld", at("11-30", "08:10"), "Great work. The risk list for the last 40 comes to Thursday's review."),
    ("teams", MARCUS, "1:1 chat Marcus Feld", "dm", "Marcus Feld", at("11-30", "08:32"),
     "Morning! Ahead of our 1:1 on Wednesday: the cut-over risk list is nearly done. 31 of the last 40 customers are straightforward, 9 have freeze windows."),
    ("teams", MARCUS, "1:1 chat Marcus Feld", "dm", ME, at("11-30", "08:38"), "Great, thanks. Halcyon is one of the 9: Lena just asked to move their cut-over to January."),
    ("teams", MARCUS, "1:1 chat Marcus Feld", "dm", "Marcus Feld", at("11-30", "08:44"),
     "Thought so. We could split it: reporting before the freeze, the dispatch API in January. Rafael says that's about two extra days of work for us."),
    ("teams", MARCUS, "1:1 chat Marcus Feld", "dm", ME, at("11-30", "08:46"), "Lena suggested that too. Can you check it doesn't push anyone else past June?"),
    ("teams", MARCUS, "1:1 chat Marcus Feld", "dm", "Marcus Feld", at("11-30", "09:24"), "Checked: no knock-on. June holds even if all 9 freeze customers split this way."),
    ("teams", MARCUS, "1:1 chat Marcus Feld", "dm", "Marcus Feld", at("11-30", "09:40"),
     "For the GA review this afternoon: Rafael has the inference cost. €0.42 per active seat per month on the new model, well under the €1 budget."),
    ("teams", MARCUS, "1:1 chat Marcus Feld", "dm", ME, at("11-30", "09:47"),
     "That changes the picture on workflow suggestions. Can you ask Rafael to bring the curve by usage tier?"),
    ("teams", MARCUS, "1:1 chat Marcus Feld", "dm", "Marcus Feld", at("11-30", "09:53"), "Will do. He'll bring the EU-region numbers too, in case residency comes up."),
    ("slack", KAI, "DM Kai Tanaka", "dm", "Kai Tanaka", at("11-30", "09:34"),
     "Sent you the design-partner summary by email. Short version: everyone wants workflow suggestions, and two EU partners asked about data residency."),
    ("slack", KAI, "DM Kai Tanaka", "dm", ME, at("11-30", "09:41"), "Thanks Kai. Can you add which of the 11 would pay for it as an add-on? That's the question Ruth will ask."),
    ("slack", KAI, "DM Kai Tanaka", "dm", "Kai Tanaka", at("11-30", "09:43"), "Yes, I'll have it before the 15:30."),
    ("teams", GA, "Group chat: Flowpilot GA", "group", "Rafael Costa", at("11-30", "09:38"),
     "Inference cost on the new model: €0.42 per active seat per month at current usage. Curve by tier coming before the review."),
    ("teams", GA, "Group chat: Flowpilot GA", "group", "Noah Whitaker", at("11-30", "09:44"), "Nice. That makes the add-on pricing much easier."),
    ("teams", GA, "Group chat: Flowpilot GA", "group", "Kai Tanaka", at("11-30", "09:50"), "Agenda for 15:30 is in the invite: feedback headlines, cost, scope options, decision."),
    ("slack", COUNCIL, "#product-council", "channel", "Noah Whitaker", at("11-27", "15:10"), "The merged roadmap view for 2027 is up in the planning folder. Comments welcome before Wednesday."),
    ("slack", COUNCIL, "#product-council", "channel", "Theo Blake", at("11-27", "15:32"),
     "Design capacity for Q1 is in the second tab. We're tight on onboarding if Flowpilot GA lands in March."),
    ("teams", RUTH, "1:1 chat Ruth Adeyemi", "dm", "Ruth Adeyemi", at("11-27", "16:45"), "Sent you the discount model. Happy to walk through it on Tuesday if that's easier than Thursday."),
    ("teams", RUTH, "1:1 chat Ruth Adeyemi", "dm", ME, at("11-27", "17:02"), "Thanks Ruth, Thursday works. I'll come with a view on the exception process."),
    ("teams", THEO, "1:1 chat Theo Blake", "dm", "Theo Blake", at("11-27", "16:20"),
     "Could you join Wednesday's onboarding critique for the first 15 minutes? I'd like your call on the setup checklist before we build it."),
    ("teams", THEO, "1:1 chat Theo Blake", "dm", ME, at("11-27", "16:52"), "Yes, I'll be there from the start."),
    ("teams", ELENA, "1:1 chat Elena Sorensen", "dm", "Elena Sorensen", at("11-30", "08:31"), "Top 20 renewal accounts are in the pricing folder. Six of them will push for multi-year discounts."),
    ("teams", ELENA, "1:1 chat Elena Sorensen", "dm", "Elena Sorensen", at("11-30", "09:12"), "Which tier should we quote Fernhill Bank on Wednesday: Business or Enterprise?"),
    ("slack", CLARA, "DM Clara Holloway", "dm", "Clara Holloway", at("11-27", "10:02"), "Did you get a chance to look at the proof points? No rush before Friday."),
    ("slack", CLARA, "DM Clara Holloway", "dm", ME, at("11-27", "10:15"),
     "Looking at them now. The usage number is solid; the time-saved claim needs a source. I'll send you one."),
    ("slack", NOAH, "DM Noah Whitaker", "dm", "Noah Whitaker", at("11-27", "17:20"), "Reference calls for the Principal PM finalists are booked for Wednesday."),
    ("slack", NOAH, "DM Noah Whitaker", "dm", ME, at("11-27", "17:31"), "Perfect, thanks. Let's go through the roadmap view on Monday."),
]

# ---------------------------------------------------------------- calendar: last week (recorded) and this week
TEAMS_CALL = "Microsoft Teams Meeting"
LEADERS = ["Priya Raman", "Marcus Feld", "Elena Sorensen", "Ruth Adeyemi", "Diego Alvarez", "Clara Holloway"]
EVENTS = [   # id, subject, day, start, end, attendees, organiser, where, agenda
    ("w1-lead", "Product leadership weekly", "11-23", "14:00", "15:00", ["Marcus Feld", "Noah Whitaker", "Theo Blake", "Kai Tanaka"], ME, TEAMS_CALL, ""),
    ("w1-priya", "1:1 Priya / Jamie", "11-24", "13:00", "13:30", ["Priya Raman"], "Priya Raman", TEAMS_CALL, ""),
    ("w1-pricing", "Pricing working group", "11-24", "14:00", "14:45", ["Ruth Adeyemi", "Elena Sorensen", "Clara Holloway"], ME, TEAMS_CALL, ""),
    ("w1-kestrel", "Kestrel partnership sync", "11-25", "15:30", "16:00", ["Owen Price", "Elena Sorensen"], "Owen Price", TEAMS_CALL, ""),
    ("w1-aldermoor", "Aldermoor Health: security review", "11-26", "14:00", "14:45", ["Sofia Marchetti", "Diego Alvarez"], "Diego Alvarez", TEAMS_CALL, ""),
    ("w1-leaders", "Leadership meeting", "11-26", "16:00", "17:00", LEADERS, "Priya Raman", TEAMS_CALL, "1. December board\n2. Enterprise tier"),
    ("w1-readout", "Flowpilot design-partner readout", "11-27", "14:00", "15:00", ["Kai Tanaka", "Marcus Feld", "Rafael Costa", "Noah Whitaker"], "Kai Tanaka", TEAMS_CALL, ""),
    ("w2-standup", "Platform 2.0 stand-up", "11-30", "09:00", "09:20", ["Marcus Feld", "Rafael Costa", "Diego Alvarez"], "Marcus Feld", TEAMS_CALL, ""),
    ("w2-noah", "1:1 Noah / Jamie", "11-30", "13:00", "13:30", ["Noah Whitaker"], ME, TEAMS_CALL, ""),
    ("w2-lead", "Product leadership weekly", "11-30", "14:00", "15:00", ["Marcus Feld", "Noah Whitaker", "Theo Blake", "Kai Tanaka"], ME, TEAMS_CALL,
     "Standing agenda: bets, delivery, risks, asks."),
    ("w2-ga", "Flowpilot GA scope review", "11-30", "15:30", "16:30", ["Marcus Feld", "Kai Tanaka", "Rafael Costa", "Noah Whitaker"], ME, TEAMS_CALL,
     "1. Design-partner feedback headlines (Kai)\n2. Inference cost by usage tier (Rafael)\n3. GA scope options\n4. Decision and next steps"),
    ("w2-halcyon", "Halcyon Freight: migration plan", "11-30", "16:30", "17:00", ["Lena Fischer", "Anke Petersen", "Diego Alvarez", "Marcus Feld"], "Diego Alvarez", TEAMS_CALL, ""),
    ("w2-priya", "1:1 Priya / Jamie", "12-01", "13:00", "13:30", ["Priya Raman"], "Priya Raman", TEAMS_CALL, ""),
    ("w2-budget", "Budget walk-through", "12-01", "14:00", "14:45", ["Ruth Adeyemi"], "Ruth Adeyemi", TEAMS_CALL, ""),
    ("w2-aldermoor", "Aldermoor Health: security close-out", "12-01", "16:00", "16:30", ["Sofia Marchetti", "Diego Alvarez"], "Diego Alvarez", TEAMS_CALL, ""),
    ("w2-marcus", "1:1 Marcus / Jamie", "12-02", "12:30", "13:00", ["Marcus Feld"], ME, TEAMS_CALL, ""),
    ("w2-critique", "Design critique: onboarding flow", "12-02", "14:00", "14:30", ["Theo Blake", "Noah Whitaker"], "Theo Blake", TEAMS_CALL, ""),
    ("w2-fernhill", "Fernhill Bank: renewal call", "12-02", "15:00", "15:30", ["Elena Sorensen", "Diego Alvarez"], "Elena Sorensen", TEAMS_CALL, ""),
    ("w2-theo", "1:1 Theo / Jamie", "12-03", "12:30", "13:00", ["Theo Blake"], ME, TEAMS_CALL, ""),
    ("w2-discount", "Discount guardrails", "12-03", "13:30", "14:15", ["Ruth Adeyemi", "Elena Sorensen"], "Ruth Adeyemi", TEAMS_CALL, ""),
    ("w2-cutover", "Platform 2.0 cut-over review", "12-03", "15:00", "16:00", ["Marcus Feld", "Rafael Costa", "Diego Alvarez"], "Marcus Feld", TEAMS_CALL, ""),
    ("w2-focus", "Focus: board pre-read", "12-04", "10:00", "12:00", [], ME, "", ""),
    ("w2-decision", "Flowpilot GA decision", "12-04", "14:00", "14:30", ["Marcus Feld", "Kai Tanaka", "Noah Whitaker"], ME, TEAMS_CALL, ""),
]
EVENT_BET = {"w1-lead": "flowpilot", "w1-priya": "plan-2027", "w1-pricing": "enterprise-tier", "w1-kestrel": "partners", "w1-leaders": "plan-2027", "w1-readout": "flowpilot",
             "w2-standup": "platform-2", "w2-lead": "flowpilot", "w2-ga": "flowpilot", "w2-noah": "plan-2027", "w2-halcyon": "platform-2", "w2-priya": "plan-2027",
             "w2-budget": "plan-2027", "w2-fernhill": "enterprise-tier", "w2-discount": "enterprise-tier", "w2-cutover": "platform-2", "w2-decision": "flowpilot", "w2-focus": "plan-2027"}

# what was said: (minutes:seconds, who, words), and Granola's summary
SAID = {
    "w1-lead": ("Weekly review of the bets. Flowpilot beta use is at 61% of seats, up from 41% a month ago. Platform 2.0 is at 206 of 252 customers. "
                "Design is tight in Q1 if Flowpilot ships in March; onboarding scope is open.", [
        ("0:00", ME, "Afternoon everyone. Same order as usual: the bets, then delivery, then risks. Kai, can you start with Flowpilot?"),
        ("0:25", "Kai Tanaka", "Yes. Weekly active use is at 61 percent of beta seats. A month ago it was 41. The partner interviews finish on Thursday and I'll present them on Friday."),
        ("1:10", ME, "What's the one thing you're hearing most?"),
        ("1:20", "Kai Tanaka", "Workflow suggestions. They like that it drafts the workflow, but they want it to tell them what to do next."),
        ("2:05", "Marcus Feld", "On cost, Rafael is testing the new model this week. I don't want us to promise suggestions for March before we have that number."),
        ("2:40", ME, "Agreed. Numbers first, then scope. Let's keep the decision on Friday the 4th."),
        ("8:30", "Marcus Feld", "Platform 2.0 is at 206 of 252 customers. Two cut-overs slipped by a week, both because the customer asked."),
        ("9:20", "Noah Whitaker", "The last forty are the awkward ones. Some have freeze windows we didn't know about when we set June."),
        ("9:50", "Marcus Feld", "I'll bring a risk list, grouped by freeze date, to the review on the third."),
        ("24:10", "Noah Whitaker", "The merged roadmap will be ready this week. Everything is in one view for the first time."),
        ("31:00", "Theo Blake", "One risk from design. If Flowpilot lands in March, we can't also redo onboarding in Q1 with the people we have."),
        ("32:15", "Noah Whitaker", "Could onboarding move to the start of Q2?"),
        ("32:40", "Theo Blake", "It could, but most of our support tickets are first-week questions, so waiting has a cost."),
        ("41:00", ME, "Let me come back to you on onboarding scope by Wednesday the second."),
        ("41:20", "Theo Blake", "Thanks. Even a yes or no on the setup checklist would unblock us."),
        ("52:00", ME, "Good. Thanks, everyone.")]),
    "w1-priya": ("Priya asked Jamie to own the product section of the December board pre-read: three bets, what stops, one number for each. An early outline is preferred to a late draft.", [
        ("0:00", "Priya Raman", "How's the week looking?"),
        ("0:10", ME, "Good. Flowpilot use is up, the migration is on track, and pricing is the one that needs work."),
        ("1:00", "Priya Raman", "Let's do pricing with Ruth. Today I want to talk about the board."),
        ("1:30", "Priya Raman", "I'd like you to own the product section of the pre-read. Three bets, what stops, and one number for each."),
        ("2:15", ME, "Happy to. When do you need it?"),
        ("2:25", "Priya Raman", "A draft by the ninth of December. I'd rather see an outline early than a finished document late."),
        ("6:40", ME, "The part I'm least sure about is what stops. Noah has two candidates."),
        ("7:05", "Priya Raman", "Bring both. I don't need you to have the answer yet, I need you to have a view."),
        ("18:20", ME, "On the Enterprise tier, Sales will ask for thirty percent on multi-year deals."),
        ("18:45", "Priya Raman", "I won't sign anything that takes us under the margin floor. Find something Elena can live with."),
        ("27:00", ME, "Clear. I'll send you the outline early next week.")]),
    "w1-pricing": ("Three packaging options reviewed. The middle option tested well with four of five renewal accounts. The discount ceiling is still open: Finance wants 20%, Sales 30% on multi-year deals. "
                   "Who signs an exception is open too.", [
        ("0:00", ME, "Three options on the table today. Ruth has the costs, Elena has the reactions from five renewal accounts."),
        ("1:10", "Ruth Adeyemi", "All three work at list price. The difference is how far we discount. At thirty percent on multi-year deals, the tier falls below our seventy-five percent floor."),
        ("4:20", "Elena Sorensen", "Four of the five accounts liked the middle option. None of them asked about price first. They asked about audit logs and data residency."),
        ("9:30", "Clara Holloway", "That helps me. The page should lead with control, not with features."),
        ("15:05", "Elena Sorensen", "I still need room on multi-year. If we can't go to thirty, we'll lose at least one of the top twenty."),
        ("16:00", "Ruth Adeyemi", "I can live with twenty as the ceiling, and twenty-five as an exception that I sign off."),
        ("17:10", "Elena Sorensen", "I'd want the regional leads to approve it, not Finance. Otherwise every deal waits."),
        ("18:00", ME, "Let's settle who signs on the third. The number looks close."),
        ("32:00", "Elena Sorensen", "Priya will want to see all three options before we pick one."),
        ("32:20", ME, "Good point. I'll write up all three for Priya."),
        ("41:10", "Ruth Adeyemi", "I'll send you the model on Friday."),
        ("43:00", ME, "Thanks, all.")]),
    "w1-kestrel": ("Kestrel's first three target accounts are confirmed. Owen needs the API rate limits and a roadmap slide before the partner council on 8 December. The margin split is still open.", [
        ("0:00", "Owen Price", "Good to see you both. I have news: the first three target accounts are confirmed."),
        ("0:45", "Elena Sorensen", "Great. Are they all existing Kestrel customers?"),
        ("1:00", "Owen Price", "All three, yes. Two in logistics and one in insurance."),
        ("5:10", ME, "What do you need from product before your council?"),
        ("5:30", "Owen Price", "Two things. A roadmap slide we can show, and the API rate limits for the Enterprise tier."),
        ("11:00", "Owen Price", "The rate limits are the first thing our accounts will ask about."),
        ("11:20", ME, "You'll have both before the council."),
        ("17:40", "Elena Sorensen", "On margin, we're still between twenty and twenty-five percent. I'll confirm the split next week."),
        ("18:30", "Owen Price", "Next week is fine. After the eighth it gets harder for me."),
        ("26:00", ME, "Thanks, Owen. We'll send it all in one email so you don't have to chase.")]),
    "w1-aldermoor": ("Aldermoor's security team is satisfied with encryption and access. The one open point is a SOC 2 bridge letter for the months since September.", [
        ("0:00", "Diego Alvarez", "Thanks for making the time. Sofia, would you like to start with your team's questions?"),
        ("1:00", "Sofia Marchetti", "My team has read your documentation. We have questions on three points: encryption, access and audits."),
        ("6:20", ME, "Customer data is encrypted at rest and in transit, and on the Enterprise tier you can bring your own keys."),
        ("14:30", "Sofia Marchetti", "That answers the first two. On audits, your SOC 2 report ends in September. What covers the time since then?"),
        ("15:10", ME, "We issue a bridge letter for the months since the report."),
        ("30:20", "Sofia Marchetti", "Then the letter is the only thing missing. We can close the review as soon as we have it."),
        ("31:00", ME, "I'll get you the bridge letter by Friday the 4th."),
        ("31:25", "Sofia Marchetti", "Perfect. I'll keep Tuesday's slot to go through the last form."),
        ("40:00", "Diego Alvarez", "I'll send the notes today.")]),
    "w1-leaders": ("Leadership agreed the three bets for the board: Flowpilot, the Enterprise tier and Platform 2.0. Each leader names one thing to stop by 4 December. Larkspur's renewal is about to be signed.", [
        ("0:00", "Priya Raman", "Two topics: the board, and the Enterprise tier. Board first."),
        ("1:40", "Priya Raman", "The three bets are Flowpilot, the Enterprise tier and Platform 2.0. Does anyone disagree?"),
        ("2:30", "Ruth Adeyemi", "I agree with the three. I don't see how we fund all of them without stopping something."),
        ("10:15", "Marcus Feld", "If Platform 2.0 finishes in June, four engineers free up for the second half."),
        ("22:00", "Priya Raman", "The board will ask what we stop, not just what we start."),
        ("22:25", "Priya Raman", "Each of you, name one thing by next Friday. Jamie, you have the pen on the product section."),
        ("23:10", ME, "I'll bring what product stops."),
        ("35:40", "Diego Alvarez", "Larkspur's renewal should be signed tomorrow. Three years, with Flowpilot seats."),
        ("36:30", "Elena Sorensen", "That's the first one where Flowpilot was the reason."),
        ("48:00", "Clara Holloway", "The all-hands is on the tenth. Three slides each, please."),
        ("55:00", "Priya Raman", "Thank you. Same time next week.")]),
    "w1-readout": ("Kai presented interviews with 14 design partners. Eleven asked for workflow suggestions; four of six asked would pay for them. Two EU partners raised data residency. "
                   "Marcus would ship suggestions to design partners first, Noah to everyone.", [
        ("0:00", "Kai Tanaka", "I've spoken to fourteen of the eighteen design partners. I'll go through what they use, what they ask for, and what worries them."),
        ("2:10", "Kai Tanaka", "Eleven of the fourteen asked for workflow suggestions. Nothing else came up that often."),
        ("6:45", "Noah Whitaker", "Would they pay for it, or do they expect it to be included?"),
        ("7:05", "Kai Tanaka", "Some would pay. I asked six directly, and four said yes."),
        ("12:20", "Marcus Feld", "If it's in GA, I need two more weeks of hardening. March still works if we decide on the fourth."),
        ("18:00", ME, "I'll take the add-on price to Ruth before Thursday."),
        ("18:30", "Rafael Costa", "I'll have the cost per seat on Monday. The early runs look well under a euro."),
        ("25:10", "Kai Tanaka", "The other point is data residency. Two partners in the EU raised it, Halcyon and Fernhill. It doesn't block GA, but it would block a wider rollout."),
        ("26:00", "Kai Tanaka", "Can you write to them yourself? It lands better coming from you."),
        ("26:20", ME, "Yes, I'll write to both this coming week."),
        ("41:00", "Marcus Feld", "I'd rather ship suggestions to the design partners first, and to everyone else in 1.1."),
        ("42:10", "Noah Whitaker", "I'd ship it to everyone. It's the reason people open Flowpilot a second time."),
        ("52:30", ME, "Good, that's the decision for Friday. Kai, your summary is the pre-read.")]),
    "w2-standup": ("Six more customers migrated over the weekend, 212 of 252. Nine of the last forty have freeze windows, Halcyon among them. A split cut-over for Halcyon would take about two extra days.", [
        ("0:00", "Marcus Feld", "Morning. The weekend first."),
        ("0:15", "Rafael Costa", "Six more customers moved, all checks green. That's 212 of 252."),
        ("2:30", "Diego Alvarez", "The runbook for Halcyon now covers both options, the full move and the split."),
        ("4:10", "Marcus Feld", "Nine of the last forty have freeze windows, and Halcyon is one of them."),
        ("5:20", ME, "Lena wrote this morning. She's asking for January, or for a split."),
        ("6:00", "Marcus Feld", "The split is about two extra days for us. I'll check it doesn't push anyone else."),
        ("9:40", "Rafael Costa", "If the reporting side moves first, the dispatch move gets simpler."),
        ("15:00", "Marcus Feld", "The risk list comes to Thursday's review. Thanks, all.")]),
}

# ---------------------------------------------------------------- files
FILES = [   # name, owner, when, folder, text
    ("2027 roadmap (merged).pptx", "Noah Whitaker", at("11-27", "15:00"), "Planning/2027",
     "2027 roadmap: one view across product, design and engineering\nQ1: Flowpilot GA (March), Enterprise tier on the price list (January), Platform 2.0 for the last 40 customers\n"
     "Q2: Platform 2.0 complete (June), three certified partners, onboarding rebuilt\nH2: Flowpilot 1.1, EU region for Flowpilot, marketplace\n"
     "To stop: the on-premise installer (4% of customers, 11% of release effort); the old reporting module after Platform 2.0\nDesign capacity Q1: 3 designers, 2 on Flowpilot, 1 on onboarding"),
    ("R&D envelope 2027.xlsx", "Ruth Adeyemi", at("11-25", "17:20"), "Finance/Budget 2027",
     "R&D envelope 2027, first view (Ruth Adeyemi)\nTeam | 2026 | 2027 proposed\nEngineering | 34 people | 36 people\nProduct and design | 11 people | 12 people\n"
     "Cloud and AI services | EUR 1.1M | EUR 1.6M\nTotal | EUR 6.2M | EUR 6.9M\nCondition: the increase is released when the on-premise installer has an end date."),
    ("Enterprise tier: packaging options.docx", "Clara Holloway", at("11-24", "12:30"), "Pricing",
     "Three packaging options for the Enterprise tier\nOption 1: everything in one price, EUR 74 per seat\nOption 2 (tested with five renewal accounts, four positive): EUR 68 per seat with single sign-on, "
     "audit logs, EU data residency and a named success manager; Flowpilot suggestions as an add-on\nOption 3: EUR 59 per seat with paid modules\nLead with control: who did what, where the data is, who can see it."),
    ("Northwind Connect: limits and quotas.docx", "Rafael Costa", at("10-14", "10:10"), "Engineering/API",
     "Northwind Connect: API limits by tier\nTeam: 60 requests a minute\nBusiness: 300 requests a minute\nEnterprise (from January): 1,200 requests a minute, bursts up to 2,000 for one minute, raised on request\n"
     "Webhooks: 50 a second on every tier\nThese are the limits on Platform 2.0. Customers on the old platform keep half of them until they move."),
    ("Halcyon Freight: cut-over runbook v2.docx", "Diego Alvarez", at("11-27", "17:40"), "Customers/Halcyon Freight", RUNBOOK),
    ("Flowpilot launch messaging v1.docx", "Clara Holloway", at("11-26", "16:15"), "Marketing/Flowpilot",
     "Flowpilot launch messaging, first draft\nLine: Describe the work. Flowpilot builds the workflow.\nProof point 1: 64% of beta seats use it every week\n"
     "Proof point 2: 14 of 14 design partners use it to draft their first workflow\nProof point 3: saves two hours per workflow (source needed)"),
    ("December board: pre-read template.docx", "Priya Raman", at("11-26", "18:05"), "Board/December",
     "December board, pre-read template\n1. Where we are (half a page)\n2. The three bets for 2027, one page each: why now, what it costs, one number we report\n3. What we stop\n4. Risks and asks of the board\nTotal: six pages. Send by 14 December."),
    ("SOC 2 bridge letter, October to November.pdf", "Marcus Feld", at("11-27", "13:05"), "Security/Letters",
     "SOC 2 bridge letter\nPeriod: 1 October 2026 to 30 November 2026\nNorthwind Labs confirms that no material change was made to the controls described in its SOC 2 Type II report for the period ending 30 September 2026.\nSigned: Marcus Feld, VP Engineering"),
]
CARDS = {   # what each file is, as SleePO's reading of it (name -> kind, summary, facts, bets)
    "2027 roadmap (merged).pptx": ("deck", "One roadmap for 2027 across product, design and engineering, with two things to stop.",
                                   ["Flowpilot GA in March; the Enterprise tier on the price list in January", "To stop: the on-premise installer (4% of customers, 11% of release effort)"], ["plan-2027", "flowpilot"]),
    "R&D envelope 2027.xlsx": ("budget", "The first view of the R&D budget for 2027: EUR 6.9M, up from EUR 6.2M.",
                               ["Two more engineers, one more in product and design", "The increase is released when the on-premise installer has an end date"], ["plan-2027"]),
    "Enterprise tier: packaging options.docx": ("proposal", "Three ways to package the Enterprise tier; the middle one tested well with four of five accounts.",
                                                ["Option 2: EUR 68 per seat, Flowpilot suggestions as an add-on"], ["enterprise-tier"]),
    "Northwind Connect: limits and quotas.docx": ("reference", "The API limits of each tier on the new platform.",
                                                  ["Enterprise: 1,200 requests a minute, bursts up to 2,000"], ["partners", "platform-2"]),
    "Halcyon Freight: cut-over runbook v2.docx": ("runbook", "How Halcyon moves to the new platform, at once or in two steps.",
                                                  ["Reporting can move any evening in about 90 minutes", "Parallel running is possible for up to 72 hours at no cost"], ["platform-2"]),
    "Flowpilot launch messaging v1.docx": ("draft", "The first draft of how Flowpilot is announced, with three proof points.", ["The time-saved claim has no source yet"], ["flowpilot"]),
    "December board: pre-read template.docx": ("template", "What the December board pre-read contains, in six pages.", ["Send by 14 December"], ["plan-2027"]),
    "SOC 2 bridge letter, October to November.pdf": ("letter", "Covers the two months since the last SOC 2 report.", ["Signed; covers 1 October to 30 November 2026"], ["enterprise-tier"]),
}

# ---------------------------------------------------------------- Jamie's own list, and what Jamie told SleePO
TASKS = [
    dict(title="Decide what ships in Flowpilot GA", initiative="flowpilot", due="2026-12-04", priority="this_week",
         done_when="Scope signed off with Marcus and Kai, and shared with the product leads", why="Engineering starts sprint planning on 7 December.",
         steps=[dict(title="Ask Rafael for the cost per seat on the new model", owner="Rafael Costa", due="2026-11-30", kind="chase", done=True),
                dict(title="Decide: workflow suggestions for everyone, or design partners first", due="2026-12-04", kind="decide", priority="this_week")]),
    dict(title="Enterprise tier ready for the January renewals", initiative="enterprise-tier", due="2026-12-11", priority="this_week",
         done_when="Price list and discount rules agreed by Ruth and Elena", why="The first Q1 renewals open on 4 January.",
         steps=[dict(title="Share the top 20 renewal accounts", owner="Elena Sorensen", due="2026-11-30", kind="chase", done=True),
                dict(title="Agree the discount ceiling and who signs exceptions", due="2026-12-03", kind="decide")]),
    dict(title="Product section of the board pre-read", initiative="plan-2027", due="2026-12-09", priority="this_week",
         done_when="Priya has the three bets, what we stop and one number for each", why="The pre-read goes to the board on 14 December.",
         steps=[dict(title="Merge the team roadmaps into one view", owner="Noah Whitaker", due="2026-11-27", kind="chase", done=True),
                dict(title="Name what product stops in 2027", due="2026-12-04", kind="decide")]),
    dict(title="A cut-over date for each of the last 40 customers", initiative="platform-2", due="2026-12-09",
         done_when="Every remaining customer has a date that fits their freeze window",
         steps=[dict(title="Bring the risk list by freeze date", owner="Marcus Feld", due="2026-12-03", kind="chase")]),
    dict(title="Hire a Principal PM for Flowpilot", area="team", due="2026-12-18", done_when="Offer accepted",
         steps=[dict(title="Read the two finalists' case studies", due="2026-12-01", kind="do"),
                dict(title="Book the reference calls", owner="Noah Whitaker", due="2026-11-27", kind="chase", done=True)]),
]
MEMORIES = [   # text, kind, scope, person, Jamie's own words, where
    ("Keep updates to Priya to three lines, the most important first.", "preference", ["drafts"], "Priya Raman", "keep it to three lines for Priya, most important first", "revising an email to Priya Raman"),
    ("Send Owen one email with everything in it, not several.", "preference", ["drafts"], "Owen Price", "Owen wants one email with everything, don't split it", "Ask SleePO"),
    ("Never put a discount above 20% in writing before Ruth has agreed it.", "preference", ["drafts", "briefs"], "Ruth Adeyemi", "never write a discount above 20% until Ruth has agreed", "revising a reply to Elena Sorensen"),
    ("Diego runs every customer cut-over call.", "fact", ["all"], "Diego Alvarez", "Diego runs all the cut-over calls with customers", "Ask SleePO"),
]
VOICE = """# How Jamie writes

- Purpose in the first line. Short sentences, plain words, British spelling.
- "Hi <first name>," to colleagues and customers; the name alone to Priya.
- One clear ask, with an owner and a date. Two or three bullets when there are several points.
- "Thanks," then "-Jamie".
- Teams and Slack: one or two lines, no greeting.
"""
ABOUT_ME = """# About me

- I run product, design and engineering at Northwind Labs. I report to Priya Raman, the CEO.
- Meetings Monday to Thursday, afternoons only. Fridays are for writing and decisions.
- I decide fast on anything we can undo, and in writing on anything we cannot.
"""
COMPANY = """# Northwind Labs

Northwind Labs makes Northwind Studio, software for designing and running the workflows of a company. About 90 people, 252 customers, offices in London and Berlin.
Products: Northwind Studio (Team and Business tiers, an Enterprise tier from January), Northwind Connect (the API), Flowpilot (the AI assistant, in beta).
"""

OLDER = {   # meetings per week before last week, so the bets show eight weeks of activity (oldest first)
    "flowpilot": ("Flowpilot beta check-in", [3, 4, 4, 5, 6, 5, 7]), "enterprise-tier": ("Packaging review", [1, 2, 2, 3, 3, 4, 5]),
    "platform-2": ("Migration stand-up", [4, 3, 4, 3, 4, 5, 4]), "partners": ("Partner pipeline review", [1, 1, 2, 1, 2, 3, 2]), "plan-2027": ("2027 planning session", [0, 1, 1, 2, 2, 3, 4])}


# ================================================================ into a new database
def iso(d):
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def ago(days=0, hours=0, minutes=0):
    return iso(NOW - timedelta(days=days, hours=hours, minutes=minutes))


DOMAIN = {n: next(d for o, _, d, _ in ORGS if o == org) for n, _, org, *_ in PEOPLE}


def address(name):
    first, last = name.lower().split()
    return f"{first}.{last}@{DOMAIN[name]}"


def who(name):
    return {"name": name, "address": address(name)}


def seconds(clock):
    m, s = clock.split(":")
    return int(m) * 60 + int(s)


def write_files(home, granola):
    """Jamie's own pages and the transcripts, as files: SleePO reads both from folders."""
    ctx = home / "memory" / "context"
    (ctx / "preferences.md").write_text(VOICE)
    (ctx / "me.md").write_text(ABOUT_ME)
    (ctx / "company.md").write_text(COMPANY)
    (home / "org").mkdir(parents=True, exist_ok=True)
    (home / "org" / "pack.json").write_text(json.dumps(ORG, indent=1))
    folder = granola / "transcripts"
    folder.mkdir(parents=True, exist_ok=True)
    for i, (eid, (summary, lines)) in enumerate(SAID.items()):
        ev = next(e for e in EVENTS if e[0] == eid)
        start = at(ev[2], ev[3])
        told = "\n".join(f"- {s.strip()}" for s in summary.split(". ") if s.strip())
        body = "\n\n".join(f"**[{(start + timedelta(seconds=seconds(c))).strftime('%H:%M:%S')}] {n}:** {t}" for c, n, t in lines)
        (folder / f"{ev[2]} {ev[1].replace(':', '').replace('/', '-')} [{note_id(i)[-6:]}].md").write_text(
            f"---\ntitle: \"{ev[1]}\"\ngranola_id: {note_id(i)}\n---\n\n# {ev[1]}\n\n## AI Summary\n\n{told}\n\n## Transcript\n\n{body}\n")


def note_id(i):
    return f"not_nwlabs{i:06d}"


def fill(con):
    """Everything above, into a new database, through the app's own functions wherever it has one. Returns the ids by name."""
    from assist import chatsync, db, mailsync, profile, tasks
    profile.save(con, **PROFILE)
    for key, value in (("onboarding_done", "1"), ("tasks_cutover_at", ago(days=27)), ("followed_channels", json.dumps(["#product-council"]))):
        db.set_setting(con, key, value)
    profile.reload()

    org, person, bet = {}, {}, {}
    for name, kind, domain, relation in ORGS:
        org[name] = con.execute("INSERT INTO orgs (name, kind, source, updated_at, relation, website) VALUES (?,?,?,?,?,?)",
                                (name, kind, "manual", ago(), relation, f"https://www.{domain}")).lastrowid
        con.execute("INSERT INTO org_domains (domain, org_id, source) VALUES (?,?,?)", (domain, org[name], "manual"))
    for name, title, company, _, department, place in PEOPLE:
        inside = company == ORG["name"]
        person[name] = con.execute(
            "INSERT INTO people (name, role, org_id, relationship, is_me, title, department, location, active, updated_at, affiliation) VALUES (?,?,?,?,?,?,?,?,1,?,?)",
            (name, title, org[company], "colleague" if inside else "partner" if company == "Kestrel Systems" else "customer", int(name == ME), title, department, place, ago(),
             "employee" if inside else "partner" if company == "Kestrel Systems" else "customer")).lastrowid
        for alias in (name.lower(), address(name)):
            con.execute("INSERT OR IGNORE INTO people_aliases (alias, person_id) VALUES (?,?)", (alias, person[name]))
    for name, _, _, manager, _, _ in PEOPLE:
        if manager:
            con.execute("UPDATE people SET manager_id=? WHERE id=?", (person[manager], person[name]))
    for b in BETS:
        bet[b["slug"]] = i = con.execute(
            "INSERT INTO initiatives (slug, name, weight, goal, owner, v2mom, key_people, themes, match_regex, status, updated_at, active, profile_md) VALUES (?,?,?,?,?,?,?,?,?,?,?,1,?)",
            (b["slug"], b["name"], b["weight"], b["goal"], b["owner"], b["plan"], json.dumps(b["key_people"]), json.dumps(b["themes"]), b["regex"], b["health"], ago(days=4),
             f"# {b['name']}\n\n{b['about']}\n")).lastrowid
        con.execute("INSERT INTO initiative_updates (initiative_id, health, status_line, progress, blockers, next, sources, drafted_by, drafted_at, approved_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (i, b["was"][0], b["was"][1], "", "", "", "[]", "sleepo", ago(days=4), ago(days=4)))
    con.commit()
    profile.reload()

    def link(kind, ref, slug, how="claude", sure=0.85):
        con.execute("INSERT OR IGNORE INTO mentions (ref_type, ref_id, entity_type, entity_id, confidence, source, reason, updated_at) VALUES (?,?,?,?,?,?,?,?)",
                    (kind, ref, "initiative", bet[slug], sure, how, "on this bet", ago()))

    import re
    match = {b["slug"]: re.compile(b["regex"]) for b in BETS}

    def on_bets(kind, ref, text):
        for slug, rx in match.items():
            if rx.search(text):
                link(kind, ref, slug)

    mail, chat, event, meeting, doc = {}, {}, {}, {}, {}
    thread = {c: str(4101 + n) for n, c in enumerate(dict.fromkeys([m[8] for m in MAIL] + [m[0] for m in NEWSLETTERS]))}   # numbers, as Apple Mail gives its conversations
    for gid, folder, frm, to, cc, subject, when, body, conv, read, files in MAIL:
        mail[gid] = mailsync.store_record(con, {
            "graph_id": gid, "folder": folder, "subject": subject, "from": who(frm), "to": [who(x) for x in to], "cc": [who(x) for x in cc], "received_at": iso(when),
            "sent_at": iso(when), "conversation_id": thread[conv], "internet_message_id": f"<{gid}@{D}>", "web_link": None, "importance": "normal", "is_read": bool(read), "body_text": body,
            "attachments": [{"id": f"{gid}-{k}", "name": n, "content_type": t, "size": s, "is_inline": False, "text": x} for k, (n, t, s, x) in enumerate(files)]})
        on_bets("item", mail[gid], subject + " " + body)
    for gid, name, addr, subject, when, body in NEWSLETTERS:
        mail[gid] = mailsync.store_record(con, {
            "graph_id": gid, "folder": "inbox", "subject": subject, "from": {"name": name, "address": addr}, "to": [who(ME)], "cc": [], "received_at": iso(when), "sent_at": iso(when),
            "conversation_id": thread[gid], "internet_message_id": f"<{gid}@{addr.split('@')[1]}>", "web_link": None, "importance": "normal", "is_read": False, "body_text": body, "attachments": []})
    for k, (app, cid, name, kind, author, when, text) in enumerate(CHAT):
        i = chatsync.store_record(con, {"source_id": app, "external_id": f"c-{k:03d}", "conversation_id": cid, "conversation_name": name, "conversation_kind": kind,
                                        "ts": iso(when), "author": author, "body_text": text})
        chat[f"{author} {when.strftime('%m-%d %H:%M')}"] = i
        on_bets("item", i, name + " " + text)

    for eid, subject, day, start, end, people, organiser, place, agenda in EVENTS:
        s, e = at(day, start), at(day, end)
        event[eid], _ = db.upsert_item(con, "calendar", eid, "event", iso(s), subject=subject, text=agenda or None, thread=place, from_name=organiser, payload={
            "id": eid, "subject": subject, "start": iso(s), "end": iso(e), "attendees": [address(a) for a in people], "organizer": address(organiser), "isOrganizer": organiser == ME,
            "showAs": "busy", "response": "organizer" if organiser == ME else "accepted", "location": place, "summary": agenda,
            "join_url": f"https://teams.microsoft.com/l/meetup-join/{eid}" if place else ""})
        if eid in EVENT_BET:
            link("item", event[eid], EVENT_BET[eid])
    for i, (eid, (summary, lines)) in enumerate(SAID.items()):
        _, subject, day, start, end, people, organiser, _, _ = next(e for e in EVENTS if e[0] == eid)
        s, e = at(day, start), at(day, end)
        note, _ = db.upsert_item(con, "granola", note_id(i), "note", iso(s), subject=subject, text=summary, payload={"title": subject, "summary": summary})
        meeting[eid] = m = con.execute(
            "INSERT INTO meetings (note_item_id, event_item_id, title, starts_at, ends_at, attendees, organizer, segments, digest_md, status, match_quality) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (note, event[eid], subject, iso(s), iso(e), json.dumps([ME] + people), organiser, len(lines), "## Summary\n\n" + summary, "digested", "exact")).lastrowid
        for a in people:
            con.execute("INSERT INTO meeting_people (meeting_id, key, person_id, name, email, confidence, sources, status, decided_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (m, f"person:{person[a]}", person[a], a, address(a), 1.0, json.dumps(["event", "speaker"]), "confirmed", ago(), ago()))
        if eid in EVENT_BET:
            link("meeting", m, EVENT_BET[eid])
            link("item", note, EVENT_BET[eid])

    rnd, monday = random.Random(7), datetime(2026, 11, 23, tzinfo=timezone.utc)
    for slug, (title, weeks) in OLDER.items():
        for w, count in enumerate(weeks):
            for k in range(count):
                s = monday - timedelta(days=7 * (len(weeks) - w)) + timedelta(days=rnd.randint(0, 3), hours=12 + rnd.randint(0, 4))
                i, _ = db.upsert_item(con, "calendar", f"old-{slug}-{w}-{k}", "event", iso(s), subject=title, thread="", from_name=ME, payload={
                    "id": f"old-{slug}-{w}-{k}", "subject": title, "start": iso(s), "end": iso(s + timedelta(minutes=30)), "attendees": [], "organizer": address(ME), "isOrganizer": True,
                    "showAs": "busy", "response": "organizer", "location": ""})
                link("item", i, slug)

    for k, (name, owner, when, folder, text) in enumerate(FILES):
        i, _ = db.upsert_item(con, "sharepoint", f"sp-{k:03d}", "doc", iso(when), subject=name, thread=folder, text=text, from_name=owner, from_address=address(owner),
                              url=f"https://northwind.sharepoint.example/{folder.replace(' ', '%20')}/{name.replace(' ', '%20')}")
        doc[name] = i
        kind, summary, facts, bets = CARDS[name]
        con.execute("INSERT INTO doc_cards (doc_id, title, kind, summary, facts, decisions, people, orgs, initiatives, doc_date, file_date, version_key, is_current, versions, sensitivity, text_hash, created_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,1,1,'normal',?,?)",
                    (f"sp-{i}", name, kind, summary, json.dumps(facts), "[]", json.dumps([owner]), "[]", json.dumps([{"slug": s, "c": 0.9, "why": "about this bet"} for s in bets]),
                     iso(when)[:10], iso(when)[:10], name.lower(), db.fingerprint(text), ago(hours=3)))
        for s in bets:
            link("item", i, s)
    con.commit()

    task = {}
    for spec in TASKS:
        spec = dict(spec)
        steps, slug = spec.pop("steps"), spec.get("initiative")
        t = tasks.create(con, {**spec, "initiative": bet.get(slug) if slug else None, "guess_initiative": False}, status="open", origin="sam")
        task[spec["title"]] = t
        for st in steps:
            st = dict(st)
            done = st.pop("done", False)
            sid = tasks.create(con, st, status="open", origin="sam", parent_id=t)
            if done:
                con.execute("UPDATE tasks SET status='done', closed_at=?, closed_by='sam' WHERE id=?", (ago(hours=2), sid))
        con.execute("UPDATE tasks SET created_at=?, accepted_at=?, updated_at=? WHERE id=? OR parent_id=?", (ago(days=6), ago(days=6), ago(hours=2), t, t))

    from assist import remember
    remember.ensure_schema(con)
    for text, kind, scope, about, quote, where in MEMORIES:
        con.execute("INSERT INTO memories (text, kind, scope, people_json, quote, source, source_ref, source_label, status, created_at, updated_at, confirmed_at) VALUES (?,?,?,?,?,?,?,?,'active',?,?,?)",
                    (text, kind, json.dumps(scope), json.dumps([person[about]] if about else []), quote, "chat" if where == "Ask SleePO" else "revise", "", where, ago(days=8), ago(days=8), ago(days=8)))

    for source, first, n in (("outlook.inbox", "09:58", 4), ("outlook.sent", "09:58", 1), ("calendar", "09:58", 0), ("granola", "09:31", 1), ("teams", "09:55", 6), ("slack", "09:55", 3), ("sharepoint", "07:16", 2)):
        h, m = map(int, first.split(":"))
        end = NOW.replace(hour=h, minute=m)
        con.execute("INSERT INTO pulls (source_id, window_from, window_to, available, pulled, noise, complete, agent, started_at, finished_at) VALUES (?,?,?,?,?,0,1,?,?,?)",
                    (source, iso(end - timedelta(hours=1)), iso(end), n, n, "assist", iso(end - timedelta(seconds=20)), iso(end)))
        con.execute("UPDATE sources SET last_pull_at=?, health='ok' WHERE id=?", (iso(end), source))
        con.execute("UPDATE items SET pull_id=(SELECT MAX(id) FROM pulls WHERE source_id=?) WHERE source_id=?", (source, source))   # a source's page lists what its pulls brought
    con.commit()
    return {"org": org, "person": person, "bet": bet, "mail": mail, "chat": chat, "event": event, "meeting": meeting, "doc": doc, "task": task}
