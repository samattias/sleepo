import { useSyncExternalStore } from 'react'
import { plain, stopped } from './plain'

// One line at the bottom of the page for what the user has to know wherever they are (24 Dec 2026): something they clicked did
// not work, or a new version is waiting. Until then 48 buttons failed without a word. main.tsx reports every failed save here
// (a mutation that shows its own error says so with `meta: { quiet: true }`); components/Notice.tsx draws it.
export type Notice = { id: number; text: string; bad?: boolean; action?: { label: string; run: () => void }; stay?: boolean }
let now: Notice | null = null
let n = 0
let t: ReturnType<typeof setTimeout> | undefined
const subs = new Set<() => void>()
const tell = () => subs.forEach((f) => f())
const set = (x: Notice | null) => { now = x; tell() }

export function say(text: string, o: Omit<Notice, 'id' | 'text'> = {}) {
  if (now?.text === text) return   // on screen already (a failed save can be reported twice)
  clearTimeout(t)
  const waiting = now?.stay && !o.stay ? now : null   // a standing notice comes back after a passing one
  const x: Notice = { id: ++n, text, ...o }
  set(x)
  if (!o.stay) t = setTimeout(() => { if (now?.id === x.id) set(waiting) }, o.bad ? 9000 : 6000)
}
export const hush = () => { clearTimeout(t); set(null) }
/** Something the user asked for did not work. */
export const failed = (e: unknown, what = 'That did not work.') => { if (!stopped(e)) say(`${what} ${plain(e)}`, { bad: true }) }
/** What was just taken away, with Undo: every removal in the app says it this way (24 Dec 2026). */
export const removed = (text: string, undo: () => Promise<unknown>, after?: () => void) =>
  say(text, { action: { label: 'Undo', run: () => { undo().then(() => after?.()).catch((e) => failed(e, 'It could not be put back.')) } } })
/** A title short enough for a notice. */
export const short = (s: string, n = 60) => (s.length > n ? `${s.slice(0, n - 1).trimEnd()}…` : s)
export const useNotice = () => useSyncExternalStore((f) => { subs.add(f); return () => { subs.delete(f) } }, () => now)
