// Keeps what Sam types a moment after he stops, and at once when he leaves (23 Dec 2026: every draft editor cancelled its
// waiting save on leaving, so the last edit was lost if he moved on within a second). Leaving is the editor closing (another
// email, another page) or the tab closing or reloading; saves made while the page goes away are sent with keepalive (lib/api.ts).
import { useEffect, useMemo, useRef } from 'react'

export type SaveSoon = { later: (save: () => void) => void; flush: () => void; cancel: () => void }

export function saveSoon(ms: number): SaveSoon {
  let timer: ReturnType<typeof setTimeout> | undefined
  let waiting: (() => void) | null = null
  const cancel = () => { clearTimeout(timer); waiting = null }
  const flush = () => { const f = waiting; cancel(); f?.() }
  return { later: (save) => { clearTimeout(timer); waiting = save; timer = setTimeout(flush, ms) }, flush, cancel }
}

export function useSaveSoon(ms: number): SaveSoon {
  const s = useMemo(() => saveSoon(ms), [ms])
  const cur = useRef(s)
  cur.current = s
  useEffect(() => {
    const go = () => cur.current.flush()
    window.addEventListener('pagehide', go)
    return () => { window.removeEventListener('pagehide', go); go() }
  }, [])
  return s
}
