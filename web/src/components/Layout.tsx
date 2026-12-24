import { useEffect, useState, type ReactNode } from 'react'
import { Link, Outlet, useRouter, useRouterState } from '@tanstack/react-router'
import { useBackTarget, useNavRecorder } from '@/lib/nav'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import { AccountMenu } from './AccountMenu'
import { useLive } from '@/lib/live'
import { cn } from '@/lib/util'
import { Logo } from './Logo'
import { HeaderSearch } from './HeaderSearch'
import { LivePill } from './LivePill'
import { RefreshButton } from './RefreshButton'
import { DocViewerHost } from './DocViewer'
import { ChatHost, ChatProvider } from './Chat'
import { EntityPanelHost } from './EntityPanel'
import { NoticeHost } from './Notice'
import { ArrowLeft, Menu, Sun, Moon } from 'lucide-react'
import { NAV, NavRail, isSub, navLinks, useSection, type NavSub } from './NavRail'
import { profile } from '@/lib/profile'

// Light / dark switch, in the header left of Refresh (27 Oct 2026; the sidebar's footer is gone). Names the mode it switches
// to; the choice is remembered per browser.
function ThemeToggle() {
  const current = () => document.documentElement.dataset.theme || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')
  const [theme, setTheme] = useState(current)
  const flip = () => {
    const next = current() === 'dark' ? 'light' : 'dark'
    document.documentElement.dataset.theme = next
    try { localStorage.setItem('assist-theme', next) } catch { /* private window: still switches for this visit */ }
    setTheme(next)
  }
  const label = theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'
  return (
    <button onClick={flip} title={label} aria-label={label}
      className="inline-flex size-8 items-center justify-center rounded-full text-ink2 transition-colors hover:bg-panel2 hover:text-ink">
      {theme === 'dark' ? <Sun size={16} aria-hidden /> : <Moon size={16} aria-hidden />}
    </button>
  )
}

// The sidebar is components/NavRail.tsx (a Slack-like rail of tiles; Knowledge and System open a sidebar of their own beside it,
// and the page's left margin follows it: 80px, or 300px while that sidebar shows).

const APP = 'SleePO'
type Crumb = { label: string; to?: string; params?: Record<string, string> }

// Breadcrumb trail: SleePO › section › page › record. Record names come from queries the page already runs (shared cache).
function useCrumbs(path: string, search: Record<string, unknown>): Crumb[] {
  const seg = path.split('/').filter(Boolean)
  const id = seg.length > 1 ? decodeURIComponent(seg.slice(1).join('/')) : ''
  const person = useQuery({ queryKey: ['person', id], queryFn: () => api.person(id), enabled: seg[0] === 'people' && !!id })
  const sources = useQuery({ queryKey: ['sources'], queryFn: api.sources, enabled: seg[0] === 'sources' && !!id })
  const ini = useQuery({ queryKey: ['portfolio'], queryFn: api.portfolio, enabled: seg[0] === 'initiatives' && !!id })
  const topic = useQuery({ queryKey: ['topic', Number(id)], queryFn: () => api.topic(Number(id)), enabled: seg[0] === 'topics' && /^\d+$/.test(id), retry: false })
  const docId = seg[0] === 'explore' && seg[1] === 'library' ? decodeURIComponent(seg.slice(2).join('/')) : ''
  const doc = useQuery({ queryKey: ['doc', docId], queryFn: () => api.doc(docId), enabled: !!docId })
  const transcript = useQuery({ queryKey: ['transcript', id], queryFn: () => api.transcript(id), enabled: seg[0] === 'meetings' && /^m-\d+$/.test(id) })
  const root: Crumb = { label: APP, to: '/' }
  const company = useQuery({ queryKey: ['company', Number(id)], queryFn: () => api.company(Number(id)), enabled: seg[0] === 'companies' && /^\d+$/.test(id) })
  if (seg[0] === 'companies' || seg[0] === 'company') {   // Relationships › Companies › company (Sam, 23 Oct 2026)
    const out: Crumb[] = [root, { label: 'Knowledge' }, { label: 'Relationships', to: '/people' }, { label: 'Companies', to: id ? '/companies' : undefined }]
    if (id) out.push({ label: company.data?.name ?? '…' })
    return out
  }
  if (seg[0] === 'knowledge') return [root, { label: 'Knowledge' }]   // Knowledge › Summary, the section's own page
  if (seg[0] === 'search') return [root, { label: 'Search' }, { label: `“${String(search.q ?? '')}”` }]
  if (seg[0] === 'topics') return [root, { label: 'Work' }, { label: 'Initiatives', to: '/initiatives' }, { label: 'Top of mind', to: '/initiatives' }, { label: topic.data?.title ?? '…' }]   // a topic's page (29 Oct 2026)
  if (seg[0] === 'explore') {
    const view = seg[1] === 'library' ? 'Library' : 'Graph'
    const out: Crumb[] = [root, { label: 'Knowledge' }, { label: 'Explore', to: '/explore' }, { label: view, to: docId ? '/explore/library' : undefined }]
    if (docId) { if (doc.data?.section) out.push({ label: doc.data.section }); out.push({ label: doc.data?.title ?? '…' }) }
    return out
  }
  if (seg[0] === 'soul') {   // a tab of Agents
    const sub = ({ sleepo: 'SleePO', cpo: profile().role_short || 'Role' } as Record<string, string>)[seg[1] ?? ''] ?? 'Company'
    return [root, { label: 'System' }, { label: 'Agents', to: '/agents' }, { label: 'Soul', to: '/soul' }, { label: sub }]
  }
  if (seg[0] === 'action-types') return [root, { label: 'System' }, { label: 'Agents', to: '/agents' }, { label: 'Action types' }]
  if (seg[0] === 'account') return [root, { label: 'Account' }]   // the account menu, top right
  if (seg[0] === 'settings') return [root, { label: 'Account', to: '/account' }, { label: 'Personalisation' }]
  const top = '/' + (seg[0] ?? '')
  const g = NAV.find((x) => navLinks(x).some((i) => i.to === top))
  const item = g && navLinks(g).find((i) => i.to === top)
  // pages reached by a link, not from the sidebar: the tab and a screen reader still name them (they said "Actions")
  if (seg[0] === 'links') return [root, { label: 'Knowledge' }, { label: 'Relationships', to: '/people' }, { label: 'Check links' }]
  const other = ({ live: 'Live call', loops: 'Open items', prep: 'Meetings' } as Record<string, string>)[seg[0] ?? '']
  if (!g || !item) return other ? [root, { label: other }] : [root]
  const out: Crumb[] = [root]
  if (g.group !== 'Overview') out.push({ label: g.group })
  const sub = g.items.find((e): e is NavSub => isSub(e) && e.items.includes(item))
  if (sub) out.push({ label: sub.label })
  out.push({ label: item.label, to: id ? item.to : undefined })
  if (id) {
    const name = seg[0] === 'people' ? person.data?.name
      : seg[0] === 'initiatives' ? ini.data?.find((x) => x.slug === id)?.name
      : seg[0] === 'sources' ? sources.data?.systems.find((x) => x.id === id)?.name
      : seg[0] === 'meetings' ? transcript.data?.title
      : undefined
    out.push({ label: name ?? '…' })
  }
  return out
}

function Breadcrumbs({ crumbs }: { crumbs: Crumb[] }) {
  return (
    <nav aria-label="Breadcrumb" className="mb-4 flex min-w-0 flex-wrap items-center gap-1.5 text-[13px] text-ink2">
      <BackButton divider />
      {crumbs.map((c, i) => {
        const last = i === crumbs.length - 1
        return (
          <span key={i} className="inline-flex min-w-0 items-center gap-1.5">
            {i > 0 && <span aria-hidden className="text-ink3">›</span>}
            {c.to && !last ? <Link to={c.to} className="text-ink2 no-underline hover:text-ink hover:underline">{c.label}</Link>
              : <span aria-current={last ? 'page' : undefined} className={cn('truncate', last ? 'max-w-[48ch] font-medium text-ink' : '')}>{c.label}</span>}
          </span>
        )
      })}
    </nav>
  )
}

// Back one step, saying where to (lib/nav.ts; Sam, 22 Oct 2026). It opens the breadcrumb line above each page's title (Sam:
// not in the top bar), or a slim line of its own on pages without breadcrumbs (the mail-client pages, Meetings). Hidden at
// the start of the history. Alt+← does the same anywhere (useBackKey, mounted once by Layout).
function useBackKey() {
  const router = useRouter()
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if (e.altKey && e.key === 'ArrowLeft' && !/INPUT|TEXTAREA/.test((e.target as HTMLElement).tagName)) { e.preventDefault(); router.history.back() } }
    window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k)
  }, [router])
}
function BackButton({ divider }: { divider?: boolean }) {
  const router = useRouter()
  const to = useBackTarget()
  if (!to) return null
  return (<>
    <button onClick={() => router.history.back()} title={`Back to ${to.title} (Alt+←)`}
      className="-ml-1.5 inline-flex max-w-[320px] items-center gap-1 rounded-full px-1.5 py-0.5 font-medium text-ink transition-colors hover:bg-panel2">
      <ArrowLeft size={14} aria-hidden className="shrink-0" /><span className="truncate">{to.title}</span></button>
    {divider && <span aria-hidden className="mx-1 h-3.5 w-px bg-line" />}
  </>)
}
// pages without breadcrumbs: Back on a slim line of its own, only when there is somewhere to go back to
function BackLine({ flush }: { flush?: boolean }) {
  const to = useBackTarget()
  if (!to) return null
  return <div className={cn('flex text-[13px]', flush ? 'border-b border-line bg-panel px-4 py-1' : 'mb-2')}><BackButton /></div>
}

// Until SleePO knows who the user is, every page says so and links to Personalisation (16 Nov 2026).
// The demo copy (assist/demo.py): a separate SleePO for trying setup as a new user; its controls are on the Account page
function DemoPill() {
  const meta = useQuery({ queryKey: ['meta'], queryFn: api.meta, staleTime: 60_000 })
  if (!meta.data?.demo) return null
  return <Link to="/account" title="A separate copy of SleePO for trying setup as a new user. Your real SleePO, its data and settings are untouched."
    className="hidden items-center rounded-full border border-accent bg-accent/15 px-2.5 py-1 text-[12px] font-medium text-ink no-underline hover:bg-accent sm:inline-flex">Demo copy</Link>
}

function SetupBar() {
  const meta = useQuery({ queryKey: ['meta'], queryFn: api.meta, staleTime: 60_000 })
  const p = meta.data?.profile
  if (!p || (p.full_name && p.emails.length)) return null
  return <a href="#/welcome?step=connect" className="mb-3 block border border-line bg-panel px-3 py-2 text-[13px]">SleePO does not know who you are yet, so it cannot tell your mail and meetings from anyone else’s. <b className="underline decoration-accent decoration-2 underline-offset-2">Finish setting up</b></a>
}

export function Layout({ children }: { children?: ReactNode }) {
  useNavRecorder()
  useBackKey()
  const qc = useQueryClient()
  const live = useLive(qc)
  const path = useRouterState({ select: (s) => s.location.pathname })
  const search = useRouterState({ select: (s) => s.location.search as Record<string, unknown> })
  const [menu, setMenu] = useState(false)
  const crumbs = useCrumbs(path, search)
  const section = useSection(path)
  const side = section.open ? 'md:ml-[300px]' : 'md:ml-[80px]'
  useEffect(() => { setMenu(false) }, [path])
  const page = crumbs.length > 1 ? crumbs[crumbs.length - 1].label : 'Actions'
  useEffect(() => { document.title = `${page} · ${APP}` }, [page])
  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement
      if (e.metaKey || e.ctrlKey || e.altKey || /INPUT|TEXTAREA|SELECT/.test(t.tagName) || t.isContentEditable) return
      if (e.key === '/') { e.preventDefault(); document.getElementById('globalsearch')?.focus() }
    }
    window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k)
  }, [])
  return (
    <ChatProvider>
      <div className="min-h-screen pt-12">
        {/* for the keyboard and a screen reader (23 Dec 2026): straight to the page, and the page's name when it changes. A button, not a
            link: the address after the # is the app's own page */}
        <button onClick={() => document.getElementById('main')?.focus()} className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-2 focus:z-[110] focus:rounded-full focus:bg-ink focus:px-4 focus:py-1.5 focus:text-[13px] focus:font-medium focus:text-bg">Skip to the page</button>
        <div aria-live="polite" className="sr-only">{page}</div>
        <header className="fixed inset-x-0 top-0 z-40 grid h-12 grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-3 border-b border-line bg-panel px-3 md:grid-cols-[1fr_minmax(0,560px)_1fr] md:px-4">
          <div className="flex items-center gap-3"><button className="grid size-8 place-items-center rounded-full text-ink2 hover:bg-panel2 hover:text-ink md:hidden" aria-label="Menu" aria-expanded={menu} aria-controls="sidebar" onClick={() => setMenu(!menu)}><Menu size={16} aria-hidden /></button>
          <Link to="/" className="flex shrink-0 items-center gap-2 text-ink no-underline">
            <Logo size={28} className="shrink-0" />
            <span className="hidden font-brand text-[16px] font-semibold tracking-[-0.02em] sm:inline">{APP}</span>
          </Link></div>
          <HeaderSearch />
          <div className="flex items-center justify-end gap-2">
            <DemoPill />
            <ThemeToggle />
            <LivePill />
            <RefreshButton live={live} />
            <AccountMenu />
          </div>
        </header>
        <div>
          {menu && <div className="fixed inset-0 top-12 z-20 bg-black/30 md:hidden" onClick={() => setMenu(false)} />}
          <aside id="sidebar" aria-label="Sidebar"
            className={cn('fixed bottom-0 left-0 top-12 z-30 border-r border-line bg-panel shadow-2xl md:z-20 md:flex md:shadow-none', menu ? 'flex' : 'hidden')}>
            <NavRail path={path} section={section} />
          </aside>
          {/^\/(inbox|messages|documents|assistant|live)(\/|$)/.test(path)
            // Mail-client pages, the Assistant and a live call fill the whole area beside the sidebar: their own panes scroll, the page does not.
            ? <main id="main" tabIndex={-1} className={cn('flex h-[calc(100dvh-3rem)] min-w-0 flex-col overflow-hidden', side)}><BackLine flush /><SetupBar />{children ?? <Outlet />}</main>
            // Meetings has no breadcrumb trail (Sam, 22 Oct 2026: superfluous; its toolbar is the top of the page). A transcript keeps it.
            // Meetings uses the width a wide window has (Sam, 22 Oct 2026): the mini calendar sits beside the grid
            // Meetings and the Explore graph are a fixed canvas with margins (Sam, 22 Oct 2026): the page does not scroll at all (no
            // fallback scroll either: a few pixels over made it bounce), the calendar or graph fills the window and scrolls inside
            // itself. Other pages are documents and scroll as a whole, without the rubber-band bounce (index.css).
            : <main id="main" tabIndex={-1} className={cn('min-w-0 px-3 pt-3 md:px-7 md:pt-4', /^\/(meetings|prep|explore\/graph)\/?$/.test(path) ? 'flex h-[calc(100dvh-3rem)] flex-col overflow-hidden pb-3 md:pb-4' : 'pb-24',
              /^\/(meetings|prep)\/?$/.test(path) ? 'max-w-[1800px]' : 'max-w-[1490px] md:max-w-[1240px]', side)}>{/^\/(account|settings)\/?$/.test(path) ? null : !/^\/(meetings|prep)\/?$/.test(path) ? <Breadcrumbs crumbs={crumbs} /> : <BackLine />}{/^\/settings\/?$/.test(path) ? null : <SetupBar />}{children ?? <Outlet />}</main>}
          <DocViewerHost />
          <ChatHost />
          <EntityPanelHost />
          <NoticeHost />
        </div>
      </div>
    </ChatProvider>
  )
}
