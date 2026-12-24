// Keyboard and screen-reader behaviour shared by every page (23 Dec 2026), so no page writes its own:
// useModal for a panel or pop-up that covers the page, installKeys for arrow keys in switches, tabs and menus.
import { useEffect, useRef, type RefObject } from 'react'

const FOCUS = 'a[href],button:not([disabled]),input:not([disabled]):not([type=hidden]),textarea:not([disabled]),select:not([disabled]),summary,iframe,[tabindex]:not([tabindex="-1"])'
const inside = (el: HTMLElement) => [...el.querySelectorAll<HTMLElement>(FOCUS)].filter((x) => x.getClientRects().length > 0 && !x.closest('[inert]'))

// The panels on screen, the one on top last: only that one holds the Tab key and answers Escape.
const open: { el: () => HTMLElement | null; close: () => void }[] = []

/** A panel covers the page: single-key shortcuts of the page behind it (t, e, j…) must not run. */
export const modalOpen = () => open.length > 0

/** While `on`: focus moves into the panel, Tab stays inside it, Escape closes it (only the one on top), and closing puts
 *  focus back where it was. Give the panel role="dialog", aria-modal="true" and tabIndex={-1}. Ask SleePO can sit over a
 *  panel, so focus there is left alone. */
export function useModal(ref: RefObject<HTMLElement | null>, on: boolean, close: () => void) {
  const last = useRef(close)
  useEffect(() => { last.current = close })
  useEffect(() => {
    if (!on) return
    const was = document.activeElement as HTMLElement | null
    const me = { el: () => ref.current, close: () => last.current() }
    open.push(me)
    if (!ref.current?.contains(was)) ref.current?.focus({ preventScroll: true })
    return () => {
      open.splice(open.indexOf(me), 1)
      const at = document.activeElement
      if ((!at || at === document.body) && was?.isConnected) was.focus({ preventScroll: true })
    }
  }, [on, ref])
}

function modalKeys(e: KeyboardEvent) {
  const top = open[open.length - 1], el = top?.el(), at = document.activeElement as HTMLElement | null
  if (!el || at?.closest('[data-chat-panel]')) return false
  if (e.key === 'Escape') {
    if (el.querySelector('[role="menu"]')) return false   // a menu inside it closes first
    e.preventDefault(); top.close(); return true
  }
  if (e.key !== 'Tab') return false
  const all = inside(el), first = all[0], end = all[all.length - 1]
  if (!first) { e.preventDefault(); return true }
  const out = !el.contains(at) || at === el
  if (e.shiftKey ? out || at === first : out ? at !== el : at === end) { e.preventDefault(); (e.shiftKey ? end : first).focus(); return true }
  return false
}

// Arrow keys move through a switch (role=radio), tabs (role=tab) and a menu (role=menuitem), as every other app does.
// Not after a click with the mouse: on Meetings the arrows then still mean the previous and next week.
const GROUP: Record<string, string> = { radio: 'radiogroup', tab: 'tablist', menuitem: 'menu' }
let mouse = false
const items = (group: Element, role: string) => [...group.querySelectorAll<HTMLElement>(`[role="${role}"]`)].filter((x) => !x.matches(':disabled') && x.getClientRects().length > 0)
const trigger = (at: Element | null) => at?.closest<HTMLElement>('[aria-haspopup="menu"], [aria-haspopup="dialog"]')

export function installKeys() {
  addEventListener('pointerdown', () => { mouse = true }, true)
  addEventListener('keydown', (e) => { if (e.key === 'Tab') mouse = false }, true)
  document.addEventListener('keydown', (e) => {
    if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey) return
    if (modalKeys(e)) { e.stopPropagation(); return }
    const at = document.activeElement as HTMLElement | null
    if (e.key === 'Escape') {   // a menu or drop-down closes by itself; focus goes back to the button that opened it
      const pop = at?.closest('[role="menu"], [role="dialog"]:not([aria-modal]):not([data-chat-panel])')
      const back = pop?.parentElement && [...pop.parentElement.children].map((x) => trigger(x)).find(Boolean)
      if (back) requestAnimationFrame(() => back.focus())
      return
    }
    if (trigger(at)?.getAttribute('aria-haspopup') === 'menu' && /^(Enter| |ArrowDown)$/.test(e.key)) {   // opened by keyboard: start on its first item
      const b = trigger(at)!
      if (e.key === 'ArrowDown') { e.preventDefault(); if (b.getAttribute('aria-expanded') !== 'true') b.click() }
      setTimeout(() => { const m = b.parentElement?.querySelector('[role="menu"]'); if (m) items(m, 'menuitem')[0]?.focus() }, 60)
      return
    }
    const role = at?.getAttribute('role') ?? '', group = GROUP[role] && at!.closest(`[role="${GROUP[role]}"]`)
    if (!group || (mouse && role !== 'menuitem')) return
    const step = e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : e.key === 'ArrowLeft' || e.key === 'ArrowUp' ? -1 : 0
    if (!step && e.key !== 'Home' && e.key !== 'End') return
    if (role === 'menuitem' ? /Left|Right/.test(e.key) : role === 'tab' && /Up|Down/.test(e.key)) return
    const all = items(group, role), i = all.indexOf(at!)
    const to = all[e.key === 'Home' ? 0 : e.key === 'End' ? all.length - 1 : (i + step + all.length) % all.length]
    if (!to) return
    e.preventDefault(); e.stopPropagation()
    to.focus()
    if (role !== 'menuitem') to.click()
  })
}
