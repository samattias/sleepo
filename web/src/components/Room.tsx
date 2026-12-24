// Reading the room (assist/dynamics.py, assist/positions.py; DESIGN-DYNAMICS.md; Sam, 17 Dec 2026: "how can we make SleePO more
// emotionally intelligent by understanding the company dynamics, politics?"). Where people stand on a bet or a topic: each
// person's latest position in their own words (the quote is checked against the source, a meeting at the moment or their
// message), how it moved, and for a bet whether the user has talked to them about it lately. On a person's page, where they
// stand on the bets and how things have gone (counts with their window). Behaviour, never feelings; private to the user.
// A position can be ticked right or crossed wrong; a cross is final and it is never shown again.
import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowUpRight, Check, ChevronDown, ChevronRight, Lock, X } from 'lucide-react'
import { api, type Escalation, type Position, type Room, type RoomPerson, type Stance } from '@/lib/api'
import { day } from '@/lib/time'
import { cn } from '@/lib/util'
import { Avatar } from '@/components/ui'
import { PersonLink } from '@/components/PersonLink'

const STANCE: Record<Stance, { label: string; cls: string }> = {
  supports: { label: 'Supports', cls: 'bg-accent text-onaccent border-accent' },
  proposes: { label: 'Proposes', cls: 'border-ink text-ink' },
  asks: { label: 'Asks', cls: 'border-line text-ink2' },
  concerned: { label: 'Concerned', cls: 'border-hot/60 text-ink' },
  opposes: { label: 'Opposes', cls: 'border-hot text-hot' },
}

export function StanceTag({ s, className }: { s: Stance; className?: string }) {
  const t = STANCE[s] ?? STANCE.asks
  return <span className={cn('inline-flex shrink-0 items-center rounded-full border px-2 py-px text-[12px] font-medium', t.cls, className)}>{t.label}</span>
}

// one position: what they said, the subject when it is not the page's own, how it moved, and (opened) their words and the source
function PositionLine({ p, showSubject, onVerdict }: { p: Position; showSubject: boolean; onVerdict: (v: 'right' | 'wrong') => void }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="text-[13px] leading-snug">
      <button onClick={() => setOpen(!open)} aria-expanded={open} className="flex w-full items-start gap-1.5 text-left">
        <StanceTag s={p.stance} className="mt-px" />
        <span className="min-w-0 flex-1">
          {showSubject && <span className="font-medium">{p.subject}: </span>}{showSubject ? p.summary : p.summary.charAt(0).toUpperCase() + p.summary.slice(1)}
          <span className="text-ink3"> · {day(p.at)}</span>
          {p.moved && <span className="text-ink3"> · was {STANCE[p.moved.from]?.label.toLowerCase() ?? p.moved.from} on {day(p.moved.at)}</span>}
        </span>
        {open ? <ChevronDown size={13} className="mt-0.5 shrink-0 text-ink3" aria-hidden /> : <ChevronRight size={13} className="mt-0.5 shrink-0 text-ink3" aria-hidden />}
      </button>
      {open && <div className="ml-1 mt-1.5 border-l-2 border-line pl-3">
        <p className="text-[13px] text-ink2">“{p.quote}”</p>
        <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-ink3">
          <a href={p.href} className="font-normal text-ink2 no-underline hover:underline">{p.source}</a>
          <span title={p.label === 'likely' ? 'From a transcript: Granola can name the wrong speaker' : 'Written by them'}>{p.label}</span>
          {p.verdict === 'right' ? <span className="inline-flex items-center gap-1 text-ink2"><Check size={12} aria-hidden />you said this is right</span> : <>
            <button onClick={() => onVerdict('right')} className="inline-flex items-center gap-1 hover:text-ink" title="This is right"><Check size={12} aria-hidden />Right</button>
            <button onClick={() => onVerdict('wrong')} className="inline-flex items-center gap-1 hover:text-hot" title="Wrong: not what they meant, or not them. It is not shown again"><X size={12} aria-hidden />Wrong</button>
          </>}
        </div>
        {(p.history ?? []).length > 0 && <ul className="mt-1.5 space-y-1 text-[12px] text-ink3">{p.history!.map((h) => (
          <li key={h.id}>{day(h.at)}: {STANCE[h.stance]?.label.toLowerCase()} · {h.summary}</li>))}</ul>}
      </div>}
    </div>
  )
}

function usePositionVerdict(keys: unknown[][]) {
  const qc = useQueryClient()
  return useMutation({ mutationFn: ({ id, v }: { id: number; v: 'right' | 'wrong' }) => api.positionVerdict(id, v),
    onSettled: () => keys.forEach((k) => qc.invalidateQueries({ queryKey: k })) })
}

function PersonRow({ r, ownSubject, bet, onVerdict }: { r: RoomPerson; ownSubject: string; bet: boolean; onVerdict: (id: number, v: 'right' | 'wrong') => void }) {
  const people = useQuery({ queryKey: ['people'], queryFn: api.people, staleTime: 300_000 })
  const avatar = people.data?.find((p) => String(p.id) === String(r.id) || String(p.id) === `p-${r.id}`)?.avatar ?? ''
  return (
    <li className="flex gap-3 border-b border-line2 px-3 py-2.5 last:border-b-0">
      <PersonLink id={r.id} photo><Avatar p={{ name: r.name, avatar }} size={28} /></PersonLink>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-baseline gap-x-2">
          <PersonLink id={r.id} className="text-[13.5px] font-semibold">{r.name}</PersonLink>
          <span className="text-[12px] text-ink3">{r.label}</span>
        </div>
        {r.positions.length > 0 ? <div className="mt-1 space-y-1.5">{r.positions.slice(0, 2).map((p) => (
          <PositionLine key={p.id} p={p} showSubject={p.subject !== ownSubject} onVerdict={(v) => onVerdict(p.id, v)} />))}</div>
          : <p className="mt-0.5 text-[12.5px] text-ink3">No position recorded · {r.why}</p>}
        {bet && <p className={cn('mt-1 text-[12px]', r.last ? 'text-ink3' : 'font-medium text-hot')}>
          {r.last ? `You last talked about it ${day(r.last.ts)} · ${r.last.how}` : 'No direct exchange with you about it in 30 days'}</p>}
      </div>
    </li>
  )
}

// The bet's or topic's page: where the people with a stake stand. A row for each who said something, or whom the user has not
// talked to about the bet lately; the others in one line (24 Dec 2026: a topic's page had five rows of "No position recorded").
// Null while there is nothing to say.
export function WhereTheyStand({ kind, slug, id, subject }: { kind: 'initiative' | 'topic'; slug?: string; id?: number; subject: string }) {
  const key = kind === 'initiative' ? ['room', 'initiative', slug] : ['room', 'topic', id]
  const q = useQuery({ queryKey: key, queryFn: () => (kind === 'initiative' ? api.roomInitiative(slug!) : api.roomTopic(id!)), staleTime: 60_000,
    enabled: kind === 'initiative' ? !!slug : !!id })
  const verdict = usePositionVerdict([key])
  const [all, setAll] = useState(false)
  const d: Room | undefined = q.data
  if (!d || d.private) return null
  const telling = d.people.filter((p) => p.positions.length || (kind === 'initiative' && !p.last))
  const quiet = d.people.filter((p) => !telling.includes(p))
  if (!telling.length) return null
  const stated = d.people.filter((p) => p.positions.length).length
  const unconsulted = kind === 'initiative' ? d.people.filter((p) => !p.last).length : 0
  const shown = all ? telling : telling.slice(0, 5)
  return (
    <section className="mb-5">
      <h2 className="mb-2 flex flex-wrap items-baseline gap-x-2 text-[15px] font-semibold">Where people stand
        <span className="inline-flex items-center gap-1 text-[12.5px] font-normal text-ink3"><Lock size={11} aria-hidden />
          {stated ? `${stated} with a position, from what they said` : 'no positions recorded yet'}
          {unconsulted ? ` · ${unconsulted} not talked to about it lately` : ''} · private to you</span>
      </h2>
      <ul className="border border-line bg-panel">{shown.map((r) => (
        <PersonRow key={r.id} r={r} ownSubject={subject} bet={kind === 'initiative'} onVerdict={(pid, v) => verdict.mutate({ id: pid, v })} />))}</ul>
      {telling.length > 5 && <button onClick={() => setAll(!all)} className="mr-3 mt-1.5 text-[12.5px] text-ink2 hover:text-ink">
        {all ? 'Show fewer' : `${telling.length - 5} more`}</button>}
      {quiet.length > 0 && <p className="mt-1.5 text-[12.5px] text-ink3">No position recorded from {quiet.map((p, i) => (
        <span key={p.id}>{i > 0 && (i === quiet.length - 1 ? ' and ' : ', ')}<PersonLink id={p.id}>{p.name}</PersonLink></span>))}.</p>}
    </section>
  )
}

// A person's page: where they stand on the bets and topics, and how things have gone (counts with their window). Private.
export function PersonRoomBlock({ id, first }: { id: number; first: string }) {
  const key = ['room', 'person', id]
  const q = useQuery({ queryKey: key, queryFn: () => api.roomPerson(id), staleTime: 60_000, enabled: id > 0 })
  const verdict = usePositionVerdict([key])
  const d = q.data
  if (!d) return null
  const lines = [d.record.line, d.replies.line, d.talk.line].filter(Boolean)
  if (!d.positions.length && !lines.length) return null
  return (
    <section className="mb-8">
      <div className="mb-2 flex items-baseline gap-2"><h2 className="text-[15px] font-semibold">Where {first} stands</h2>
        <span className="inline-flex items-center gap-1 text-[12.5px] text-ink3"><Lock size={11} aria-hidden />private to you</span></div>
      {d.positions.length > 0 && <div className="space-y-2 border border-line bg-panel px-3 py-2.5">{d.positions.slice(0, 6).map((p) => (
        <PositionLine key={p.id} p={p} showSubject onVerdict={(v) => verdict.mutate({ id: p.id, v })} />))}</div>}
      {lines.length > 0 && <ul className="mt-2 space-y-0.5 text-[12.5px] text-ink2">{lines.map((l) => <li key={l}>{l}</li>)}</ul>}
    </section>
  )
}

// Threads that escalated (assist/dynamics.py escalations): someone other than the user added the user's manager, another
// participant's manager or three or more colleagues. One query for every row; a row shows a small hot tag with why on hover.
export function useEscalation(itemId: number): Escalation | undefined {
  const q = useQuery({ queryKey: ['escalations'], queryFn: api.escalations, staleTime: 120_000,
    select: (d) => { const m = new Map<number, Escalation>(); for (const e of d.escalations) { m.set(e.item_id, e); m.set(e.thread_item_id, e) } return m } })
  return q.data?.get(itemId)
}

export function EscalationTag({ e, long = false }: { e: Escalation; long?: boolean }) {
  return <span title={`${e.line} (${day(e.ts)})`} className="inline-flex shrink-0 items-center gap-0.5 rounded-full border border-hot/40 px-1.5 text-[12px] font-medium leading-[18px] text-hot">
    <ArrowUpRight size={11} aria-hidden />{long ? `Escalated · ${e.line}` : 'Escalated'}</span>
}
