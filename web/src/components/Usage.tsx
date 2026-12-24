// What you use in SleePO (Sam, 23 Dec 2026; assist/usage.py, lib/usage.ts): recorded on this Mac only, so the pages and buttons
// nobody uses can go. The short version, with the switch and Delete; `assist.cli usage` prints everything.
import { useState, type ReactElement, type ReactNode } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Trash2 } from 'lucide-react'
import { api } from '@/lib/api'
import { pageName } from '@/lib/nav'
import { day } from '@/lib/time'
import { usageSwitched } from '@/lib/usage'
import { Button } from './ui'

const mins = (m: number) => (m < 1 ? 'under a minute' : m < 60 ? `${Math.round(m)} min` : `${(m / 60).toFixed(1)} h`)
const label = (p: string) => (p === '/' ? 'Actions' : pageName(p))

export function UsagePanel({ Panel }: { Panel: (p: { title: string; children: ReactNode; right?: ReactNode }) => ReactElement }) {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['usage'], queryFn: api.usage, staleTime: 60_000 })
  const [sure, setSure] = useState(false)
  const flip = useMutation({ mutationFn: api.usageSwitch, onSuccess: (r) => { usageSwitched(r.on); qc.invalidateQueries({ queryKey: ['usage'] }) } })
  const forget = useMutation({ mutationFn: api.usageForget, onSuccess: () => { setSure(false); qc.invalidateQueries({ queryKey: ['usage'] }) } })
  const r = q.data
  if (!r) return null
  return (
    <Panel title="What you use" right={r.since ? (sure
      ? <span className="flex items-center gap-2 text-[12.5px] text-ink2">Delete everything recorded?
          <Button variant="outline" onClick={() => forget.mutate()} disabled={forget.isPending}>Delete</Button><Button variant="ghost" onClick={() => setSure(false)}>Keep</Button></span>
      : <Button variant="ghost" onClick={() => setSure(true)}><Trash2 size={13} /> Delete usage data</Button>) : undefined}>
      <label className="flex items-center gap-2 text-[13px]"><input type="checkbox" checked={r.on} disabled={flip.isPending} onChange={(e) => flip.mutate(e.target.checked)} /> Record which pages and buttons I use</label>
      <p className="mt-1.5 text-[12.5px] text-ink3">Kept on this Mac and never sent anywhere. Page and button names only: not what you read, write or search for.</p>
      {r.pages.length > 0 && (
        <table className="mt-3 w-full border-collapse text-[12.5px]">
          <thead><tr className="text-left text-ink3 [&>th]:border-b [&>th]:border-line2 [&>th]:py-1.5 [&>th]:font-normal"><th>Page, last {r.days} days</th><th className="text-right">Time</th><th className="text-right">Opened</th></tr></thead>
          <tbody className="[&>tr>td]:border-b [&>tr>td]:border-line2 [&>tr>td]:py-1.5">
            {r.pages.slice(0, 8).map((p) => <tr key={p.page}><td>{label(p.page)}</td><td className="text-right tabular-nums">{mins(p.minutes)}</td><td className="text-right tabular-nums">{p.views}×</td></tr>)}
          </tbody>
        </table>)}
      {r.since && <p className="mt-3 text-[12px] text-ink3">Recording since {day(r.since)}.</p>}
    </Panel>
  )
}
