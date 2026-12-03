// Translate to English (Sam, 1 Dec 2026: "For emails that are in a non-English language, I want a little button that I can
// click to translate it into English, so I can read it in English"). Each message of an open email that reads as another
// language (lib/lang.ts, a guess in code: nothing runs until he clicks) gets one quiet line above it: the language and a small
// Translate to English. The click sends that message's own text to the server (assist/translate.py), which answers at once
// when it translated that text before, else runs a short job (about 10 s); the English then shows in place of the message,
// with Show original. A message he translated opens translated the next time (remembered in this browser), from the server's
// copy, kept a week. Nothing is sent.
import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { Languages, RefreshCw } from 'lucide-react'
import { api, type Translation } from '@/lib/api'
import { notEnglish } from '@/lib/lang'
import { useJob } from '@/lib/useJob'
import { usePersisted } from '@/lib/util'
import { btnClass } from '@/components/ui'
import { PlainText } from '@/components/PlainText'

const english = (t: Translation | null) => !!t && /^english\b/i.test(t.lang)
const same = (a?: string, b?: string) => (a ?? '').replace(/^((re|fw|fwd|aw|tr|wg)\s*:\s*)+/i, '').trim().toLowerCase() === (b ?? '').replace(/^((re|fw|fwd|aw|tr|wg)\s*:\s*)+/i, '').trim().toLowerCase()

export function Translatable({ mailId, part, text, subject, children }: { mailId: number; part: string; text: string; subject?: string; children: ReactNode }) {
  const guess = useMemo(() => notEnglish(text), [text])
  const [on, setOn] = usePersisted<boolean>(`assist-translated-${mailId}-${part}`, false)
  const [tr, setTr] = useState<Translation | null>(null)
  const [asking, setAsking] = useState(false)
  const [err, setErr] = useState('')
  const got = (t: Translation) => { setTr(t); if (english(t)) setOn(false) }
  const job = useJob(`assist-translate-job-${mailId}-${part}`, api.translateJob, {
    every: 1500, timeout: 6 * 60_000, onDone: (j) => j.translation && got(j.translation), onError: (m) => { setErr(m); setOn(false) } })
  const go = async () => {
    setErr(''); setOn(true)
    if (tr) return
    setAsking(true)
    try { const r = await api.translate(mailId, { text, subject }); if (r.translation) got(r.translation); else if (r.job) job.follow(r.job) }
    catch (e) { setErr(String(e instanceof Error ? e.message : e)); setOn(false) }
    setAsking(false)
  }
  // translated before: open in English straight away (the server's copy; a running translation is followed by useJob)
  useEffect(() => { if (guess && on && !tr && !job.jobId) go() }, []) // eslint-disable-line react-hooks/exhaustive-deps
  if (!guess) return <>{children}</>
  const shown = on && !!tr && !english(tr)
  const busy = job.busy || asking
  const from = tr && !english(tr) ? tr.lang || guess.name : guess.name
  return (
    <>
      <div className="mb-2.5 flex min-h-[22px] flex-wrap items-center gap-x-2 gap-y-1 text-[12px] text-ink2">
        {shown ? <>
          <Languages size={13} aria-hidden className="shrink-0 text-ink3" />
          <span>Translated from {from ?? 'another language'} by SleePO</span>
          <button onClick={() => setOn(false)} className={btnClass('outline', 'xs')}>Show original</button>
        </> : busy ? <>
          <RefreshCw size={12} aria-hidden className="shrink-0 animate-spin text-ink3" />
          <span role="status">Translating{from ? ` from ${from}` : ''} into English…</span>
        </> : english(tr) ? <span>SleePO found this message is already in English.</span> : <>
          <span>{from ? `Written in ${from}` : 'Not in English'}</span>
          <button onClick={go} className={btnClass('outline', 'xs')} title="SleePO translates this message into English for you to read. Nothing is sent">
            <Languages size={12} aria-hidden />Translate to English</button>
        </>}
        {err && !busy && <span role="alert" className="text-hot">Could not translate it: {err}</span>}
      </div>
      {shown ? <div lang="en">
        {tr.subject && subject && !same(tr.subject, subject) && <p className="mb-2 text-[13.5px]"><span className="text-ink3">Subject: </span>{tr.subject}</p>}
        <PlainText text={tr.text} />
        {tr.cut && <p className="mt-2 text-[12px] text-ink3">This message is long: only its first part was translated. Show original for the rest.</p>}
      </div> : children}
    </>
  )
}
