// The next best action on an initiative or a top-of-mind topic (Sam, 30 Nov 2026: "For each of the initiatives and the top of
// mind initiatives, I want you to suggest one kind of next best action ... write an email, generate this document, or create
// clarity with this, and I can decide to take that action"; assist/next_action.py). One card above the page's work bar: the
// action in a line, why now with what it rests on, and one button that does it: an Ask SleePO conversation with everything
// behind the page, whose first message (the action) is sent at once, so the email, message, document plan or decision comes
// back as a card there. Something else turns it down and asks for another; nothing is sent to anyone.
// The page asks for one when there is none, when the status, topics or tasks changed since (after 2 hours), or when the one
// Sam took is a few hours old; the full refresh writes them ahead.
import { useEffect, useRef } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { FileText, Mail, MessageSquare, RefreshCw, Scale, Sparkles } from 'lucide-react'
import { api, type NextActionRef } from '@/lib/api'
import { ago } from '@/lib/time'
import { cn } from '@/lib/util'
import { Button, btnClass } from '@/components/ui'
import { openChatThread } from '@/components/Chat'

const KIND = {
  email: { label: 'Email', verb: 'Write the email', icon: Mail },
  message: { label: 'Teams or Slack', verb: 'Write the message', icon: MessageSquare },
  document: { label: 'Document', verb: 'Propose the document', icon: FileText },
  decide: { label: 'Get clarity', verb: 'Lay out the decision', icon: Scale },
} as const

const plain = (t: string) => t.replace(/\s*\[[A-Z]\d+\]/g, '').trim()

export function NextAction({ base, onTaken }: { base: string; onTaken?: () => void }) {
  const qc = useQueryClient()
  const key = ['next-action', base]
  const q = useQuery({ queryKey: key, queryFn: () => api.nextAction(base), retry: false,
    refetchInterval: (x) => (x.state.data?.running ? 2500 : false) })
  const start = useMutation({ mutationFn: (dismiss: boolean) => api.nextActionStart(base, dismiss), onSettled: () => qc.invalidateQueries({ queryKey: key }) })
  const take = useMutation({ meta: { quiet: true }, mutationFn: () => api.nextActionTake(base),
    onSuccess: (r) => { openChatThread(r.thread, r.prompt, { send: true }); onTaken?.() },
    onSettled: () => qc.invalidateQueries({ queryKey: key }) })
  const asked = useRef(false)
  const s = q.data, a = s?.action
  const busy = !!s?.running || start.isPending
  // written by itself once per visit: none yet, or what it read has changed (assist/next_action.py stale)
  useEffect(() => { if (s?.stale && !busy && !s.error && !asked.current) { asked.current = true; start.mutate(false) } }, [s?.stale, busy, s?.error]) // eslint-disable-line react-hooks/exhaustive-deps
  if (!s) return null
  const k = a && a.kind !== 'none' ? KIND[a.kind] : null
  const I = k?.icon ?? Sparkles
  const refs = a ? Object.entries(a.refs) : []
  return (
    <section aria-label="Next best action" aria-busy={busy} className="mb-4 border border-line bg-panel">
      <div className="flex items-start gap-3 px-4 pb-2.5 pt-3">
        <span aria-hidden className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-full bg-accent text-onaccent ring-1 ring-ink/20"><I size={15} /></span>
        <div className={cn('min-w-0 flex-1 transition-opacity', busy && a && 'opacity-60')}>
          <div className="text-[12px] font-medium text-ink3">Next best action{k && <> · {k.label}</>}</div>
          {a && a.kind !== 'none' ? <>
            <p className="mt-0.5 text-[15.5px] font-semibold leading-snug [overflow-wrap:anywhere]">{a.title}</p>
            {a.why && <p className="mt-1 text-[13px] leading-snug text-ink2">{plain(a.why)}</p>}
            {(a.to.length > 0 || refs.length > 0) && <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[12px]">
              {a.to.length > 0 && <span className="text-ink3">{a.kind === 'decide' ? 'With' : 'For'} {a.to.join(', ')}</span>}
              {refs.slice(0, 3).map(([r, x]) => <Source key={r} x={x} />)}
              {refs.length > 3 && <span title={refs.slice(3).map(([, x]) => x.label).join('\n')} className="text-ink3">+{refs.length - 3} more</span>}</div>}
          </> : a ? <>
            <p className="mt-0.5 text-[15px] font-semibold leading-snug">Nothing needs you here right now</p>
            {a.why && <p className="mt-1 text-[13px] leading-snug text-ink2">{plain(a.why)}</p>}
          </> : busy ? <div className="mt-1.5 space-y-2" aria-label="SleePO is choosing the next best action">
            <div className="h-3.5 w-3/4 animate-pulse rounded bg-panel2" /><div className="h-3 w-11/12 animate-pulse rounded bg-panel2" /></div>
            : s.error ? <p className="mt-0.5 text-[13px] text-ink2">SleePO could not choose one this time ({s.error.slice(0, 140)}).</p>
            : <p className="mt-0.5 text-[13px] text-ink2">No action yet.</p>}
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-1.5 border-t border-line2 px-4 py-2">
        {a?.taken_at && a.thread ? <>
          <Button variant="outline" onClick={() => openChatThread(a.thread!)}><MessageSquare size={13} aria-hidden />Open the conversation</Button>
          <Button onClick={() => start.mutate(false)} disabled={busy} title="Suggest what to do after this">Next one</Button>
          <span className="ml-auto text-[12px] text-ink3">You started it {ago(a.taken_at)}</span>
        </> : <>
          {k && <Button variant="primary" onClick={() => take.mutate()} disabled={take.isPending || busy}
            title="Opens Ask SleePO with everything behind this page and asks for it at once. Nothing is sent">
            <I size={13} aria-hidden />{take.isPending ? 'Opening…' : k.verb}</Button>}
          {(a || s.error) && <Button onClick={() => start.mutate(!!k)} disabled={busy}
            title={k ? 'Not this one: SleePO suggests a different action and will not suggest this one again' : 'Look again'}>
            <RefreshCw size={13} aria-hidden className={cn(busy && 'animate-spin')} />{busy ? 'Thinking…' : k ? 'Something else' : 'Look again'}</Button>}
          <span className="ml-auto text-[12px] text-ink3">{busy ? 'SleePO is reading everything behind this…' : a ? `${k ? 'Suggested' : 'Checked'} ${ago(a.created_at)}` : ''}</span>
        </>}
      </div>
      {take.isError && <p role="alert" className="px-4 pb-2 text-[12.5px] text-hot">{String(take.error instanceof Error ? take.error.message : take.error)}</p>}
    </section>
  )
}

// what the action rests on: opens the email, message, meeting, task or file
function Source({ x }: { x: NextActionRef }) {
  const ext = /^https?:/.test(x.url)
  return <a href={x.url || undefined} target={ext ? '_blank' : undefined} rel="noopener" title={x.label}
    className={cn(btnClass('outline', 'xs', 'max-w-[240px] font-normal text-ink2 hover:text-ink'), !x.url && 'pointer-events-none')}>
    <span className="truncate">{x.label}</span></a>
}
