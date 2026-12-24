// Lets node's own test runner read the page's TypeScript as it is (no new packages): './plain' finds plain.ts, '@/x' finds src/x.
import { registerHooks } from 'node:module'
import { existsSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const src = new URL('../src/', import.meta.url)
// the helpers under test are plain functions; the hooks beside them in the same files are not run
const REACT = 'data:text/javascript,' + encodeURIComponent('const f = () => {}; export { f as useCallback, f as useEffect, f as useLayoutEffect, f as useMemo, f as useRef, '
  + 'f as useState, f as flushSync, f as useQuery, f as useQueryClient, f as useMutation }; export const useSyncExternalStore = (sub, get) => get()')
registerHooks({
  resolve(spec, ctx, next) {
    if (/^(react|react-dom|@tanstack\/react-query)$/.test(spec)) return { url: REACT, format: 'module', shortCircuit: true }
    const url = spec.startsWith('@/') ? new URL(spec.slice(2), src) : /^\.\.?\//.test(spec) && ctx.parentURL ? new URL(spec, ctx.parentURL) : null
    if (url && !existsSync(fileURLToPath(url))) for (const ext of ['.ts', '.tsx']) if (existsSync(fileURLToPath(url) + ext)) return next(url.href + ext, ctx)
    return next(url ? url.href : spec, ctx)
  },
})
