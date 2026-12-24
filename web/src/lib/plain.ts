// What went wrong, in words a person can use (24 Dec 2026). The server's own sentences pass through; a status code, a request
// path or the browser's "Failed to fetch" become plain words. No imports, so node's own test runner reads it (tests/).
export function plain(e: unknown): string {
  const raw = (e instanceof Error ? e.message : typeof e === 'string' ? e : '').replace(/^(Error|TypeError): /, '').trim()
  if (!raw || /^(failed to fetch|load failed|networkerror)/i.test(raw)) return 'SleePO is not answering. It may be restarting: try again in a few seconds.'
  const code = /^(\d{3})\b/.exec(raw)?.[1]
  if (code === '404') return 'It is no longer in SleePO.'
  if (code === '409' || code === '423') return raw.slice(3).replace(/^\s*\/api\S*/, '').trim() || 'SleePO is busy with it already: try again in a moment.'
  if (code || /^(internal server error|bad gateway|service unavailable)$/i.test(raw)) return 'Something went wrong in SleePO. Try again.'
  if (/database is locked/i.test(raw)) return 'SleePO is busy saving something else. Try again in a moment.'
  const one = raw.replace(/\s+/g, ' ')
  return one.length > 200 ? `${one.slice(0, 199)}…` : one
}
/** The answer was a refusal (no such thing, not allowed), not a server that is away: asking again would not help. */
export const refused = (e: unknown) => /^4\d\d\b/.test(e instanceof Error ? e.message : String(e))
/** A request stopped on purpose (leaving a page, a newer one took over): nothing to report. */
export const stopped = (e: unknown) => /^(AbortError|CancelledError|SilentError)$/.test((e as Error | undefined)?.name ?? '') || !!(e && typeof e === 'object' && ('silent' in e || 'revert' in e))
