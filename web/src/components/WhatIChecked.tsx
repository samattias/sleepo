// What a draft rests on (Sam, 24 Dec 2026: "I need the AI models to do more work or more research so I steer them ... because
// they've missed something or they haven't found the right context"). A draft is now written, checked and put right before it is
// shown (assist/research.py): SleePO looks things up in his mail, messages, meetings and files on the way. Under the draft card,
// the decision only he can take comes first, as a question: the line the draft takes and the others he might prefer, and one
// click rewrites it that way (his own replies, 24 Dec 2026: the facts were right, but in half of them he had taken another line
// than the draft). Then one quiet line on what was checked; opened, it lists each fact with its source (the email, the meeting
// at the moment it was said, the file) and what was not found, with a message to whoever would know. LookingUp is the line
// while it is at work.
// Used by the Inbox composer (views/inbox/composer.tsx) and Drafts (views/inbox/drafts.tsx).
import { useState } from 'react'
import { BookOpen, CalendarDays, Check, ChevronDown, CircleDot, CornerDownRight, FileText, Mail, Map as MapIcon, MessageSquare, RefreshCw, Search, Target, User, type LucideIcon } from 'lucide-react'
import type { DraftFound, FoundFact, LookedUp } from '@/lib/api'
import { day } from '@/lib/time'
import { cn } from '@/lib/util'
import { DocChip } from '@/components/DocChip'

const ICON: Record<string, LucideIcon> = { email: Mail, chat: MessageSquare, meeting: CalendarDays, transcript: CalendarDays, event: CalendarDays, document: FileText, attachment: FileText,
  library: BookOpen, roadmap: MapIcon, initiative: Target, person: User, commitment: CircleDot }
const chip = 'inline-flex max-w-[20rem] items-center gap-1 rounded-full border border-line bg-panel px-2 py-px align-baseline text-[12px] font-medium text-ink no-underline hover:border-ink hover:bg-accent hover:text-onaccent'

// where a fact comes from: opens the email, the meeting at that moment, the message or the page in SleePO; a file by its chip
function Source({ f }: { f: FoundFact }) {
  const when = f.ts ? day(f.ts) : ''
  const tip = [f.quote ? `“${f.quote}”` : '', f.title, f.who, when].filter(Boolean).join('\n')
  if (f.url.startsWith('doc:')) return <span title={tip}><DocChip id={f.url.slice(4)}>{f.title}</DocChip></span>
  const Icon = ICON[f.kind] ?? CircleDot
  const said = f.kind === 'meeting' && f.at   // a meeting: who said it and when, at that second
  const inner = <><Icon size={11} className="shrink-0" aria-hidden /><span className="truncate">{said ? `${f.who.split(' ')[0]}, ${when} at ${f.at}` : f.title}</span>
    {!said && when && <span className="shrink-0 text-ink3">{when}</span>}</>
  if (!f.url) return <span title={tip} className={cn(chip, 'hover:border-line hover:bg-panel hover:text-ink')}>{inner}</span>
  const out = /^https?:/.test(f.url)
  return <a href={out ? f.url : `#${f.url}`} title={tip} className={chip} {...(out ? { target: '_blank', rel: 'noopener' } : {})}>{inner}</a>
}

// the question to Ask SleePO for something nobody has written down: a message to the person who would know
export const askForIt = (who: string, what: string) =>
  `I need one thing before I answer this: ${what}. Write a short message to ${who} asking for it, in Teams if they are a colleague, else by email, with one line on why I ask.`

export function WhatIChecked({ found, busy, onStance, onAsk, className }: { found?: DraftFound | null; busy?: boolean; onStance?: (ask: string) => void
  onAsk?: (who: string, what: string) => void; className?: string }) {
  const [open, setOpen] = useState(false)
  const facts = found?.checked ?? [], gaps = found?.unknown ?? [], others = onStance ? found?.others ?? [] : []
  const choose = !!found?.stance && others.length > 0
  if (!found || (!facts.length && !gaps.length && !choose)) return null
  const said = [facts.length ? `${facts.length} fact${facts.length > 1 ? 's' : ''} checked` : '', gaps.length ? `${gaps.length} not found` : ''].filter(Boolean).join(' · ')
  return (
    <section aria-label="What this draft rests on" className={cn('divide-y divide-line2 rounded-xl border border-line bg-panel', className)}>
      {/* the decision in it: the line the draft takes, and the others he might prefer; a click rewrites the draft (Undo brings it back) */}
      {choose && <div className="px-3 py-2.5">
        <h4 className="text-[13px] font-semibold text-ink">{found.call || 'This draft takes one line. Take another?'}</h4>
        <ul className="mt-1 text-[13px] leading-snug">
          <li className="flex items-baseline gap-2 py-1 text-ink"><Check size={13} aria-hidden className="shrink-0 translate-y-0.5" /><span>{found.stance}<span className="text-ink3"> · this draft</span></span></li>
          {others.map((o) => (
            <li key={o}><button disabled={busy} onClick={() => onStance!(o)} title="Rewrite the draft this way. Undo brings this one back."
              className="group flex w-full items-baseline gap-2 rounded-md py-1 text-left text-ink2 hover:text-ink disabled:opacity-50">
              <CornerDownRight size={13} aria-hidden className="shrink-0 translate-y-0.5 text-ink3 group-hover:text-ink" />
              <span className="underline decoration-transparent decoration-2 underline-offset-2 group-hover:decoration-accent">{o}</span></button></li>))}
        </ul>
      </div>}
      {said && <button onClick={() => setOpen(!open)} aria-expanded={open} className="flex w-full items-center gap-2 px-3 py-2 text-left text-[12.5px]">
        <Search size={13} aria-hidden className="shrink-0 text-ink3" />
        <span className="shrink-0 font-medium text-ink">{said}</span>
        <span className="min-w-0 flex-1 truncate text-ink3">{gaps[0] ? `Not found: ${gaps[0].what}` : choose ? '' : found.stance}</span>
        <ChevronDown size={13} aria-hidden className={cn('shrink-0 text-ink3 transition-transform', open && 'rotate-180')} />
      </button>}
      {said && open && <div className="space-y-3 px-3 pb-3 pt-2.5">
        {facts.length > 0 && <ul className="space-y-2">{facts.map((f, i) => (
          <li key={i} className="text-[13px] leading-snug text-ink">
            {f.point}{f.sure !== 'confirmed' && <span className={cn('ml-1.5 text-[12px]', f.sure === 'unverified' ? 'text-hot' : 'text-ink3')}>{f.sure}</span>}
            <div className="mt-0.5"><Source f={f} /></div>
          </li>))}</ul>}
        {gaps.length > 0 && <div>
          <h4 className="text-[12.5px] font-semibold text-ink">Looked for and not found</h4>
          <ul className="mt-1 space-y-1">{gaps.map((g, i) => (
            <li key={i} className="text-[13px] leading-snug text-ink2">{g.what}{g.who && (onAsk
              ? <> · <button onClick={() => onAsk(g.who, g.what)} title="Ask SleePO writes the message; you send it" className="font-medium text-ink underline decoration-accent decoration-2 underline-offset-2">Ask {g.who}</button></>
              : <span className="text-ink3"> · {g.who} would know</span>)}</li>))}</ul>
        </div>}
      </div>}
    </section>
  )
}

// while a draft is written: what SleePO is looking at now, and how much it has looked at
export function LookingUp({ looked, className }: { looked?: LookedUp[] | null; className?: string }) {
  const n = looked?.length ?? 0
  if (!n) return null
  return (
    <div role="status" className={cn('flex items-center gap-2 text-[12.5px] text-ink2', className)}>
      <RefreshCw size={13} aria-hidden className="shrink-0 animate-spin text-ink3 motion-reduce:animate-none" />
      <span className="min-w-0 flex-1 truncate">{looked![n - 1].text}</span>
      <span className="shrink-0 text-ink3">{n} looked up</span>
    </div>
  )
}
