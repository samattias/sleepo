// What Sam uses in SleePO (23 Dec 2026: "tracks how I use the app, what I click, which pages I use"; assist/usage.py keeps it,
// on this Mac only, and `assist.cli usage` reports it). One listener for the whole app: no page has to do anything.
// It notes pages opened and the time in front of them, clicks on controls, shortcuts, requests made by an action, clicks where
// nothing is clickable, and which controls were on screen. It never reads a field or what was typed. A control is sent by its
// name; the server keeps the name only when it is written in the app's own code, so names of people and subjects are dropped.
// Not recorded: clicks made by scripts, and Claude's own browser, so testing does not count (sessionStorage usage-test = 1
// records there, for testing this file).
type Ev = { k: 'view' | 'time' | 'click' | 'miss' | 'key' | 'do'; t: number; p: string; a?: string; n?: string[] | string; to?: string; ms?: number; m?: string; u?: string; s?: number }
type Shown = { p: string; a: string; n: string[] }

const CONTROL = 'button, a[href], [role="button"], [role="tab"], [role="radio"], [role="menuitem"], [role="option"], [role="switch"], select, summary, input[type="checkbox"], input[type="radio"]'
const FIELD = 'input, textarea, [contenteditable="true"]'
const SEND = 15_000, TICK = 5_000, AWAY = 60_000

let events: Ev[] = [], shown: Shown[] = [], had = new Set<string>()
let page = '', away = 0, acted = 0, off = false, scan: ReturnType<typeof setTimeout> | undefined
const visit = Math.random().toString(36).slice(2, 12)
const send = window.fetch.bind(window)

const cut = (s: string | null | undefined) => (s ?? '').replace(/\s+/g, ' ').trim().slice(0, 90)
function words(el: Element) {   // the first words in it: a control's own name, or a row's first cell (which the server drops)
  const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT)
  while (w.nextNode()) { const t = cut(w.currentNode.nodeValue); if (/\p{L}{2}/u.test(t)) return t }
  return ''
}
const names = (el: Element) => [el.getAttribute('data-track'), el.getAttribute('aria-label'), words(el) || el.closest('label')?.textContent, el.getAttribute('title')].map(cut).filter(Boolean)
function area(el: Element) { return cut(el.parentElement?.closest('[role="dialog"][aria-label], [role="menu"][aria-label], aside[aria-label], nav[aria-label], section[aria-label], form[aria-label], [data-area]')?.getAttribute('aria-label')) }
const add = (e: Omit<Ev, 't' | 'p'>) => { if (events.length < 400) events.push({ ...e, t: Date.now(), p: page }) }

function onScreen(ms: number) {
  clearTimeout(scan)
  scan = setTimeout(() => {
    if (document.hidden || off) return
    for (const el of document.querySelectorAll(CONTROL)) {
      if (shown.length >= 600) break
      if (!el.getClientRects().length) continue   // not on this size of window
      const n = names(el), a = area(el), key = `${a}|${(n[0] ?? '').split(':')[0]}|${n[n.length - 1] ?? ''}`
      if (!n.length || had.has(key)) continue
      had.add(key); shown.push({ p: page, a, n })
    }
  }, ms)
}

function flush(keepalive = false) {
  if (off || !(events.length || shown.length)) return
  const now = Date.now()
  // a browser allows 64 KB for a request that outlives its page: what was on screen can wait
  const body = JSON.stringify({ visit, events: events.map(({ t, ...e }) => ({ ...e, at: now - t })), shown: keepalive ? [] : shown })
  events = []; if (!keepalive) shown = []
  send('/api/usage', { method: 'POST', keepalive, headers: { 'Content-Type': 'application/json' }, body })
    .then((r) => (r.ok ? r.json() : null)).then((r) => { if (r?.on === false) off = true }).catch(() => { /* the server is restarting: these few are lost */ })
}

export function usageSwitched(on: boolean) { off = !on; events = []; shown = []; had = new Set() }

export function startUsage(onPage: (fn: () => void) => void) {
  let test = false
  try { test = sessionStorage.getItem('usage-test') === '1' } catch { /* storage off */ }
  if ((/Claude\//.test(navigator.userAgent) || navigator.webdriver) && !test) return
  const here = () => {
    const p = location.hash.slice(1).split('?')[0] || '/'
    if (p === page) return
    page = p; had = new Set(); add({ k: 'view' }); onScreen(3000)
  }
  here(); onPage(here)

  const active = () => { away = Date.now() }
  active()
  for (const e of ['pointermove', 'wheel', 'keydown', 'pointerdown']) addEventListener(e, active, { passive: true, capture: true })
  setInterval(() => { if (!document.hidden && document.hasFocus() && Date.now() - away < AWAY) {
    const last = events[events.length - 1]
    if (last?.k === 'time' && last.p === page) last.ms! += TICK; else add({ k: 'time', ms: TICK })
  } }, TICK)
  setInterval(flush, SEND)
  document.addEventListener('visibilitychange', () => { if (document.hidden) flush(true) })
  addEventListener('pagehide', () => flush(true))

  addEventListener('click', (e) => {
    const t = e.target as Element | null
    if (!e.isTrusted || !t?.closest || e.detail === 0 && !t.closest(CONTROL)) return   // detail 0: Enter or Space on a control still counts
    acted = Date.now()
    const el = t.closest(CONTROL), field = el ? null : t.closest(FIELD)
    if (el) {
      const to = el.getAttribute('href')?.match(/^\/?#(\/[^?]*)/)?.[1]
      add({ k: 'click', a: area(el), n: names(el), to })
    } else if (field) add({ k: 'click', a: area(field), n: [field.getAttribute('aria-label'), field.getAttribute('placeholder')].map(cut).filter(Boolean) })
    else if (getComputedStyle(t).cursor === 'pointer') add({ k: 'click', a: area(t), n: [] })
    else if (!getSelection()?.toString()) add({ k: 'miss', a: area(t) })
    onScreen(1500)
  }, true)

  addEventListener('keydown', (e) => {
    if (!e.isTrusted || e.repeat) return
    acted = Date.now()
    const typing = (e.target as Element | null)?.closest?.(FIELD + ', select')
    const mod = e.metaKey || e.ctrlKey
    if (mod ? !/^([kj/]|Enter)$/.test(e.key) : typing || e.altKey || !/^[!-~]$/.test(e.key)) return   // never what is typed
    add({ k: 'key', n: (mod ? '⌘' : '') + e.key })
    onScreen(1500)
  }, true)

  // what an action asked of the server: only the kind of request and whether it worked, never what was in it
  window.fetch = async (input, init) => {
    const m = (init?.method ?? 'GET').toUpperCase(), u = typeof input === 'string' ? input : input instanceof URL ? input.pathname : input.url
    if (m === 'GET' || !u.startsWith('/api/') || Date.now() - acted > 2000) return send(input, init)
    const t0 = Date.now()
    const note = (s: number) => add({ k: 'do', m, u: u.split('?')[0], s, ms: Date.now() - t0 })
    try { const r = await send(input, init); note(r.status); return r } catch (e) { note(599); throw e }
  }
}
