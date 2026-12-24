// Changing a draft email (Sam, 28 Oct 2026: "I click revise this draft and then it doesn't really change anything"). The pill
// under the draft card takes what should change (reviseActions); after a revision, RevisedStrip says what changed, with Draft /
// Changes and Undo; HeldVersion offers a version that came back while Sam was typing. Used by the Inbox reply composer, the
// Drafts editor and a task step's drafts (assist/revise.py on the server).
import { useState } from 'react'
import { ArrowUp, RotateCcw } from 'lucide-react'
import { cn } from '@/lib/util'
import { btnClass } from '@/components/ui'
import type { PillAction } from '@/components/AssistPill'

/** The pill's two actions under a draft (components/AssistPill.tsx), the same in the Inbox and in Drafts (24 Dec 2026; Drafts had an
 *  older box of its own): Revise changes the text on screen, Write new starts again. running: which one is at work. */
export const reviseActions = ({ busy, running, onRevise, onFresh, from = 'the thread' }: { busy: boolean; running: 'draft' | 'revise' | 'fresh' | null; onRevise: (ask: string) => void; onFresh: (ask: string) => void; from?: string }): PillAction[] => [
  { label: 'Revise', icon: ArrowUp, needsText: true, busy: busy && running !== 'fresh', disabled: busy, prompt: (t) => t, run: onRevise, tip: 'Revise: change this draft as you asked (Enter)' },
  { label: 'Write new', icon: RotateCcw, meta: true, busy: busy && running === 'fresh', disabled: busy, prompt: (t) => t, run: onFresh, tip: `Write new: start again from ${from}, with what you typed if anything (⌘Enter)` },
]
export const REVISING = 'Revising… 10 to 40 seconds, longer when it has to look something up'
export const WRITING_NEW = 'Writing a new one… usually 30 to 45 seconds'
export const WHAT_CHANGES = 'What should change? e.g. shorter and warmer, and say we need it by Friday'

// what the last revision did: its note, Draft / Changes, and Undo (back to the text before it)
// Sam changed the text while SleePO was writing (23 Dec 2026: the new version used to replace what he had typed): his stays,
// and the new version waits here. Using it can be undone.
export function HeldVersion({ text, onUse, onDrop, className }: { text: string; onUse: () => void; onDrop: () => void; className?: string }) {
  const [show, setShow] = useState(false)
  return (
    <div role="status" className={cn('mt-3 rounded-lg bg-panel2 px-3 py-1.5 text-[12.5px]', className)}>
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span className="min-w-0 flex-1 text-ink2"><span className="font-medium text-ink">Your text is kept.</span> You changed it while SleePO was writing.</span>
        <button onClick={() => setShow(!show)} aria-expanded={show} className={btnClass('ghost', 'xs')}>{show ? 'Hide' : 'Show'} the new version</button>
        <button onClick={onUse} className={btnClass('outline', 'xs')}>Use it</button>
        <button onClick={onDrop} className={btnClass('ghost', 'xs')}>Keep mine</button>
      </div>
      {show && <div className="mt-1.5 max-h-72 overflow-auto whitespace-pre-wrap rounded-md bg-panel px-3 py-2 text-[13px] leading-relaxed text-ink">{text}</div>}
    </div>
  )
}

export function RevisedStrip({ note, unchanged, showChanges, setShowChanges, onUndo, className }: {
  note: string; unchanged?: boolean; showChanges: boolean; setShowChanges: (v: boolean) => void; onUndo: () => void; className?: string }) {
  return (
    <div className={cn('mt-3 flex flex-wrap items-center gap-x-2 gap-y-1 rounded-lg bg-panel2 px-3 py-1.5 text-[12.5px]', className)}>
      <span className={cn('min-w-0 flex-1', unchanged ? 'text-hot' : 'text-ink2')}>
        {unchanged ? 'SleePO found little to change. Say more precisely what you want different.' : <><span className="font-medium text-ink">Revised.</span> {note}</>}</span>
      <div role="radiogroup" aria-label="Show" className="inline-flex shrink-0 rounded-full bg-panel p-0.5">
        {([[false, 'Draft'], [true, 'Changes']] as const).map(([k, l]) => <button key={l} role="radio" aria-checked={showChanges === k} onClick={() => setShowChanges(k)}
          className={cn('rounded-full px-2 py-0.5 text-[12px] transition-colors', showChanges === k ? 'bg-panel2 font-medium text-ink' : 'text-ink2 hover:text-ink')}>{l}</button>)}
      </div>
      <button onClick={onUndo} title="Back to the text before this revision" className="inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[12px] font-medium text-ink2 hover:bg-panel hover:text-ink">
        <RotateCcw size={12} aria-hidden />Undo</button>
    </div>
  )
}
