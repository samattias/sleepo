// Email parts for the Inbox: the email's files as cards and the sandboxed HTML body.
import { useEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { Download } from 'lucide-react'
import { api, type MailAttachment, type MailFull } from '@/lib/api'
import { cn } from '@/lib/util'
import { hasRemoteImages } from '@/lib/emailhtml'
import { FileIcon } from '@/components/FileIcon'
import { isTextName, viewText } from '@/components/DocViewer'
import { PlainText } from '@/components/PlainText'

const kb = (n: number) => (n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`)
const KIND: Record<string, string> = { ppt: 'PowerPoint', pptx: 'PowerPoint', doc: 'Word', docx: 'Word', xls: 'Excel', xlsx: 'Excel', csv: 'CSV', pdf: 'PDF',
  key: 'Keynote', pages: 'Pages', numbers: 'Numbers', vsdx: 'Visio', zip: 'Archive', eml: 'Email', msg: 'Email', ics: 'Invitation', html: 'Web page', htm: 'Web page' }
const extOf = (name: string) => (name.includes('.') ? name.split('.').pop()!.toLowerCase() : '')
const kindOf = (name: string) => KIND[extOf(name)] ?? (['png', 'jpg', 'jpeg', 'gif', 'webp', 'heic'].includes(extOf(name)) ? 'Image' : extOf(name).toUpperCase() || 'File')
// what Quick Look can draw a first page of (assist/previews.py QUICKLOOK, plus PDFs and pictures)
const THUMB = new Set(['pdf', 'png', 'jpg', 'jpeg', 'gif', 'webp', 'heic', 'doc', 'docx', 'ppt', 'pptx', 'xls', 'xlsx', 'csv', 'key', 'pages', 'numbers', 'rtf', 'txt'])

// An email's files as cards (Sam, 7 Dec 2026: "show the attachments to emails ... if a PowerPoint deck was attached ... it
// would show the deck or show the link, and I can click on it, and it would open ... in documents ... where I could preview
// it"). Each attachment shows its first page or slide (Quick Look, from the original Apple Mail holds; nothing is stored but
// the derived preview) and opens in Documents, which previews it; Download takes the original. Documents the email links to
// (SharePoint, OneDrive, a file on this Mac) sit beside them: one SleePO holds opens in Documents too, any other link opens
// where it lives.
export function EmailFiles({ mail, attachments, className }: { mail: number; attachments: MailAttachment[]; className?: string }) {
  // this email's own links only (own=1): no walk over the thread's other messages for each message shown
  const linked = useQuery({ queryKey: ['replyAttachments', mail, 'own'], queryFn: () => api.replyAttachments(mail, true), staleTime: 60_000 })
  const names = new Set(attachments.map((a) => a.name.toLowerCase()))
  const links = (linked.data ?? []).filter((x) => x.this_email && x.link && !x.added && !names.has(x.name.toLowerCase()) && x.share !== 'folder')
  if (!attachments.length && !links.length) return null
  return (
    <div className={cn('flex flex-wrap gap-2.5', className)} aria-label="Files in this email">
      {attachments.map((a) => <AttachmentCard key={a.id} mail={mail} a={a} />)}
      {links.map((x) => <LinkedCard key={x.link} name={x.name} doc={x.doc} link={x.link!} />)}
    </div>
  )
}

const card = 'relative flex w-[188px] flex-col overflow-hidden border border-line bg-panel text-ink no-underline transition-colors hover:border-ink'
const face = 'grid h-[92px] place-items-center overflow-hidden border-b border-line2 bg-panel2'

function Thumb({ src, name }: { src: string | null; name: string }) {
  const [ok, setOk] = useState(true)
  return <span className={face}>{src && ok
    ? <img src={src} alt="" loading="lazy" onError={() => setOk(false)} className="max-h-full max-w-full object-contain" />
    : <FileIcon name={name} size={34} />}</span>
}

function Label({ name, line }: { name: string; line: string }) {
  return <span className="flex items-center gap-2 px-2.5 py-2">
    <FileIcon name={name} size={16} className="shrink-0" />
    <span className="min-w-0"><span className="block truncate text-[12.5px] font-medium" title={name}>{name}</span>
      <span className="block truncate text-[12px] text-ink2">{line}</span></span></span>
}

export function AttachmentCard({ mail, a }: { mail: number; a: MailAttachment }) {
  if (a.is_inline) return <InlineCard mail={mail} a={a} />
  // a text or Markdown file reads in the pop-up, rendered (never Quick Look's raw text), as a DocChip of it does
  if (isTextName(a.name) && a.has_text) return (
    <button type="button" className={cn(card, 'text-left')} title={`${a.name}\nRead it in SleePO`}
      onClick={() => viewText({ title: a.name, sub: 'Email attachment', textUrl: `/api/mail/${mail}/attachments/${a.id}`, md: !/\.(txt|text)$/i.test(a.name) })}>
      <Thumb src={null} name={a.name} /><Label name={a.name} line={[kindOf(a.name), a.size ? kb(a.size) : ''].filter(Boolean).join(' · ')} />
    </button>)
  const ext = extOf(a.name)
  const thumb = a.original && THUMB.has(ext) ? `/api/preview/ma-${a.id}/thumb.png?s=320` : null
  const line = [kindOf(a.name), a.size ? kb(a.size) : '', !a.original && !a.on_disk ? (a.has_text ? 'text only' : 'not downloaded') : ''].filter(Boolean).join(' · ')
  return (
    <div className="group/card relative">
      <Link to="/documents" search={{ open: `ma-${a.id}` }} className={card} title={`${a.name}\nOpens in Documents${a.original ? ', with a preview' : ''}`}>
        <Thumb src={thumb} name={a.name} /><Label name={a.name} line={line} />
      </Link>
      {(a.original || a.on_disk) && <a href={`/api/mail/${mail}/attachments/${a.id}?${a.on_disk ? '' : 'file=1&'}download=1`} title="Download the file" aria-label={`Download ${a.name}`}
        className="absolute right-1.5 top-1.5 grid size-7 place-items-center rounded-full border border-line bg-panel text-ink opacity-0 shadow-sm transition-opacity hover:bg-accent hover:text-onaccent focus-visible:opacity-100 group-hover/card:opacity-100">
        <Download size={13} aria-hidden /></a>}
    </div>
  )
}

// A picture sent inside the email that its text body does not show (mail pulled through Microsoft 365). Documents does not
// list these, so the card opens the picture itself, read from Apple Mail by its Content-ID (assist/routes/mail.py cid).
function InlineCard({ mail, a }: { mail: number; a: MailAttachment }) {
  const src = a.content_id ? `/api/mail/${mail}/cid/${encodeURIComponent(a.content_id)}` : null
  const body = <><Thumb src={src} name={a.name} /><Label name={a.name} line={['Picture in the email', a.size ? kb(a.size) : ''].filter(Boolean).join(' · ')} /></>
  return src
    ? <a href={src} target="_blank" rel="noopener" className={card} title={`${a.name}\nOpens the picture`}>{body}</a>
    : <div className={card} title={a.name}>{body}</div>
}

function LinkedCard({ name, doc, link }: { name: string; doc: string | null; link: string }) {
  const where = /sharepoint\.com\/personal\//i.test(link) ? 'OneDrive' : /sharepoint\.com/i.test(link) ? 'SharePoint' : /atlassian\.net/i.test(link) ? 'Confluence' : 'Link'
  const body = <><Thumb src={doc?.startsWith('lf-') ? `/api/preview/${doc}/thumb.png?s=320` : null} name={name} />
    <Label name={name} line={`Linked · ${where}${doc ? '' : ' · opens the link'}`} /></>
  return doc
    ? <Link to="/documents" search={{ open: doc }} className={card} title={`${name}\nLinked in the email · opens in Documents`}>{body}</Link>
    : <a href={link} target="_blank" rel="noopener" className={card} title={`${name}\nLinked in the email · opens ${where}`}>{body}</a>
}

// The body renders in a sandboxed iframe: no scripts, links open in a new tab, inline (cid:) images come from the
// stored attachments or Apple Mail, and remote images stay blocked until asked for (they are often tracking pixels).
export function Body({ m }: { m: MailFull }) {
  const [remote, setRemote] = useState(false)
  const body = m.body ?? ''
  if (m.body_type !== 'html') return <PlainText text={body} />   // lists and links, not a <pre> of asterisks
  const content = body
  return (
    <div>
      {hasRemoteImages(content) && !remote && <div className="mb-3 flex items-center gap-3 rounded-lg bg-panel2 px-3 py-2 text-[12.5px]">Remote images blocked.<button onClick={() => setRemote(true)} className="font-medium underline decoration-accent decoration-2 underline-offset-2">Show images</button></div>}
      <div className="rounded-lg bg-white p-4"><EmailFrame mailId={m.id} html={content} remote={remote} attachments={m.attachments} /></div>
    </div>
  )
}

// Addresses typed into an HTML email without a link (signatures, pasted text) become links too, opening in a new tab
// (Sam, 22 Oct 2026). Text inside existing links, scripts, styles and form fields is left alone; http(s) and www. only.
const URLISH = /\b(?:https?:\/\/|www\.)[^\s<>"']+[^\s<>"'.,;:!?)\]]/gi
function linkify(d: Document) {
  const walk = d.createTreeWalker(d.body, NodeFilter.SHOW_TEXT, { acceptNode: (n) =>
    n.parentElement?.closest('a,script,style,textarea,title') || !/(https?:\/\/|www\.)/i.test(n.nodeValue ?? '') ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT })
  const nodes: Text[] = []
  while (walk.nextNode()) nodes.push(walk.currentNode as Text)
  for (const t of nodes) {
    const text = t.nodeValue ?? '', frag = d.createDocumentFragment()
    let at = 0
    for (const m of text.matchAll(URLISH)) {
      const i = m.index ?? 0
      frag.append(text.slice(at, i))
      const a = d.createElement('a')
      a.href = m[0].toLowerCase().startsWith('www.') ? `https://${m[0]}` : m[0]
      a.target = '_blank'; a.rel = 'noopener noreferrer'; a.textContent = m[0]
      frag.append(a)
      at = i + m[0].length
    }
    if (at === 0) continue
    frag.append(text.slice(at))
    t.replaceWith(frag)
  }
  d.querySelectorAll('a[href]').forEach((a) => { a.setAttribute('target', '_blank'); a.setAttribute('rel', 'noopener noreferrer') })
}

const hash = (s: string) => { let h = 0; for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0; return h }

// One email's HTML (or one message cut from it, with the page's <style> blocks in css). Images that do not load (blocked,
// missing) are hidden rather than shown broken, and the frame follows its content's height as it loads and reflows.
export function EmailFrame({ mailId, html, css = '', remote, attachments = [], className }: {
  mailId: number; html: string; css?: string; remote: boolean; attachments?: MailAttachment[]; className?: string
}) {
  const [h, setH] = useState(40)
  const ro = useRef<ResizeObserver | null>(null)
  useEffect(() => () => ro.current?.disconnect(), [])
  const origin = location.origin
  const doc = useMemo(() => {
    let body = html
    for (const a of attachments) if (a.content_id && a.available) body = body.split(`cid:${a.content_id}`).join(`${origin}/api/mail/${mailId}/attachments/${a.id}`)
    body = body.replace(/\bcid:([^"'\s)>]+)/gi, (_, c: string) => `${origin}/api/mail/${mailId}/cid/${encodeURIComponent(c)}`)
    const csp = `default-src 'none'; style-src 'unsafe-inline'; font-src data:; img-src data: ${origin}${remote ? ' https: http:' : ''}`
    return `<!doctype html><html><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="${csp}"><base target="_blank">
<style>html,body{margin:0;background:#fff;color:#111;font:14px/1.5 Inter,-apple-system,Segoe UI,Helvetica,Arial,sans-serif;overflow-wrap:anywhere}img{max-width:100%;height:auto}table{max-width:100%}blockquote{margin-left:0;padding-left:12px;border-left:2px solid #ddd}</style>${css}</head><body>${body}</body></html>`
  }, [html, css, remote, attachments, mailId, origin])
  const onLoad = (e: React.SyntheticEvent<HTMLIFrameElement>) => {
    const d = e.currentTarget.contentDocument
    if (!d?.body) return
    // The app's page allows no outside images, and a srcDoc frame inherits that: with Show images on, the email is put into
    // an empty page of its own whose policy allows them (still no scripts: the sandbox and that policy both forbid them).
    if (remote) {
      d.documentElement.innerHTML = doc
      d.querySelectorAll('img').forEach((img) => { img.onerror = () => { img.style.display = 'none' } })
    }
    d.querySelectorAll('img').forEach((img) => { if (img.complete && !img.naturalWidth) img.style.display = 'none' })
    linkify(d)
    const fit = () => { const n = Math.min(40000, Math.max(24, Math.ceil(d.documentElement.scrollHeight))); setH((o) => (Math.abs(o - n) > 1 ? n : o)) }
    fit()
    ro.current?.disconnect()
    ro.current = new ResizeObserver(fit)
    ro.current.observe(d.body)
  }
  return <iframe title="Email" sandbox="allow-popups allow-popups-to-escape-sandbox allow-same-origin" key={remote ? `remote-${hash(doc)}` : 'plain'} {...(remote ? { src: '/api/mail/frame' } : { srcDoc: doc })} onLoad={onLoad} className={cn('block w-full border-0', className)} style={{ height: h }} />
}
