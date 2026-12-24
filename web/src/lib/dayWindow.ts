// Draw only the part of a long list grouped by day that is near the screen (Sam, 23 Dec 2026: "Speed up the Inbox": it drew all
// 1,008 emails, 19,000 elements, so every click, j and search letter re-drew them all). Whole days come and go; a day that is
// not drawn keeps its place as an empty box of its height, so the scroll position and the scrollbar stay right. What is drawn is
// worked out from the boxes themselves, so rows may have any height; ROW is only the guess for a day never drawn yet.
import { useCallback, useLayoutEffect, useRef, useState, type RefObject } from 'react'
import { flushSync } from 'react-dom'

const ROW = 61, HEAD = 27, MARGIN = 900   // px drawn above and below what shows

// The days within `margin` of the view. boxes: each day's top and height, in order.
export function near(boxes: { day: string; top: number; height: number }[], from: number, height: number, margin = MARGIN): string[] {
  return boxes.filter((b) => b.top + b.height > from - margin && b.top < from + height + margin).map((b) => b.day)
}

export function useDayWindow(scroller: RefObject<HTMLElement | null>, days: { day: string; count: number }[]) {
  const boxes = useRef(new Map<string, HTMLElement>())
  const heights = useRef(new Map<string, { n: number; h: number }>())   // as last drawn, with that many rows
  const [live, setLive] = useState<ReadonlySet<string>>(() => {          // the first screen, before anything is measured
    const s = new Set<string>(); let n = 0
    for (const d of days) { s.add(d.day); n += d.count; if (n > 30) break }
    return s
  })
  const at = useRef(live); at.current = live
  const list = useRef(days); list.current = days

  const held = useRef<string | null>(null)   // a day being scrolled to: not near the screen yet, and must not go before it is

  const measure = useCallback(() => {
    const el = scroller.current
    if (!el) return
    const all: { day: string; top: number; height: number }[] = []
    for (const d of list.current) {
      const b = boxes.current.get(d.day)
      if (!b) continue
      const h = b.offsetHeight
      if (at.current.has(d.day)) heights.current.set(d.day, { n: d.count, h })
      all.push({ day: d.day, top: b.offsetTop, height: h })
    }
    const next = new Set(near(all, el.scrollTop, el.clientHeight))
    if (held.current) next.add(held.current)
    // the row the keyboard is on stays, however far the list is scrolled: taking it away would drop the focus
    const f = document.activeElement
    if (f && el.contains(f)) for (const [day, b] of boxes.current) if (b.contains(f)) next.add(day)
    if (next.size !== at.current.size || [...next].some((d) => !at.current.has(d))) { at.current = next; setLive(next) }
  }, [scroller])

  useLayoutEffect(() => { measure() })   // new mail, another filter, a thread opened: before the screen is painted
  useLayoutEffect(() => {
    const el = scroller.current
    if (!el) return
    const on = () => flushSync(measure)   // within the frame that scrolled, so a fast scroll shows no empty day
    el.addEventListener('scroll', on, { passive: true })
    const ro = new ResizeObserver(() => measure())
    ro.observe(el)
    return () => { el.removeEventListener('scroll', on); ro.disconnect() }
  }, [scroller, measure])

  const box = (day: string, count: number) => {
    const known = heights.current.get(day)
    return { ref: (b: HTMLElement | null) => { if (b) boxes.current.set(day, b); else boxes.current.delete(day) },
      style: live.has(day) ? undefined : { height: known?.n === count ? known.h : HEAD + ROW * count } }
  }
  // draws a day at once and holds it while `go` scrolls to one of its rows
  const reach = useCallback((day: string, go: () => void) => {
    held.current = day
    if (!at.current.has(day)) flushSync(() => { const n = new Set(at.current).add(day); at.current = n; setLive(n) })
    go()
    held.current = null
    measure()
  }, [measure])
  return { live, box, reach }
}
