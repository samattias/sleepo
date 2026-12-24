// Knowledge › Summary (Sam, 16 Dec 2026: "a kind of knowledge summary page that shows all of the knowledge I have. So, how many
// documents, how many relationships, how many meetings, how many emails ... it should be its own kind of summary page", not part
// of the Explore graph). The Knowledge tile opens it (components/NavRail.tsx, the group's home). A document page: a line saying
// how much SleePO holds, then the counts in four groups, each tile what one kind of thing is made of, how many came in the last
// 7 days and when the newest arrived; a tile opens the page that lists it. The numbers come from assist/knowledge_summary.py,
// which counts by the rules the pages and the sidebar use, so they agree. Tiles of an optional page the user turned off
// (Customise pages) are left out. Reads only.
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { ArrowUpRight, BookOpen, Brain, Building2, CalendarDays, Files, Library, ListTodo, Mail, Map as MapIcon, MessagesSquare, Network, Paperclip, Plug, Target, TrendingUp, Users, type LucideIcon } from 'lucide-react'
import { api, type KnowledgeTile } from '@/lib/api'
import { ago, day } from '@/lib/time'
import { btnClass, Section, Tag, Wait } from '@/components/ui'
import { findNav, useNavPages } from '@/components/NavRail'

const ICON: Record<string, LucideIcon> = {
  mail: Mail, messages: MessagesSquare, meetings: CalendarDays, people: Users, companies: Building2, links: Network,
  files: Files, attachments: Paperclip, reference: BookOpen, initiatives: Target, tasks: ListTodo, memories: Brain, roadmap: MapIcon, pipeline: TrendingUp,
}
const n = (x: number) => x.toLocaleString()
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1)

function Tile({ t }: { t: KnowledgeTile }) {
  const Icon = ICON[t.key] ?? Library
  return (
    <Link to={t.to} className="group flex min-h-[148px] flex-col border border-line bg-panel p-4 text-ink no-underline transition-colors hover:border-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-ink">
      <div className="flex items-center gap-2 text-[13.5px] font-medium text-ink2">
        <Icon size={16} strokeWidth={1.75} aria-hidden className="shrink-0 text-ink3" />
        <span className="min-w-0 flex-1 truncate">{t.label}</span>
        <ArrowUpRight size={15} aria-hidden className="shrink-0 text-ink3 opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100" />
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-x-2.5 gap-y-1">
        <span className="text-[32px] font-semibold leading-none tracking-[-0.02em] tabular-nums">{n(t.n)}</span>
        {!!t.new && <Tag tone="good" className="tabular-nums">{n(t.new)} this week</Tag>}
      </div>
      {t.parts.length > 0 && (
        <ul className="mt-3 flex flex-wrap gap-x-3 gap-y-1 text-[13px] leading-snug text-ink2">
          {t.parts.map((p) => <li key={p.label}><b className="font-semibold text-ink tabular-nums">{n(p.n)}</b> {p.label}</li>)}
        </ul>)}
      {t.note && <p className="mt-2 text-[12.5px] leading-snug text-ink3">{t.note}</p>}
      {t.last && <p className="mt-auto pt-3 text-[12px] text-ink3">{cap(t.when)} {ago(t.last, 'long')}</p>}
    </Link>)
}

export function KnowledgeSummaryPage() {
  const q = useQuery({ queryKey: ['knowledge-summary'], queryFn: api.knowledgeSummary })
  const meta = useQuery({ queryKey: ['meta'], queryFn: api.meta })
  const pages = useNavPages(meta.data)
  const shown = (t: KnowledgeTile) => { const l = findNav(t.to); return !l?.optional || pages.shown(l) }
  const d = q.data
  return (
    <div>
      <div className="mb-6">
        <div className="flex flex-wrap items-end gap-3">
          <h1 className="text-[28px] font-semibold leading-tight tracking-[-0.02em]">Knowledge</h1>
          <div className="ml-auto flex flex-wrap items-center gap-1.5">
            <Link to="/explore/graph" search={{ focus: undefined }} className={btnClass('outline', 'sm')}><Network size={14} aria-hidden />Explore the graph</Link>
            <Link to="/sources" className={btnClass('ghost', 'sm')}><Plug size={14} aria-hidden />Where it comes from</Link>
          </div>
        </div>
        {d && (
          <p className="mt-1.5 max-w-[78ch] text-[15px] leading-relaxed text-ink2">
            SleePO holds <b className="font-semibold text-ink">{n(d.total)}</b> emails, messages, meetings and documents{d.first && <> since {day(d.first)}</>}
            {d.new > 0 && <>, <b className="font-semibold text-ink">{n(d.new)}</b> of them from the last {d.week} days</>}.
            {' '}<b className="font-semibold text-ink">{n(d.people)}</b> people and <b className="font-semibold text-ink">{n(d.companies)}</b> companies,
            joined by <b className="font-semibold text-ink">{n(d.links)}</b> connections.
          </p>)}
      </div>
      {!d ? <Wait q={q} />
        : d.groups.map((g) => {
            const tiles = g.tiles.filter(shown)
            if (!tiles.length) return null
            return (
              <section key={g.key} aria-label={g.label} className="mb-8">
                <Section right={g.note && <span className="text-[12.5px] font-normal text-ink3">{g.note}</span>}>{g.label}</Section>
                <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">{tiles.map((t) => <Tile key={t.key} t={t} />)}</div>
              </section>)
          })}
    </div>)
}
