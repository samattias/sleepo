// The public repository's numbers (Sam, 10 Dec 2026: "Is there a way to get analytics from GitHub ... I'm sharing it with a few
// colleagues. I'm curious to see who's actually using it"; assist/github_stats.py). Only in the development copy, the one
// releases are made from: copies in use a day (each release's check-in file, downloaded once a day by its copies), GitHub's
// 14-day visitors and clones, stars, where visitors came from, and the weeks SleePO kept past GitHub's 14 days. Counts, never names.
import type { ReactElement, ReactNode } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ExternalLink, Loader2, RefreshCw } from 'lucide-react'
import { api, type RepoStats } from '@/lib/api'
import { ago, day } from '@/lib/time'
import { Button, btnClass } from './ui'

const Stat = ({ label, value, note }: { label: string; value: ReactNode; note?: ReactNode }) => (
  <div className="min-w-0">
    <dt className="text-[12px] text-ink3">{label}</dt>
    <dd className="text-[20px] font-semibold leading-tight tracking-[-0.02em]">{value}</dd>
    {note && <dd className="mt-0.5 text-[12px] text-ink3">{note}</dd>}
  </div>
)

const perDay = (n: number) => `${n % 1 ? n.toFixed(1) : n} a day`

export function RepoStatsPanel({ Panel }: { Panel: (p: { title: string; children: ReactNode; right?: ReactNode }) => ReactElement }) {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['github-stats'], queryFn: api.githubStats, staleTime: 600_000 })
  const refresh = useMutation({ mutationFn: api.githubStatsRefresh, onSuccess: (d) => qc.setQueryData(['github-stats'], d) })
  const r: RepoStats | undefined = q.data
  if (!r?.available) return null
  const n = r.now
  const use = r.in_use
  const versions = Object.entries(use?.by_version ?? {})
  const counted = Object.keys(r.checkins ?? {}).length > 0
  const weeks = (r.weeks ?? []).filter((w) => w.views || w.clones || w.in_use != null)
  return (
    <Panel title="On GitHub" right={
      <span className="flex items-center gap-2">
        <a href={`https://github.com/${r.repo}/graphs/traffic`} target="_blank" rel="noreferrer" className={btnClass('ghost')}>Traffic on GitHub <ExternalLink size={12} /></a>
        <Button variant="outline" disabled={refresh.isPending} onClick={() => refresh.mutate()}>
          {refresh.isPending ? <Loader2 size={13} className="animate-spin" /> : <RefreshCw size={13} />} Refresh</Button>
      </span>}>
      <p className="text-[12.5px] text-ink2">
        <a href={`https://github.com/${r.repo}`} target="_blank" rel="noreferrer" className="underline decoration-line underline-offset-2 hover:text-ink">{r.repo}</a>
        {r.at && <span className="text-ink3"> · updated {ago(r.at)}, and once a day</span>}
      </p>
      {r.error && <p className="mt-1 text-[12.5px] text-hot">Last try {r.tried ? ago(r.tried) : ''} failed: {r.error}{!r.gh ? ' Install GitHub\'s command line (gh) and sign in.' : ''}</p>}
      {!n && !r.error && <p className="mt-2 text-[13px] text-ink2">No numbers yet: Refresh reads them now.</p>}
      {n && (
        <dl className="mt-3 grid grid-cols-2 gap-x-6 gap-y-4 md:grid-cols-4">
          <Stat label="Copies in use" value={use ? `about ${perDay(use.per_day)}` : '—'}
            note={use ? `over the last ${use.days} day${use.days === 1 ? '' : 's'}` : counted ? 'Measured from the second daily snapshot' : 'Counted from the next release on'} />
          <Stat label="Visitors" value={n.visitors14} note={`${n.views14} page view${n.views14 === 1 ? '' : 's'} · last 14 days`} />
          <Stat label="Clones" value={n.clones14} note={`${n.cloners14} sources · mostly automated`} />
          <Stat label="Stars" value={n.stars} note={`${n.forks} fork${n.forks === 1 ? '' : 's'} · ${n.watchers} watching`} />
        </dl>)}
      {versions.length > 0 && (
        <p className="mt-3 text-[12.5px] text-ink2">By version: {versions.map(([v, c]) => `${v} ${perDay(c)}`).join(' · ')}</p>)}
      {(r.referrers?.length ?? 0) > 0 && (
        <p className="mt-1.5 text-[12.5px] text-ink2">Visitors came from {r.referrers!.map((x) => `${x.site} (${x.visitors})`).join(', ')}</p>)}
      {weeks.length > 0 && (
        <table className="mt-3 w-full border-collapse text-[12.5px]">
          <thead><tr className="text-left text-ink3 [&>th]:border-b [&>th]:border-line2 [&>th]:py-1.5 [&>th]:font-normal">
            <th>Week of</th><th className="text-right">Page views</th><th className="text-right">Clones</th><th className="text-right">Copies in use</th></tr></thead>
          <tbody className="[&>tr>td]:border-b [&>tr>td]:border-line2 [&>tr>td]:py-1.5">
            {weeks.map((w) => (
              <tr key={w.week}><td>{day(w.week)}</td><td className="text-right tabular-nums">{w.views}</td><td className="text-right tabular-nums">{w.clones}</td>
                <td className="text-right tabular-nums">{w.in_use == null ? '—' : perDay(w.in_use)}</td></tr>))}
          </tbody>
        </table>)}
      <p className="mt-3 text-[12px] text-ink3">GitHub gives counts, never names, and keeps them 14 days; SleePO keeps each day{r.since ? ` since ${day(r.since)}` : ''}.
        Copies in use counts the once-a-day check-in of copies running a release that has one; copies with the daily check switched off aren't counted.
        Clones are mostly services that copy every new public repository, and updates.</p>
    </Panel>
  )
}
