// What Sam asked of a draft (Sam, 26 Nov 2026: "if I write something and click revise or write new, I can't see what I've
// written ... I kind of want to be able to pick up the conversation again in the assistant"). Every request typed under a draft
// (Draft the reply, Revise, Write new; in Drafts, Write it) is a question in the draft's own Ask SleePO conversation, kept in the
// background without opening the chat (assist/draft_chat.py). Here, just above the box he typed in: his requests as his
// bubbles, newest last, each with what came of it, and Continue in Ask SleePO, which opens that conversation with everything
// in it (his edits on screen kept first; the floating button does the same, Sam, 8 Dec 2026). Questions he asked in the chat
// itself show too, "Revised in Ask SleePO" when the chat wrote a new version. Used by the Inbox composer
// (views/inbox/composer.tsx) and Drafts (views/inbox/drafts.tsx).
import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { RefreshCw } from 'lucide-react'
import { api, type DraftRequest, type DraftShown } from '@/lib/api'
import { dayTime } from '@/lib/time'
import { cn } from '@/lib/util'
import { openChatThread } from '@/components/Chat'
import { Logo } from './Logo'

export type PendingAsk = { words: string; how: DraftRequest['how'] }
const key = (ref: string) => ['draftChat', ref]
const SHOWN = 3   // the newest requests on view; the rest folded

export function useDraftChat(ref: string) {
  return useQuery({ queryKey: key(ref), queryFn: () => api.draftConversation(ref),
    refetchInterval: (q) => (q.state.data?.items.some((x) => x.state === 'running') ? 3000 : false) })
}
// after a request is sent or its draft comes back: the list read again
export function useDraftChatRefresh(ref: string) {
  const qc = useQueryClient()
  return () => qc.invalidateQueries({ queryKey: key(ref) })
}

const WAIT: Record<string, string> = { revise: 'Revising…', fresh: 'Writing a new one…', draft: 'Writing…', chat: 'Answering in Ask SleePO…' }
function said(r: DraftRequest | (PendingAsk & { where?: string })) {
  if (r.words) return r.words
  return r.how === 'fresh' ? 'Write a new one' : r.how === 'draft' ? 'Write it' : '…'
}
function outcome(r: DraftRequest) {
  const at = r.at ? ` · ${dayTime(r.at)}` : ''
  const chat = r.where === 'chat'
  switch (r.state) {
    case 'revised': return `Revised${chat ? ' in Ask SleePO' : ''}${at}`
    case 'new': return `${r.how === 'fresh' ? 'Wrote a new one' : 'Written'}${at}`
    case 'unchanged': return `Little to change: say more precisely${at}`
    case 'answered': return `Answered in Ask SleePO${at}`
    case 'error': return `Failed: ${r.error || 'no draft came back'}`
    case 'stopped': return chat ? 'Stopped before the answer came' : 'Stopped before it finished'
    default: return ''
  }
}

export function DraftTalk({ draft, pending, shown, mode, chatButton = true, className }: {
  draft: string                       // reply:<email id> | draft:<id> | step:<step id>-<index> (assist/draft_chat.py)
  pending?: PendingAsk | null         // just sent, before the server lists it
  shown?: () => DraftShown            // the draft on screen, so his own edits go with him into the chat
  mode?: string
  chatButton?: boolean                // false where the page has its own Continue in chat (Drafts' box)
  className?: string
}) {
  const q = useDraftChat(draft)
  const [all, setAll] = useState(false)
  const [opening, setOpening] = useState(false)
  const [err, setErr] = useState('')
  const items = q.data?.items ?? []
  const last = items[items.length - 1]
  const listed = !!pending && !!last && last.state === 'running' && last.words === pending.words
  const rows: (DraftRequest | (PendingAsk & { id: number; state: 'running'; where: string; at: string; error: string }))[] =
    [...items, ...(pending && !listed ? [{ ...pending, id: -1, state: 'running' as const, where: 'here', at: '', error: '' }] : [])]
  if (!rows.length) return null
  const view = all ? rows : rows.slice(-SHOWN)
  const open = async () => {
    setOpening(true); setErr('')
    try { const { thread } = await api.draftConversationOpen(draft, shown?.() ?? { body: '' }, mode); openChatThread(thread) }
    catch (e) { setErr(String(e instanceof Error ? e.message : e)) }
    setOpening(false)
  }
  return (
    <section aria-label="What you asked of this draft" className={cn('px-1', className)}>
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[12px] text-ink3">
        <span className="font-medium text-ink2">You asked</span>
        {rows.length > SHOWN && <button onClick={() => setAll(!all)} aria-expanded={all} className="underline decoration-line underline-offset-2 hover:text-ink">
          {all ? 'Show the latest only' : `${rows.length - SHOWN} earlier`}</button>}
        {chatButton && <button onClick={() => void open()} disabled={opening}
          title="Open this conversation in Ask SleePO: your requests, every version of the draft, and the email it answers. Pick up from there."
          className="ml-auto inline-flex items-center gap-1.5 rounded-full border border-line bg-bg py-0.5 pl-1 pr-2.5 text-[12px] font-medium text-ink transition-colors hover:border-ink disabled:opacity-60">
          {opening ? <RefreshCw size={12} className="mx-[3px] animate-spin" aria-hidden /> : <Logo size={18} className="rounded-full" />}Continue in Ask SleePO</button>}
      </div>
      <ol className="mt-1.5 flex flex-col items-end gap-1.5">
        {view.map((r) => {
          const out = r.state === 'running' ? '' : outcome(r as DraftRequest)
          return (
            <li key={r.id} className="flex max-w-[85%] flex-col items-end">
              <div className="whitespace-pre-wrap break-words rounded-[16px] rounded-br-md bg-accentbg px-3 py-1.5 text-[13px] leading-snug text-ink">
                <span className="sr-only">You: </span>{said(r)}</div>
              <div className={cn('mt-0.5 flex items-center gap-1 pr-1 text-[11.5px]', r.state === 'error' || r.state === 'unchanged' ? 'text-hot' : 'text-ink3')}>
                {r.state === 'running'
                  ? <><RefreshCw size={11} className="animate-spin motion-reduce:animate-none" aria-hidden />{WAIT[r.how] ?? 'Writing…'}</>
                  : out}
              </div>
            </li>)
        })}
      </ol>
      {err && <div role="alert" className="mt-1 text-[12px] text-hot">{err}</div>}
    </section>
  )
}

// his revise requests since the last fresh start, oldest first: what the next revision is told he asked before (assist/revise.py)
export function asksSinceFresh(items: DraftRequest[]) {
  const out: string[] = []
  for (const r of items) {
    if (r.where === 'chat') continue
    if (r.how !== 'revise') { out.length = 0; continue }
    if (r.words && (r.state === 'revised' || r.state === 'unchanged')) out.push(r.words)
  }
  return out.slice(-5)
}
