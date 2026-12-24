import { AlertTriangle, X } from 'lucide-react'
import { hush, useNotice } from '@/lib/notice'
import { cn } from '@/lib/util'

// What lib/notice.ts has to say, at the bottom of the page and clear of the assistant's button. Read out by a screen reader.
export function NoticeHost() {
  const x = useNotice()
  return (
    <div role={x?.bad ? 'alert' : 'status'} className="pointer-events-none fixed inset-x-0 bottom-5 z-[95] flex justify-center px-4">
      {x && (
        <div key={x.id} className={cn('pointer-events-auto flex max-w-[min(560px,calc(100vw-7rem))] items-center gap-3 rounded-full border bg-panel py-2 pl-4 pr-2 text-[13px] text-ink shadow-lg', x.bad ? 'border-hot' : 'border-line')}>
          {x.bad && <AlertTriangle size={15} aria-hidden className="shrink-0 text-hot" />}
          <span className="min-w-0">{x.text}</span>
          {x.action && <button onClick={() => { const run = x.action!.run; hush(); run() }} className="shrink-0 rounded-full bg-accent px-3 py-1 text-[12.5px] font-medium text-onaccent hover:brightness-95">{x.action.label}</button>}
          <button onClick={hush} aria-label="Dismiss" className="grid size-7 shrink-0 place-items-center rounded-full text-ink2 hover:bg-panel2 hover:text-ink"><X size={14} aria-hidden /></button>
        </div>)}
    </div>
  )
}
