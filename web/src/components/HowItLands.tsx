// How a draft lands (assist/audience_check.py; DESIGN-DYNAMICS.md phase 3; Sam, 17 Dec 2026): under a draft, at most three notes
// on how it reads to everyone on it (a correction in front of someone's manager, another team committed without its say, a
// person with a stake left out, a hard message in a group thread, a cultural miss, thanks owed). The server checks in code
// first and runs nothing when there is nothing to check; the check runs again by itself when the text changed a lot (a new
// draft, a revision), and on request after smaller edits. It waits while something is still to fill in ([FILL: …]): the questions
// for that come first, and the check reads the finished text once (24 Dec 2026: one of its three notes was about the blank). Fix it revises the draft with the note's fix (onFix). For the user
// only; nothing is changed or sent by itself.
import { useEffect, useRef, useState } from 'react'
import { Check, Lock, RefreshCw, Users, X } from 'lucide-react'
import { api, type LandingNote } from '@/lib/api'
import { cn, editRatio } from '@/lib/util'

const KIND: Record<LandingNote['kind'], string> = { audience: 'Who reads it', commitment: 'Commits someone', left_out: 'Left out', channel: 'Channel',
  culture: 'Culture', acknowledge: 'Not acknowledged', tone: 'Tone' }

export function HowItLands({ text, subject, itemId, mode, add, to, cc, channel = 'email', onFix, className }: {
  text: string; subject?: string; itemId?: number; mode?: string; add?: string[]; to?: string[]; cc?: string[]; channel?: 'email' | 'teams' | 'slack'
  onFix?: (instruction: string) => void; className?: string
}) {
  const [notes, setNotes] = useState<LandingNote[] | null>(null)
  const [running, setRunning] = useState(false)
  const [checked, setChecked] = useState('')            // the text last checked
  const [hidden, setHidden] = useState<number[]>([])
  const [err, setErr] = useState('')
  const seq = useRef(0)
  const who = `${itemId ?? ''}|${mode ?? ''}|${(add ?? []).join(',')}|${(to ?? []).join(',')}|${(cc ?? []).join(',')}`
  const lastWho = useRef(who)

  const check = (force = false) => {
    const mine = ++seq.current
    const t = text
    setRunning(true); setErr(''); setHidden([])
    api.landing({ text: t, subject, item_id: itemId, mode, add, to, cc, channel, force }).then(async (r) => {
      if (mine !== seq.current) return
      setChecked(t)
      if (!r.job) { setNotes(force ? [] : null); setRunning(false); return }
      for (let i = 0; i < 90; i++) {
        await new Promise((ok) => setTimeout(ok, 1500))
        if (mine !== seq.current) return
        const j = await api.landingJob(r.job)
        if (!j.running) { if (j.ok) setNotes(j.landing ?? []); else setErr(j.error || 'The check stopped. Try again.'); setRunning(false); return }
      }
      setRunning(false); setErr('The check took too long. Try again.')
    }).catch((e) => { if (mine === seq.current) { setRunning(false); setErr(String(e.message ?? e)) } })
  }

  // by itself: a first draft, a new one or a revision (the text changed by more than 15%), or new recipients; after a pause
  useEffect(() => {
    if (!text.trim() || /\[FILL\b/i.test(text)) return
    const big = !checked || editRatio(checked, text) > 0.15 || lastWho.current !== who
    if (!big) return
    const t = setTimeout(() => { lastWho.current = who; check() }, 2500)
    return () => clearTimeout(t)
  }, [text, who])   // eslint-disable-line react-hooks/exhaustive-deps

  const edited = !!checked && checked !== text && !running
  const shown = (notes ?? []).map((n, i) => ({ n, i })).filter(({ i }) => !hidden.includes(i))
  if (!running && notes === null && !err) return null
  return (
    <div className={cn('rounded-xl border border-line bg-panel px-3 py-2', className)} aria-live="polite">
      <div className="flex items-center gap-2 text-[12.5px]">
        <Users size={13} aria-hidden className="text-ink3" />
        <span className="font-medium text-ink">How it lands</span>
        <span className="inline-flex items-center gap-1 text-ink3"><Lock size={10} aria-hidden />for you</span>
        {running ? <span className="ml-auto inline-flex items-center gap-1.5 text-ink3"><RefreshCw size={12} className="animate-spin motion-reduce:animate-none" aria-hidden />Reading it as everyone on it will</span>
          : edited ? <button onClick={() => check(true)} className="ml-auto text-ink2 underline decoration-accent decoration-2 underline-offset-2 hover:text-ink">Check again</button> : null}
      </div>
      {err && <p className="mt-1 text-[12.5px] text-hot">{err}</p>}
      {!running && notes && shown.length === 0 && !err && <p className="mt-1 inline-flex items-center gap-1.5 text-[12.5px] text-ink3"><Check size={12} aria-hidden />Nothing to flag for the people on it.</p>}
      {shown.length > 0 && <ul className="mt-1.5 space-y-2">{shown.map(({ n, i }) => (
        <li key={i} className="flex items-start gap-2 text-[13px] leading-snug">
          <span className="mt-px shrink-0 rounded-full border border-line px-2 py-px text-[12px] font-medium text-ink2">{KIND[n.kind] ?? n.kind}</span>
          <div className="min-w-0 flex-1">
            <p className="text-ink">{n.note}</p>
            {n.fix && <p className="mt-0.5 text-[12.5px] text-ink2">{n.fix}
              {onFix && <button onClick={() => onFix(n.fix)} className="ml-2 font-medium text-ink underline decoration-accent decoration-2 underline-offset-2">Fix it</button>}</p>}
          </div>
          <button onClick={() => setHidden((h) => [...h, i])} aria-label="Dismiss this note" title="Dismiss" className="grid size-5 shrink-0 place-items-center rounded-full text-ink3 hover:bg-panel2 hover:text-ink"><X size={12} aria-hidden /></button>
        </li>))}</ul>}
    </div>
  )
}
