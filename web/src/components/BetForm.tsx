// A bet, added or changed on the Initiatives page (24 Dec 2026; assist/bets.py): its name, how the user will know it worked and
// how much it matters. Until then bets could be set only in the first-run setup, or in a file. Setting one aside takes it off
// the list and out of the ranking; its page, tasks and history stay, and the notice offers Undo.
import { useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ChevronDown, ChevronRight } from 'lucide-react'
import { api } from '@/lib/api'
import { removed, short } from '@/lib/notice'
import { cn } from '@/lib/util'
import { Button, Segmented, inputClass } from '@/components/ui'

export type Bet = { slug: string; name: string; goal: string; weight: number; words?: string[] | null }
const WEIGHTS = [1, 2, 3, 4, 5].map((w) => [w, String(w), w === 5 ? '5: matters most' : w === 1 ? '1: matters least' : `Weight ${w}`] as const)
const row = 'grid gap-1 py-1.5 sm:grid-cols-[150px_minmax(0,1fr)] sm:items-start sm:gap-3'
const label = 'pt-1.5 text-[13px] font-medium text-ink2'

const useReload = () => {
  const qc = useQueryClient()
  return () => { for (const k of ['portfolio', 'initiative', 'bets-aside', 'tasks']) void qc.invalidateQueries({ queryKey: [k] }) }
}

export function BetForm({ bet, onSaved, onClose, className }: { bet?: Bet; onSaved: (slug: string) => void; onClose?: () => void; className?: string }) {
  const [b, setB] = useState({ name: bet?.name ?? '', goal: bet?.goal ?? '', weight: bet?.weight ?? 3, ...(bet?.words?.length ? { words: bet.words.join(', ') } : {}) })
  const reload = useReload()
  const save = useMutation({ mutationFn: async () => (bet ? (await api.betEdit(bet.slug, b), bet.slug) : (await api.betAdd(b)).slug), onSuccess: (slug) => { reload(); onSaved(slug) } })
  const submit = (e: FormEvent) => { e.preventDefault(); if (b.name.trim() && !save.isPending) save.mutate() }
  return (
    <form onSubmit={submit} onKeyDown={(e) => { if (e.key === 'Escape' && onClose) { e.stopPropagation(); onClose() } }} aria-label={bet ? `Edit ${bet.name}` : 'Add a bet'}
      className={cn('border border-line bg-panel px-4 py-3', className)}>
      <div className={row}>
        <label htmlFor="bet-name" className={label}>Bet</label>
        <input id="bet-name" autoFocus value={b.name} maxLength={80} onChange={(e) => setB({ ...b, name: e.target.value })} placeholder="For example: Cut onboarding time in half" className={cn(inputClass, 'w-full py-1.5 text-[14px]')} />
      </div>
      <div className={row}>
        <label htmlFor="bet-goal" className={label}>Done when</label>
        <textarea id="bet-goal" value={b.goal} maxLength={240} rows={2} onChange={(e) => setB({ ...b, goal: e.target.value })} placeholder="For example: New customers are live in 14 days by June"
          className="w-full resize-none rounded-xl border border-line bg-panel px-3 py-1.5 text-[13.5px] leading-snug outline-none placeholder:text-ink3 focus:border-ink" />
      </div>
      <div className={row}>
        <span className={label}>How much it matters</span>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 pt-0.5">
          <Segmented label="How much it matters" value={b.weight} onChange={(w) => setB({ ...b, weight: w })} options={WEIGHTS} />
          <span className="text-[12.5px] text-ink3">5 matters most. SleePO ranks your mail, tasks and briefs by it.</span>
        </div>
      </div>
      {b.words !== undefined && <div className={row}>
        <label htmlFor="bet-words" className={label}>Found by</label>
        <div>
          <textarea id="bet-words" value={b.words} rows={2} onChange={(e) => setB({ ...b, words: e.target.value })}
            className="w-full resize-none rounded-xl border border-line bg-panel px-3 py-1.5 text-[13.5px] leading-snug outline-none focus:border-ink" />
          <p className="px-1 text-[12.5px] text-ink3">Words that turn up in mail, meetings and documents about it, with commas between them.</p>
        </div>
      </div>}
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <Button type="submit" variant="primary" disabled={!b.name.trim() || save.isPending}>{save.isPending ? 'Saving…' : bet ? 'Save' : 'Add bet'}</Button>
        {onClose && <Button type="button" onClick={onClose}>Cancel</Button>}
      </div>
    </form>
  )
}

/** Take a bet off the list, with Undo. */
export function useSetAside(after?: () => void) {
  const reload = useReload()
  const set = useMutation({ mutationFn: ({ slug, aside }: { slug: string; aside: boolean; name?: string }) => api.betAside(slug, aside), onSuccess: (_, v) => {
    reload()
    if (!v.aside) return
    removed(`Set aside: ${short(v.name ?? 'the bet')}. Its tasks and history stay.`, () => api.betAside(v.slug, false), reload)
    after?.()
  } })
  return { set, busy: set.isPending }
}

/** The bets set aside, folded under the list, to bring back. */
export function BetsAside() {
  const q = useQuery({ queryKey: ['bets-aside'], queryFn: api.betsAside, staleTime: 60_000 })
  const [open, setOpen] = useState(false)
  const { set, busy } = useSetAside()
  if (!q.data?.length) return null
  return (
    <div className="mt-2">
      <button onClick={() => setOpen(!open)} aria-expanded={open} className="inline-flex items-center gap-1 px-1 text-[12.5px] font-medium text-ink2 hover:text-ink">
        {open ? <ChevronDown size={13} aria-hidden /> : <ChevronRight size={13} aria-hidden />}{q.data.length} set aside</button>
      {open && <ul className="mt-1 border border-line bg-panel">
        {q.data.map((b) => <li key={b.slug} className="flex items-center gap-3 border-b border-line2 px-4 py-2 text-[13.5px] last:border-0">
          <span className="min-w-0 flex-1 truncate">{b.name}</span>
          <Button variant="outline" disabled={busy} onClick={() => set.mutate({ slug: b.slug, aside: false })}>Bring back</Button></li>)}
      </ul>}
    </div>
  )
}
