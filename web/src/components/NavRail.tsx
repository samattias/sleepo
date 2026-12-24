// The sidebar (Sam, 27 Nov 2026: "create icons similar to the left sidebar in Slack where it says tasks, initiatives, and they're
// just a bit bigger ... for knowledge and system, or I guess we access these more rarely, nest the navigation for these"). One
// narrow rail, the same on every window: each daily page is a tile (its icon in a rounded square, its name under it); the pinned
// top-of-mind topics are one tile, Pinned, shown only while something is pinned, whose pages open in a small panel; Knowledge and
// System sit at the foot as one tile each.
// Knowledge and System open a second sidebar beside the rail, not a pop-up (Sam, 27 Nov 2026: "instead of a little pop-up
// submenu, I want a separate sidebar where I can click through them"), as VS Code's activity bar does: clicking the tile shows
// it without changing the page, it stays while you are on one of its pages, clicking the tile again (or its Hide) hides it, and
// a daily page closes it. Knowledge's Product and Sales pages are optional ("relevant for me, but not for everyone"): Customise
// at the foot of the bar turns each on or off (settings ui:nav_pages); until the user chooses, a page shows when the org pack sets
// up its system. System always shows all its pages. Breadcrumbs still name the section (Layout.tsx useCrumbs reads NAV).
// Knowledge has a home page (Sam, 16 Dec 2026: "When I click on knowledge, I should automatically go to ... a knowledge
// summary page that shows all of the knowledge I have ... its own kind of summary page"): from any other page its tile opens
// Knowledge › Summary (views/knowledge-summary.tsx) with the sidebar; on one of its pages the tile shows or hides the sidebar
// as before. System has no home page and keeps the old behaviour.
import { useEffect, useLayoutEffect, useRef, useState, type ReactNode, type RefObject } from 'react'
import { Link, useNavigate } from '@tanstack/react-router'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useAgents } from '@/lib/agents'
import { api, type Meta } from '@/lib/api'
import { cn } from '@/lib/util'
import { wall } from '@/lib/time'
import { btnClass, popoverClass } from './ui'
import { Zap, Brain, Map as MapIcon, Bot, Library, Loader2, PanelLeftClose, Pin, X, TrendingUp, Handshake, Repeat, ListTodo, CalendarDays, Compass, Files, FolderGit2, Inbox as InboxIcon, LayoutGrid, MessagesSquare, Package, Plug, Settings2, SlidersHorizontal, Sparkles, Target, Users, type LucideIcon } from 'lucide-react'

// optional: the page is shown only when the user turns it on, or, until they choose, when the org pack sets up that system
type Optional = 'crm' | 'roadmap' | 'code'
export type NavLink = { to: string; label: string; icon: LucideIcon; count?: string; badge?: 'needs' | 'meetings'; optional?: Optional }   // badge: a live count (needs: asks for attention; meetings: information)
export type NavSub = { label: string; icon: LucideIcon; items: NavLink[] }
export type NavGroup = { group: string; nest?: LucideIcon; home?: string; items: (NavLink | NavSub)[] }   // nest: one tile with this icon, its pages in a sidebar of their own; home: the page the tile opens
export const isSub = (e: NavLink | NavSub): e is NavSub => 'items' in e
export const navLinks = (g: NavGroup) => g.items.flatMap((e) => (isSub(e) ? e.items : [e]))
export const NAV: NavGroup[] = [
  // Actions replaced Today, the widget board (Sam, 25 Nov 2026: "get rid of the dashboard page"): reactive and proactive actions
  { group: 'Overview', items: [{ to: '/assistant', label: 'Assistant', icon: Sparkles }, { to: '/', label: 'Actions', icon: Zap }] },
  { group: 'Work', items: [{ to: '/tasks', label: 'Tasks', icon: ListTodo }, { to: '/initiatives', label: 'Initiatives', icon: Target, count: 'initiatives' }, { to: '/meetings', label: 'Meetings', icon: CalendarDays, badge: 'meetings' }, { to: '/inbox', label: 'Inbox', icon: InboxIcon, badge: 'needs' }, { to: '/messages', label: 'Messages', icon: MessagesSquare }] },
  // Context is gone: People, renamed Relationships (people and companies), moved to Knowledge (Sam, 27 Oct 2026).
  // Explore first, above Relationships (Sam, 30 Oct 2026); the Summary above it all, the tile's home page (16 Dec 2026)
  { group: 'Knowledge', nest: Library, home: '/knowledge', items: [{ to: '/knowledge', label: 'Summary', icon: LayoutGrid }, { to: '/explore', label: 'Explore', icon: Compass, count: 'library' }, { to: '/people', label: 'Relationships', icon: Users, count: 'people' }, { to: '/documents', label: 'Documents', icon: Files, count: 'documents' },
    // Product holds the roadmap (Sam, 30 Oct 2026: "create a products subsection and put roadmap in it"; then "Product. No S.")
    // Code base: the GitLab clones the assistant reads when the docs don't answer (Sam, 20 Nov 2026; views/code.tsx)
    { label: 'Product', icon: Package, items: [{ to: '/roadmap', label: 'Roadmap', icon: MapIcon, optional: 'roadmap' }, { to: '/code', label: 'Code base', icon: FolderGit2, optional: 'code' }] },
    { label: 'Sales', icon: Handshake, items: [{ to: '/pipeline', label: 'Pipeline', icon: TrendingUp, count: 'pipeline', optional: 'crm' }, { to: '/retention', label: 'Retention', icon: Repeat, optional: 'crm' }] }] },
  { group: 'System', nest: Settings2, items: [{ to: '/agents', label: 'Agents', icon: Bot }, { to: '/memory', label: 'Memory', icon: Brain }, { to: '/sources', label: 'Sources', icon: Plug }] },
]

// pages reached by older links light up the entry that replaced them: /prep is Meetings, /commitments and /decisions are Open
// items (Tasks replaced Actions and Open items, 22 Oct 2026); a company page is under Relationships; Soul and Action types are
// tabs of Agents
const ALIAS: Record<string, string> = { '/strategy': '/initiatives', '/companies': '/people', '/company': '/people', '/prep': '/meetings', '/commitments': '/tasks', '/decisions': '/tasks', '/loops': '/tasks', '/actions': '/tasks', '/action-types': '/agents' }
const resolve = (path: string) => ALIAS[path] ?? (path.startsWith('/companies/') ? '/people' : path === '/soul' || path.startsWith('/soul/') ? '/agents' : path)
const within = (at: string, to: string) => (to === '/' ? at === '/' : at === to || at.startsWith(to + '/'))
// the nested section (Knowledge, System) a page belongs to, if any
export const sectionOf = (path: string) => { const at = resolve(path); return NAV.find((g) => g.nest && navLinks(g).some((l) => within(at, l.to)))?.group ?? null }

// Which section's sidebar is open. Layout.tsx owns it (the page's left margin follows it) and hands it to the rail.
const HIDDEN = 'sleepo-nav-hidden'   // sections the user hid while on one of their pages; per browser
const readHidden = (): string[] => { try { const v = JSON.parse(localStorage.getItem(HIDDEN) || '[]'); return Array.isArray(v) ? v : [] } catch { return [] } }
export type Section = { open: string | null; here: string | null; toggle: (g: string) => void; show: (g: string) => void; close: () => void }
export function useSection(path: string): Section {
  const here = sectionOf(path)
  const hidden = useRef<string[]>(readHidden())
  const remember = (next: string[]) => { hidden.current = next; try { localStorage.setItem(HIDDEN, JSON.stringify(next)) } catch { /* private window: this visit only */ } }
  const [open, setOpen] = useState<string | null>(() => (here && !readHidden().includes(here) ? here : null))
  // a page of a section shows its sidebar (unless the user hid it); any other page closes it
  useEffect(() => { setOpen(here && !hidden.current.includes(here) ? here : null) }, [path, here])
  const close = () => { if (open && open === here) remember([...hidden.current.filter((x) => x !== open), open]); setOpen(null) }
  const show = (g: string) => { remember(hidden.current.filter((x) => x !== g)); setOpen(g) }
  const toggle = (g: string) => (open === g ? close() : show(g))
  return { open, here, toggle, show, close }
}

// The optional pages: the user's own choice per page, else whether the org pack sets up its system (Pipeline also when
// Salesforce deals are already held)
type Choices = Record<string, boolean>
export const findNav = (to: string) => NAV.flatMap(navLinks).find((l) => l.to === to)
export function useNavPages(meta: Meta | undefined) {
  const qc = useQueryClient()
  const saved = useQuery({ queryKey: ['ui', 'nav_pages'], queryFn: () => api.uiGet<Choices>('nav_pages'), staleTime: Infinity })
  const has = meta?.org?.has
  const fallback = (o: Optional) => (o === 'crm' ? !!has?.crm || (meta?.counts.pipeline ?? 0) > 0 : !!has?.[o])
  const shown = (it: NavLink) => !it.optional || (saved.data?.value?.[it.to] ?? fallback(it.optional))
  const set = async (to: string, on: boolean) => {   // read the cache, not this render's copy, so two quick clicks both count
    const next = { ...(qc.getQueryData<{ value: Choices | null }>(['ui', 'nav_pages'])?.value ?? {}), [to]: on }
    qc.setQueryData(['ui', 'nav_pages'], { value: next })
    try { await api.uiPut('nav_pages', next) } catch { qc.invalidateQueries({ queryKey: ['ui', 'nav_pages'] }) }
  }
  return { shown, set }
}

const TILE = 'group flex w-full flex-col items-center gap-[3px] px-0.5 py-[5px] text-center no-underline outline-none'
// on: the page you are on (volt); open: its sidebar is showing while you are on another page
const square = (on: boolean, open = false) => cn('relative grid size-10 place-items-center rounded-xl transition-colors group-focus-visible:ring-2 group-focus-visible:ring-ink',
  on ? 'bg-accent text-onaccent' : open ? 'bg-panel2 text-ink' : 'text-ink2 group-hover:bg-panel2 group-hover:text-ink')
const caption = (on: boolean) => cn('max-w-full truncate text-[12px] leading-tight', on ? 'font-semibold text-ink' : 'font-medium text-ink2 group-hover:text-ink')

// a tile's face: the icon in its square with a count on its corner or a dot while an agent works on its page, the name under it
function Face({ icon: Icon, label, on, open, count, tone, busy }: { icon: LucideIcon; label: string; on: boolean; open?: boolean; count?: number; tone?: string; busy?: boolean }) {
  return (<>
    <span className={square(on, open)}>
      <Icon aria-hidden size={20} strokeWidth={on || open ? 2.25 : 1.75} />
      {!!count && <span aria-hidden className={cn('absolute -right-1.5 -top-1 min-w-[18px] rounded-full px-1 text-center text-[12px] font-semibold leading-[18px] tabular-nums ring-2 ring-panel', tone)}>{count > 99 ? '99+' : count}</span>}
      {busy && <span aria-hidden className="absolute -bottom-0.5 -right-0.5 size-2.5 animate-pulse rounded-full bg-accent ring-2 ring-panel motion-reduce:animate-none" />}
    </span>
    <span className={caption(on || !!open)}>{label}</span>
  </>)
}

// The small panel the Pinned tile opens, beside the rail at the tile's height (kept inside the window). Focus moves into it;
// Escape or a click elsewhere closes it, as does leaving the page. It stays in the tile's place in the page so Tab runs tile →
// its topics → the next tile.
function Flyout({ id, title, anchor, onClose, children }: { id: string; title: string; anchor: RefObject<HTMLButtonElement | null>; onClose: (refocus: boolean) => void; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null)
  const [at, setAt] = useState<{ top: number; left: number } | null>(null)
  useLayoutEffect(() => {
    const r = anchor.current?.getBoundingClientRect(), rail = anchor.current?.closest('nav')?.getBoundingClientRect()
    const h = ref.current?.offsetHeight ?? 0
    if (r) setAt({ top: Math.max(56, Math.min(r.top - 4, window.innerHeight - h - 10)), left: (rail?.right ?? r.right) + 8 })
  }, [anchor])
  useEffect(() => { ref.current?.querySelector<HTMLElement>('a[href]')?.focus({ preventScroll: true }) }, [])
  useEffect(() => {
    const down = (e: MouseEvent) => { const t = e.target as Node; if (!ref.current?.contains(t) && !anchor.current?.contains(t)) onClose(false) }
    document.addEventListener('mousedown', down); return () => document.removeEventListener('mousedown', down)
  }, [anchor, onClose])
  return (
    <div ref={ref} id={id} role="group" aria-label={title} style={at ? { top: at.top, left: at.left } : { top: -9999, left: -9999 }}
      onKeyDown={(e) => { if (e.key === 'Escape') { e.stopPropagation(); onClose(true) } }}
      onClick={(e) => { if ((e.target as HTMLElement).closest('a[href]')) onClose(false) }}
      className={cn(popoverClass, 'fixed z-50 max-h-[calc(100dvh-4.5rem)] w-[256px] overflow-y-auto p-1.5')}>
      <div className="px-2.5 pb-1 pt-1 text-[13px] font-semibold text-ink">{title}</div>
      {children}
    </div>)
}

const barId = (g: string) => `nav-${g.toLowerCase()}`

export function NavRail({ path, section }: { path: string; section: Section }) {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const meta = useQuery({ queryKey: ['meta'], queryFn: api.meta })
  const pages = useNavPages(meta.data)
  const agents = useAgents()
  // Inbox badge: mail that needs a reply (Sam, 22 Oct 2026). Same query as the Inbox's Needs reply chip, so his own
  // add / remove there moves the badge at once
  const replyFlags = useQuery({ queryKey: ['replyInbox'], queryFn: api.replyInbox, refetchInterval: 120_000 })
  // pinned topics (Sam, 29 Oct 2026): the same list Top of mind reads (shared cache), so a pin there shows here at once
  const topicsQ = useQuery({ queryKey: ['topics', 'all'], queryFn: () => api.topics(), staleTime: 60_000 })
  const pinned = (topicsQ.data?.topics ?? []).filter((t) => t.pinned)
  const unpin = async (id: number) => {
    qc.setQueryData<typeof topicsQ.data>(['topics', 'all'], (d) => d && { ...d, topics: d.topics.map((t) => t.id === id ? { ...t, pinned: false } : t) })
    try { await api.topicAction(id, 'unpin') } finally { for (const k of [['topics'], ['topic', id], ['portfolio']]) qc.invalidateQueries({ queryKey: k }) }
  }
  // Meetings badge: today's real meetings still to come (Sam, 22 Oct 2026): not over yet, people invited, not tentative or
  // unanswered, not cancelled, not all-day, not personal. Holds he put in with nobody invited do not count. A meeting drops
  // off when it ends: the clock ticks each minute so the badge does not wait for the next fetch.
  const todayQ = useQuery({ queryKey: ['today'], queryFn: api.today, refetchInterval: 300_000 })
  const [clock, setClock] = useState(() => Date.now())
  useEffect(() => { const t = setInterval(() => setClock(Date.now()), 60_000); return () => clearInterval(t) }, [])
  // The server's today is London's, which runs to 09:00 the next morning in Lisbon: keep the meetings on this Mac's today.
  const meetingsToday = (todayQ.data?.calendar_today ?? []).filter((e) => wall(e.end).getTime() > clock && wall(e.start).toDateString() === new Date(clock).toDateString() && e.attendees.length > 0 && !e.cancelled && !e.all_day
    && e.reply !== 'tentative' && e.reply !== 'not answered' && e.reply !== 'declined' && !/personal/i.test(e.skip || '')).length
  const badges: Record<string, number> = { needs: (replyFlags.data ?? []).filter((x) => x.needs_reply).length, meetings: meetingsToday }
  const badgeTip = (k: string, n: number) => k === 'needs' ? `${n} email${n > 1 ? 's' : ''} need${n > 1 ? '' : 's'} a reply` : `${n} meeting${n > 1 ? 's' : ''} still to come today`
  const badgeTone = (k: string) => k === 'needs' ? 'bg-hot text-onhot' : 'border border-line bg-panel2 text-ink'   // magenta only for what asks for attention
  const isBusy = (it: NavLink) => (it.to === '/agents' ? !!agents.data?.running.length : !!agents.data?.busy_pages.includes(it.to))

  const at = path.startsWith('/topics/') ? (pinned.some((t) => path === `/topics/${t.id}`) ? path : '/initiatives') : resolve(path)
  const active = (to: string) => within(at, to)

  const [open, setOpen] = useState<string | null>(null)   // the Pinned panel
  useEffect(() => { setOpen(null) }, [path])
  const [editing, setEditing] = useState(false)           // Customise in a section's sidebar
  useEffect(() => { setEditing(false) }, [section.open])
  const anchors = useRef<Record<string, RefObject<HTMLButtonElement | null>>>({})
  const anchor = (key: string) => (anchors.current[key] ??= { current: null })
  const close = (key: string) => (refocus: boolean) => { setOpen((o) => (o === key ? null : o)); if (refocus) anchor(key).current?.focus() }

  const tile = (it: NavLink) => {
    const on = active(it.to), n = it.badge ? badges[it.badge] : 0, busy = isBusy(it)
    const count = it.count ? meta.data?.counts[it.count] : undefined
    const what = [it.label, n ? badgeTip(it.badge!, n) : '', busy ? 'an agent is working' : ''].filter(Boolean).join(', ')
    return (
      <Link key={it.to} to={it.to} aria-label={what} aria-current={on ? 'page' : undefined} className={TILE}
        title={n ? badgeTip(it.badge!, n) : count != null ? `${it.label} · ${count.toLocaleString()}` : undefined}>
        <Face icon={it.icon} label={it.label} on={on} count={n} tone={it.badge && badgeTone(it.badge)} busy={busy} />
      </Link>)
  }
  // a row in a section's sidebar: icon, name, the count the old sidebar showed, a spinner while an agent works on it
  const row = (it: NavLink) => {
    const on = active(it.to), n = it.count ? meta.data?.counts[it.count] : undefined
    return (
      <Link key={it.to} to={it.to} aria-current={on ? 'page' : undefined}
        className={cn('flex items-center gap-2.5 rounded-lg px-2.5 py-[7px] text-[13.5px] no-underline outline-none focus-visible:ring-2 focus-visible:ring-ink', on ? 'bg-accentbg font-medium text-ink' : 'text-ink2 hover:bg-panel2 hover:text-ink')}>
        <it.icon aria-hidden size={16} strokeWidth={on ? 2.25 : 1.75} className={cn('shrink-0', on ? 'text-ink' : 'text-ink3')} />
        <span className="min-w-0 flex-1 truncate">{it.label}</span>
        {isBusy(it) && <Loader2 aria-label="an agent is working" size={13} className="shrink-0 animate-spin text-ink2" />}
        {n != null && <small className="text-[12px] font-normal tabular-nums text-ink3">{n.toLocaleString()}</small>}
      </Link>)
  }
  const heading = (label: string) => <div className="px-2.5 pb-0.5 pt-3 text-[12px] font-medium text-ink3">{label}</div>

  // Knowledge and System: the tile shows or hides the section's sidebar; focus moves into it when it opens. A section with a
  // home page (Knowledge) opens it from anywhere else, sidebar and all.
  const sectionTile = (g: NavGroup) => {
    const links = navLinks(g), here = section.here === g.group, shown = section.open === g.group, busy = links.some(isBusy)
    const goHome = !!g.home && !here
    const what = goHome ? `Open ${g.group}` : `${shown ? 'Hide' : 'Show'} ${g.group} pages`
    return (
      <button key={g.group} onClick={() => {
          if (goHome) { section.show(g.group); void navigate({ to: g.home! }) } else section.toggle(g.group)
          if (goHome || !shown) requestAnimationFrame(() => document.getElementById(barId(g.group))?.querySelector<HTMLElement>('a[aria-current="page"], a[href]')?.focus({ preventScroll: true }))
        }}
        aria-expanded={shown} aria-controls={shown ? barId(g.group) : undefined} aria-label={busy ? `${g.group}, an agent is working` : g.group} title={what} className={TILE}>
        <Face icon={g.nest!} label={g.group} on={here} open={shown && !here} busy={busy} />
      </button>)
  }

  // the section's own sidebar beside the rail: its pages, sub-sections as headings; Customise for the optional pages
  const bar = (g: NavGroup) => {
    const optional = navLinks(g).filter((it) => it.optional)
    const visible = (it: NavLink) => pages.shown(it) || active(it.to)   // a hidden page still shows while you are on it
    const hide = () => { section.close(); document.querySelector<HTMLElement>(`[aria-controls="${barId(g.group)}"]`)?.focus() }
    return (
      <nav id={barId(g.group)} aria-label={`${g.group} pages`}
        onKeyDown={(e) => { if (e.key === 'Escape' && section.here !== g.group) { e.stopPropagation(); hide() } }}
        className="flex w-[220px] shrink-0 flex-col border-l border-line2 bg-panel">
        <div className="flex items-center gap-2 py-2.5 pl-4 pr-2">
          <h2 className="min-w-0 flex-1 truncate text-[15px] font-semibold tracking-[-0.01em] text-ink">{editing ? `Pages in ${g.group}` : g.group}</h2>
          <button onClick={hide} aria-label={`Hide ${g.group} pages`} title="Hide" className={btnClass('ghost', 'icon', 'text-ink2')}><PanelLeftClose size={15} aria-hidden /></button>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-2 pb-2">
          {editing
            ? <div className="px-1">
                <p className="px-1.5 pb-1 text-[12.5px] leading-snug text-ink3">{navLinks(g).filter((it) => !it.optional).map((it) => it.label).join(', ')} are always here. Choose the others:</p>
                {g.items.filter(isSub).filter((s) => s.items.some((it) => it.optional)).map((s) => (
                  <fieldset key={s.label} className="mt-1">
                    <legend className="px-1.5 pb-0.5 pt-2 text-[12px] font-medium text-ink3">{s.label}</legend>
                    {s.items.filter((it) => it.optional).map((it) => (
                      <label key={it.to} className="flex cursor-pointer items-center gap-2.5 rounded-lg px-1.5 py-[6px] text-[13.5px] text-ink hover:bg-panel2">
                        <input type="checkbox" checked={pages.shown(it)} onChange={(e) => void pages.set(it.to, e.target.checked)} className="size-4 shrink-0 accent-[var(--ink)]" />
                        <it.icon aria-hidden size={16} strokeWidth={1.75} className="shrink-0 text-ink3" />
                        <span className="min-w-0 flex-1 truncate">{it.label}</span>
                      </label>))}
                  </fieldset>))}
              </div>
            : g.items.map((e) => {
                if (!isSub(e)) return visible(e) ? row(e) : null
                const items = e.items.filter(visible)
                return items.length ? <div key={e.label} role="group" aria-label={e.label}>{heading(e.label)}{items.map(row)}</div> : null
              })}
        </div>
        {optional.length > 0 && (
          <div className="border-t border-line2 p-2">
            {editing
              ? <button onClick={() => setEditing(false)} className={btnClass('outline', 'sm', 'w-full justify-center')}>Done</button>
              : <button onClick={() => setEditing(true)} className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-[7px] text-[13px] text-ink2 hover:bg-panel2 hover:text-ink">
                  <SlidersHorizontal size={15} aria-hidden className="shrink-0 text-ink3" />Customise pages</button>}
          </div>)}
      </nav>)
  }

  const groups = NAV.filter((g) => !g.nest), foot = NAV.filter((g) => g.nest)
  const pinnedOn = pinned.some((t) => path === `/topics/${t.id}`)
  const openBar = foot.find((g) => g.group === section.open)
  const pinnedTile = () => {
    const shown = open === 'Pinned', id = 'nav-pinned'
    return (
      <div onBlur={(e) => { const to = e.relatedTarget as Node | null; if (to && !e.currentTarget.contains(to)) setOpen((o) => (o === 'Pinned' ? null : o)) }}>
        <button ref={anchor('Pinned')} onClick={() => setOpen(shown ? null : 'Pinned')} aria-expanded={shown} aria-controls={shown ? id : undefined} aria-label="Pinned" className={TILE}>
          <Face icon={Pin} label="Pinned" on={pinnedOn} open={shown && !pinnedOn} count={pinned.length} tone="border border-line bg-panel2 text-ink" />
        </button>
        {shown && <Flyout id={id} title="Pinned" anchor={anchor('Pinned')} onClose={close('Pinned')}>
          <div className="flex flex-col">
            {pinned.map((t) => {
              const on = path === `/topics/${t.id}`
              return (
                <div key={t.id} className="group relative">
                  <Link to="/topics/$id" params={{ id: String(t.id) }} aria-current={on ? 'page' : undefined}
                    className={cn('flex flex-col rounded-lg py-[7px] pl-2.5 pr-9 no-underline outline-none focus-visible:ring-2 focus-visible:ring-ink', on ? 'bg-accentbg text-ink' : 'text-ink2 hover:bg-panel2 hover:text-ink')}>
                    <span className={cn('line-clamp-2 text-[13.5px] leading-snug', on && 'font-medium')}>{t.title}</span>
                    {t.initiative && <span className="truncate text-[12px] text-ink3">{t.initiative}</span>}
                  </Link>
                  <button onClick={() => void unpin(t.id)} aria-label={`Unpin ${t.title}`} title="Unpin"
                    className="absolute right-1.5 top-1/2 grid size-6 -translate-y-1/2 place-items-center rounded-full text-ink3 opacity-0 transition hover:bg-panel2 hover:text-ink focus:opacity-100 group-hover:opacity-100 pointer-coarse:opacity-100"><X size={13} aria-hidden /></button>
                </div>)
            })}
          </div>
        </Flyout>}
      </div>)
  }
  return (<>
    <nav aria-label="Sections" className="flex w-[80px] shrink-0 flex-col overflow-y-auto overscroll-contain py-1.5">
      {groups.map((g, gi) => (
        <div key={g.group} className={cn(gi > 0 && 'mt-1 border-t border-line2 pt-1', 'mx-1')}>
          {g.items.map((e) => (isSub(e) ? e.items.map(tile) : tile(e)))}
          {g.group === 'Work' && pinned.length > 0 && pinnedTile()}
        </div>))}
      <div className="mx-1 mt-auto border-t border-line2 pt-1">{foot.map(sectionTile)}</div>
    </nav>
    {openBar && bar(openBar)}
  </>)
}
