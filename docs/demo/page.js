/* SleePO's live demo (24 Dec 2026). The page behind it is the real app; this file, loaded before it, answers the app's requests from
   a recording of SleePO at work on an invented company (data.json, made by build.py). There is no server: nothing typed here is sent
   anywhere, and what a visitor changes lasts until the page is reloaded. */
(() => {
  'use strict'
  const tag = document.currentScript, net = window.fetch.bind(window)
  let data = null
  const ready = net('./data.json').then((r) => r.json()).then((d) => (data = d))
  try { const theme = localStorage.getItem('assist-theme'); localStorage.clear(); sessionStorage.clear(); if (theme) localStorage.setItem('assist-theme', theme) } catch { /* storage off */ }

  // ---- the moment it was recorded, and on from there, on the invented company's clock (London's in winter, so UTC) wherever the
  // visitor is: the briefs say 13:00, and so must the calendar
  const Real = Date, skew = Number(tag.dataset.at) - Real.now(), here = { timeZone: 'Europe/London' }
  const Then = class Date extends Real {
    constructor(...a) { if (!a.length) super(Real.now() + skew); else if (a.length > 1) super(Real.UTC(...a)); else super(typeof a[0] === 'string' ? Then.parse(a[0]) : a[0]) }
    static now() { return Real.now() + skew }
    static parse(s) { return Real.parse(/^\d{4}-\d\d-\d\dT[\d:.]+$/.test(s) ? `${s}Z` : s) }
    getTimezoneOffset() { return 0 }
    toDateString() { return super.toUTCString().slice(0, 16) }
    toString() { return super.toUTCString() }
    toLocaleString(l, o) { return super.toLocaleString(l, { ...here, ...o }) }
    toLocaleDateString(l, o) { return super.toLocaleDateString(l, { ...here, ...o }) }
    toLocaleTimeString(l, o) { return super.toLocaleTimeString(l, { ...here, ...o }) }
  }
  for (const k of ['FullYear', 'Month', 'Date', 'Day', 'Hours', 'Minutes', 'Seconds', 'Milliseconds']) for (const x of ['get', 'set'])
    if (Real.prototype[`${x}UTC${k}`]) Then.prototype[x + k] = Real.prototype[`${x}UTC${k}`]
  window.Date = Then
  const Format = Intl.DateTimeFormat
  Intl.DateTimeFormat = Object.assign(function (l, o) { return new Format(l, { ...here, ...o }) }, { prototype: Format.prototype, supportedLocalesOf: Format.supportedLocalesOf })
  const stamp = () => new Date().toISOString().replace(/\.\d+Z$/, 'Z')

  // ---- the live connection: it says hello, and nothing changes after that
  window.EventSource = class extends EventTarget {
    constructor(url) {
      super(); this.url = url; this.readyState = 1; this.onopen = this.onmessage = this.onerror = null
      setTimeout(() => { this.onopen?.(new Event('open')); this.dispatchEvent(new MessageEvent('hello', { data: 'demo' })) }, 0)
    }
    close() { this.readyState = 2 }
  }

  // ---- what cannot be tried here says so, once, in words
  let note, gone
  function say(words) {
    note ??= Object.assign(document.createElement('div'), { id: 'demo-note' })
    note.setAttribute('role', 'status')
    note.innerHTML = '<span></span><a href="../#install" target="_top">Get SleePO</a>'
    note.firstChild.textContent = words
    document.body.append(note)
    clearTimeout(gone)
    gone = setTimeout(() => note.remove(), 7000)
  }
  const refuse = (words) => { say(words); throw Object.assign(new Error(words), { name: 'SilentError' }) }   // the app does not report it again (lib/plain.ts)
  document.head.append(Object.assign(document.createElement('style'), { textContent: `
    #demo-note{position:fixed;left:50%;bottom:20px;transform:translateX(-50%);z-index:2147483000;display:flex;gap:14px;align-items:center;max-width:min(620px,calc(100vw - 24px));
      padding:10px 12px 10px 16px;border-radius:16px;background:#0b0d1a;color:#fff;font:500 13px/1.45 Inter,system-ui,sans-serif;box-shadow:0 10px 40px rgb(0 0 0/.35)}
    #demo-note a{flex:none;padding:5px 12px;border-radius:99px;background:#d9ff3f;color:#111;font-weight:600;text-decoration:none}` }))

  // ---- addresses, as build.py keeps them (KEYS and key_of there)
  const KEYS = { '/api/mail': ['folder'], '/api/topics': ['initiative'], '/api/draft-chat': ['ref'], '/api/messages/conversation': ['key'], '/api/chat/page-context': ['path'],
    '/api/chat/context': ['kind', 'ref'], '/api/chat/context/preview': ['kind', 'ref'], '/api/replies/*/attachments': ['own'], '/api/messages/to': ['name'] }
  const keyOf = (u) => {
    const q = (KEYS[u.pathname.replace(/\/\d+(?=\/|$)/g, '/*')] ?? []).filter((k) => u.searchParams.get(k)).map((k) => `${k}=${encodeURIComponent(u.searchParams.get(k))}`)
    return u.pathname + (q.length ? `?${q.join('&')}` : '')
  }
  const json = (v, status = 200) => new Response(typeof v === 'string' ? v : JSON.stringify(v),
    { status, headers: { 'content-type': typeof v === 'string' ? 'text/plain; charset=utf-8' : 'application/json' } })
  const words = (s) => (s || '').toLowerCase().replace(/[^\p{L}\p{N}\s]/gu, ' ').split(/\s+/).filter(Boolean)
  const flat = (s) => (s || '').replace(/\s+/g, ' ').trim()

  // ---- what the visitor changed
  const over = new Map(), missed = (window.__missed = new Set())
  const task = new Map(), answered = new Map(), loop = new Map(), topic = new Map(), hidden = new Set()
  const CLOSED = ['done', 'dropped', 'dismissed', 'deleted', 'expired']
  const copy = (v) => structuredClone(v)

  // ---- his tasks: what goes with a change (tasks.set_status in the app), and how the list reads after it (tasks.listing)
  const OPEN = ['open', 'snoozed', 'suggested']
  let nodes
  const all = (d) => (nodes ??= new Map([...d.get['/api/tasks'].suggestions, ...d.get['/api/tasks'].tasks].flatMap((t) => [t, ...(t.subtasks ?? [])]).map((t) => [t.id, t])))
  const one = (t) => ({ ...t, ...task.get(t.id) })
  const node = (d, id) => one(all(d).get(id) ?? { id, status: 'suggested' })
  const stepsOf = (d, id) => [...all(d).values()].map(one).filter((s) => s.parent_id === id)
  const put = (id, x) => task.set(id, { ...task.get(id), ...x })
  function setTask(d, id, { status, ...edits }) {
    put(id, edits)
    if (!status) return
    const t = node(d, id), up = t.parent_id ? node(d, t.parent_id) : null, steps = up ? [] : stepsOf(d, id), at = stamp()
    const back = () => steps.filter((s) => s.with === id).forEach((s) => put(s.id, { status: s.was, with: null, closed_at: null }))   // each as it was
    if (status === 'open') {
      put(id, { status, closed_at: null, closed_by: null, accepted_at: t.accepted_at ?? at })
      if (t.status !== 'suggested') return back()
      if (up?.status === 'suggested') put(up.id, { status, accepted_at: at })   // taking a step takes the task it was suggested under
      steps.filter((s) => s.status === 'suggested').forEach((s) => put(s.id, { status, accepted_at: at }))
    } else if (status === 'snoozed') put(id, { status })
    else if (status === 'suggested') {   // Undo of a dismissal
      put(id, { status, closed_at: null })
      if (up?.status === 'expired') put(up.id, { status })
      back()
    } else {
      put(id, { status, closed_at: at, closed_by: 'sam' })
      for (const s of steps) if (OPEN.includes(s.status)) put(s.id, { status: status === 'done' && s.status === 'suggested' ? 'dismissed' : status, with: id, was: s.status, closed_at: at })
      if (up?.status === 'suggested' && up.origin === 'meeting' && !stepsOf(d, up.id).some((s) => s.status === 'suggested')) put(up.id, { status: 'expired' })
    }
  }
  let made = 1000
  function newTask(d, b, parent = null) {   // one he writes himself, or saves from a proposal
    const id = made++, at = stamp(), t = d.get['/api/tasks'], ini = t.initiatives.find((x) => x.id === Number(b.initiative_id) || x.name === b.initiative), area = t.areas.find((x) => x.key === b.area)
    all(d).set(id, { id, parent_id: parent, initiative_id: ini?.id ?? null, initiative: ini?.name ?? null, weight: ini?.weight ?? (area ? 2 : null), area: area?.key ?? null, area_name: area?.name ?? null,
      title: b.title, done_when: b.done_when || null, why: b.why || null, notes: null, kind: b.kind ?? 'do', owner: b.owner || null, owner_person_id: null, due: b.due || null, priority: b.priority || null, status: 'open',
      snooze_until: null, position: id, origin: b.origin ?? 'sam', created_at: at, updated_at: at, accepted_at: at, closed_at: null, closed_by: null, close_reason: null, close_ref: null, people: [], docs: {},
      sources: b.sources ?? [], actions: b.actions ?? [], log: [], ...(parent ? {} : { subtasks: [] }) })
    for (const s of b.subtasks ?? []) if (s?.title) newTask(d, s, id)
    return id
  }
  function listing(d) {
    const ceo = (d.get['/api/people'] ?? []).filter((p) => /^CEO|Chief Executive/i.test(p.title ?? '')).map((p) => p.name)
    const every = [...all(d).values()].map(one).sort((a, b) => a.position - b.position || a.id - b.id), tasks = [], suggestions = [], day = (x) => Math.round((new Date(x) - new Date(stamp().slice(0, 10))) / 864e5)
    for (const t of every.filter((x) => !x.parent_id && [...OPEN, 'done', 'dropped'].includes(x.status))) {
      t.subtasks = every.filter((s) => s.parent_id === t.id)
      const steps = t.subtasks.filter((s) => ['open', 'snoozed', 'done', 'dropped'].includes(s.status)), live = steps.filter((s) => s.status === 'open')
      for (const s of live) s.handoff = !!(s.owner && s.actions?.length && !s.log?.length)
      const mine = live.filter((s) => !s.owner || s.handoff), alone = !steps.length && (!t.owner || !!(t.actions?.length && !t.log?.length)), due = live.map((s) => s.due).filter(Boolean).sort()[0] ?? null
      const by = due ?? t.due, days = by ? day(by) : 99
      Object.assign(t, { steps_total: steps.filter((s) => s.status !== 'dropped').length, steps_done: steps.filter((s) => s.status === 'done').length, next_id: mine[0]?.id ?? (alone ? t.id : null),
        waiting: (live.length > 0 && !mine.length) || (!steps.length && !alone), all_done: steps.some((s) => s.status === 'done') && !live.length, next_due: due, decide_or_drop: null,
        score: t.status !== 'open' ? null : (t.weight || 2) * 2 + (days <= 1 ? 8 : days <= 7 ? 4 : 0) + ({ now: 10, today: 6, this_week: 2, later: -4 }[t.priority] ?? 0) + ([t, ...t.subtasks].some((x) => x.people?.some((n) => ceo.includes(n))) ? 3 : 0) })
      if (t.status === 'suggested') { suggestions.push(t); continue }
      tasks.push(t)
      for (const s of t.subtasks) if (s.status === 'suggested') suggestions.push({ ...s, parent_title: t.title, subtasks: [] })
    }
    const order = (t) => [t.status !== 'open' ? 1 : 0, -(t.score ?? 0), t.next_due ?? t.due ?? '9999', t.created_at]
    tasks.sort((a, b) => { const x = order(a), y = order(b), i = x.findIndex((v, k) => v !== y[k]); return i < 0 ? 0 : x[i] < y[i] ? -1 : 1 })
    return { ...d.get['/api/tasks'], tasks, suggestions: suggestions.sort((a, b) => (b.created_at > a.created_at ? 1 : b.created_at < a.created_at ? -1 : 0)) }
  }

  // a recorded answer, with those changes in it
  function dress(d, path, v) {
    if (!(task.size || answered.size || loop.size || topic.size || hidden.size || made > 1000) || typeof v === 'string') return v
    if (path === '/api/tasks') return copy(listing(d))
    v = copy(v)
    if (/\/steps$/.test(path) && Array.isArray(v)) return v.map((s) => { const t = one(s), up = t.parent_id ? node(d, t.parent_id) : null; return { ...t, parent_title: up?.title ?? null, parent_status: up?.status ?? null } }).filter((t) => !['dismissed', 'deleted', 'expired'].includes(t.status))
    const drop = (x) => {
      const t = task.get(x.step_id ?? (x.origin && x.title ? x.id : undefined)), l = loop.get(x.loop_id ?? (x.origin_at !== undefined && x.counterpart !== undefined ? x.id : undefined))
      if ((t && CLOSED.includes(t.status)) || (l && l !== 'open')) return true
      if (x.kind === 'email' && x.item_id && answered.get(x.item_id) === false) return true
      if (t?.status === 'open' && x.suggested) x.suggested = false
      return topic.get(x.id)?.aside && x.summary !== undefined && x.rank !== undefined
    }
    const walk = (x) => {
      if (Array.isArray(x)) { for (let i = x.length - 1; i >= 0; i--) if (x[i] && typeof x[i] === 'object') { if (drop(x[i])) x.splice(i, 1); else walk(x[i]) } }
      else if (x && typeof x === 'object') {
        if (answered.has(x.id) && 'needs_reply' in x) { x.needs_reply = answered.get(x.id); x.reply_why = x.needs_reply ? 'you added it' : 'you said no response is needed' }
        if (topic.has(x.id) && 'pinned' in x) x.pinned = topic.get(x.id).pinned ?? x.pinned
        Object.values(x).forEach(walk)
      }
    }
    walk(v)
    if (path === '/api/chat/threads' && Array.isArray(v)) v = v.filter((t) => !hidden.has(t.id))
    return v
  }

  // ---- work that takes a moment: a job the page follows until its recorded result is there
  const jobs = new Map()
  let n = 0
  function start(result, secs, after) {
    const id = `demo${++n}`
    jobs.set(id, { at: Real.now(), secs: Math.min(4.5, Math.max(1.8, (secs || 6) / 5)), result, after })
    return { job: id }
  }
  function look(id) {
    const j = jobs.get(id)
    if (!j) return json({ detail: 'It is no longer here.' }, 404)
    if (Real.now() - j.at < j.secs * 1000) return json({ ...j.result, running: true, ok: null, error: '', body: undefined, briefing: undefined, plan: undefined, proposal: undefined, result: undefined, questions: [] })
    if (j.after) { const f = j.after; j.after = null; f() }
    return json({ ...j.result, running: false })
  }
  const last = (p) => p.steps.at(-1)?.got
  const failed = (error) => start({ ok: false, error }, 1)

  // ---- an email's draft and the conversation it is talked through in, as draft_chat.py keeps them
  const talks = new Map()
  const block = (item, body) => `\`\`\`email ${item}\n${body}\n\`\`\``
  function talk(d, item) {
    if (!talks.has(item)) {
      const p = d.get[`/api/replies/${item}/predraft`]?.predraft
      const thread = { id: `reply-${item}`, title: `Reply: ${(p?.subject || 'your email').replace(/^(re|aw):\s*/i, '')}`, draft_of: `reply:${item}`, drafts: {}, live: null,
        draft_ctx: d.get[`/api/chat/context?kind=email&ref=${item}`]?.context ?? null, turns: [turn('assistant', `Your draft, as it was in the Inbox:\n\n${block(item, p?.body ?? '')}`, { via: { from: 'inbox', start: true } })] }
      talks.set(item, { thread, asks: [] })
    }
    return talks.get(item)
  }
  function onScreen(d, item, body) {   // the draft as he has it now: the conversation's first answer, else his version of its newest card
    const fresh = !talks.has(item), t = talk(d, item), i = t.thread.turns.findLastIndex((x) => x.role === 'assistant' && x.text.includes('```email')), key = `${i}:0`
    if (!body?.trim()) return t
    if (fresh) t.thread.turns[0].text = `Your draft, as it was in the Inbox:\n\n${block(item, body)}`
    else if (flat(t.thread.drafts[key]?.body ?? /```email \d+\n([\s\S]*?)\n```/.exec(t.thread.turns[i].text)?.[1]) !== flat(body)) t.thread.drafts[key] = { key, mail: item, body, edited_at: stamp() }
    return t
  }
  const turn = (role, text, more = {}) => ({ role, text, steps: [], page: null, ctx: null, files: [], made: [], acts: [], via: null, error: null, secs: null, at: stamp(), ...more })
  const bodies = (d, item) => [d.get[`/api/replies/${item}/predraft`]?.predraft?.body, ...Object.entries(d.played).filter(([k, p]) => /^revise|^filled/.test(k) && last(p)?.body).map(([, p]) => last(p).body)]

  function revise(d, b) {
    const known = Object.entries(d.played).filter(([k, p]) => k.startsWith('revise-') && p.sent.item_id === b.item_id)
    const hit = known.find(([, p]) => flat(p.sent.instructions).toLowerCase() === flat(b.instructions).toLowerCase())
    const typed = known.map(([k, p]) => (/^revise-m-/.test(k) ? p.sent.instructions : '')).find(Boolean)
    if (!hit) return failed(typed ? `The demo plays back one typed request for this draft: “${typed}”. On your Mac, any request works.`
      : 'The demo plays back the choices under the draft. On your Mac, you can ask for any change in your own words.')
    if (b.current && !bodies(d, b.item_id).some((x) => flat(x) === flat(b.current)))
      return failed('You changed the text yourself, and the demo only plays back. On your Mac, SleePO rewrites it and keeps your words.')
    const got = { ...last(hit[1]), held: undefined, current: b.current, ask: b.instructions, started: undefined, asked_at: stamp() }, t = onScreen(d, b.item_id, b.current)   // held: the choices were recorded side by side
    const ask = { id: Real.now(), words: b.instructions, how: 'revise', where: 'inbox', at: stamp(), state: 'running', error: '' }
    t.asks.push(ask)
    t.thread.turns.push(turn('user', b.instructions, { via: { from: 'inbox', how: 'revise', words: b.instructions } }))
    return start(got, hit[1].steps.at(-1).s, () => {
      ask.state = 'revised'
      t.thread.turns.push(turn('assistant', `${block(b.item_id, got.body)}\n\n${got.notes || ''}`, { via: { from: 'inbox', result: 'revised' }, secs: 6 }))
      keepReply(b.item_id, { body: got.body, mode: got.mode, source: 'generated' }, got.found ?? null)
    })
  }
  function keepReply(item, w, found) {   // the reply he is working on, with what it rests on: his own edits keep that, back to a version brings back its own
    const at = `/api/replies/${item}/working`, was = over.get(at)
    const versions = [data.get[`/api/replies/${item}/predraft`]?.predraft, ...Object.values(data.played).filter((p) => p.sent.item_id === item).map(last)]
    const own = found !== undefined ? found : (versions.find((x) => x?.body && flat(x.body) === flat(w.body)) ?? was ?? versions[0])?.found ?? null
    over.set(at, { working: { ...was?.working, recipients: [], ...w, item_id: item, updated_at: stamp() }, response: { mode: w.mode ?? was?.response?.mode ?? null, recipients: w.recipients ?? [] }, found: own })
  }

  // ---- Ask SleePO: a recorded question gets its recorded answer, steps first, then the words as they come
  const threads = new Map(), answers = new Map()
  const OTHER = 'This demo is a recording, so it holds the answers to a few questions only. On your Mac, SleePO looks through your own mail, meetings, messages and files for whatever you ask, and shows where each fact comes from.\n\nThese are recorded:'
  function recorded(d, text, ctx) {   // "this message" is an answer for that message alone
    const w = words(text), asks = d.asks.filter((a) => !(a.about && /\bthis\b/i.test(a.ask)) || (ctx && ctx.kind === a.about.kind && String(ctx.ref) === a.about.ref))
    const same = asks.find((a) => [a.ask, ...a.also].some((x) => words(x).join(' ') === w.join(' ')))
    if (same) return same
    const near = asks.map((a) => { const r = new Set(words(a.ask)); const c = [...new Set(w)].filter((x) => r.has(x)).length; return [c >= 3 ? c / Math.min(r.size, new Set(w).size) : 0, a] }).sort((x, y) => y[0] - x[0])[0]
    return near?.[0] >= 0.75 ? near[1] : null
  }
  function ask(d, b) {
    const ctx = b.page?.context, hit = recorded(d, b.message, ctx)
    let th = b.thread && (threads.get(b.thread) ?? [...talks.values()].map((t) => t.thread).find((t) => t.id === b.thread))
    if (!th) {
      th = { id: `ask-${++n}`, title: hit?.title || b.message.slice(0, 60), drafts: {}, live: null, turns: [] }
      threads.set(th.id, th)
    }
    if (b.replace) th.turns.splice(th.turns.findLastIndex((t) => t.role === 'user'))
    const chip = ctx ? d.get[`/api/chat/context?kind=${ctx.kind}&ref=${encodeURIComponent(ctx.ref)}`]?.context : null
    th.turns.push(turn('user', b.message, { page: b.page?.title ?? null, ctx: chip ?? null }))
    const id = `ask${++n}`
    const text = hit?.text ?? `${OTHER}\n\n\`\`\`followups\n${JSON.stringify(d.asks.filter((a) => !a.about).slice(0, 4).map((a) => a.ask))}\n\`\`\``
    const events = []
    let t = 0.5
    for (const s of hit?.steps ?? []) { events.push([t, { type: 'tool', label: s }]); t += Math.min(0.42, 4.6 / hit.steps.length) }
    t += 0.5
    for (const piece of text.match(/[\s\S]{1,48}(?=\s|$)|[\s\S]{1,48}/g)) { events.push([t, { type: 'text', text: piece }]); t += Math.min(0.05, 3.6 * 48 / text.length) }
    if (hit?.files?.length) events.push([t, { type: 'files', files: hit.files }])
    events.push([t + 0.1, { type: 'done', secs: hit?.secs ?? 2 }])
    answers.set(id, { at: Real.now(), events, th, text, hit })
    th.live = id
    return { thread: th.id, job: id }
  }
  function close(a, id) {
    if (a.th.live !== id) return
    a.th.live = null
    a.th.updated_at = stamp()
    a.th.turns.push(turn('assistant', a.stopped ? a.said : a.text, { steps: a.hit?.steps ?? [], files: a.hit?.files ?? [], secs: a.hit?.secs ?? 2 }))
  }
  function live(id, after) {
    const a = answers.get(id)
    if (!a) return json({ detail: 'It is no longer here.' }, 404)
    const secs = (Real.now() - a.at) / 1000, now = a.stopped ? a.events.length : a.events.filter((e) => e[0] <= secs).length, done = now === a.events.length
    if (done) close(a, id)
    return json({ job: id, thread: a.th.id, events: a.events.slice(after, now).map((e) => e[1]), next: now, done, secs: Math.round(secs) })
  }
  const rowOf = (t) => ({ id: t.id, title: t.title, first: t.turns.find((x) => x.role === 'user')?.text ?? t.title, updated_at: t.updated_at ?? stamp(), turns: t.turns.length, live: t.live })

  // ---- the search box, over the same rows SleePO's own index has: by words, titles first
  function search(d, q, limit) {
    const want = words(q)
    const hits = !want.length ? [] : d.search.map(([kind, ref, title, ts, url, sub, text]) => {
      const low = title.toLowerCase(), all = `${low} ${text.toLowerCase()}`
      if (!want.every((w) => all.includes(w))) return null
      const at = Math.max(0, text.toLowerCase().indexOf(want[0]) - 60), mark = (s) => s.replace(new RegExp(`(${want.map((w) => w.replace(/[^\p{L}\p{N}]/gu, '')).join('|')})`, 'giu'), '\u0002$1\u0003')
      return { kind, ref, title, ts, url, sub: sub.sub ?? '', snippet: mark(text.slice(at, at + 170)), title_hl: mark(title), how: 'all words',
        score: (want.filter((w) => low.includes(w)).length * 3 + 1) * ({ person: 3, initiative: 2.5, org: 2, topic: 2 }[kind] ?? 1) }
    }).filter(Boolean).sort((a, b) => b.score - a.score || (b.ts > a.ts ? 1 : -1))
    const counts = {}
    for (const h of hits) counts[h.kind] = (counts[h.kind] ?? 0) + 1
    return { query: q, results: hits.slice(0, limit), counts, total: hits.length, expanded: [], mode: 'all words', filters: { types: [], from: [], after: null, before: null } }
  }

  // ---- reading
  function read(d, u) {
    const p = u.pathname
    let m
    if ((m = /^\/api\/chat\/live\/([^/]+)$/.exec(p))) return live(m[1], Number(u.searchParams.get('after') || 0))
    if ((m = /\/jobs\/([^/]+)$/.exec(p)) && jobs.has(m[1])) return look(m[1])
    if (p === '/api/search') return json(search(d, u.searchParams.get('q') || '', Number(u.searchParams.get('limit') || 60)))
    if (p === '/api/search/suggest') return json(search(d, u.searchParams.get('q') || '', 8))
    if (p === '/api/chat/live') return json({ jobs: [...answers].filter(([id, a]) => a.th.live === id).map(([id, a]) => ({ job: id, thread: a.th.id })) })
    if (p === '/api/chat/threads') return json([...threads.values(), ...[...talks.values()].filter((t) => t.asks.length).map((t) => t.thread)].filter((t) => !hidden.has(t.id)).map(rowOf).sort((a, b) => (b.updated_at > a.updated_at ? 1 : -1)))
    if (p === '/api/chat/search') return json({ found: [] })
    if ((m = /^\/api\/chat\/threads\/([^/]+)(\/desktop)?$/.exec(p))) {
      const t = threads.get(m[1]) ?? [...talks.values()].map((x) => x.thread).find((x) => x.id === m[1])
      return m[2] ? json({ requests: [] }) : t ? json(t) : json({ detail: 'It is no longer here.' }, 404)
    }
    if (p === '/api/draft-chat') { const t = talks.get(Number((u.searchParams.get('ref') || '').split(':')[1])); return json({ thread: t?.thread.id ?? null, items: t?.asks ?? [] }) }
    if (/\/outlook-link$/.test(p)) return json({ web_link: 'message://demo' })
    if ((m = /^\/api\/tasks\/(\d{4,})\/(documents|linked|sources)$/.exec(p))) return json(m[2] === 'documents' ? { pinned: [], related: [], words: [] } : m[2] === 'sources' ? node(d, Number(m[1])).sources ?? [] : [])
    const k = keyOf(u), v = over.get(k) ?? d.get[k] ?? d.get[p]
    if (v === undefined) { missed.add(k); return json({ detail: 'The demo does not hold it.' }, 404) }
    return json(dress(d, p, v))
  }

  // ---- changing: what the demo can do itself, then what it plays back, then what only a Mac with SleePO can
  const quiet = { ok: true }
  const RULES = [
    [/^\/api\/(usage|feedback|connections\/check|topics\/refresh|memory\/learn|graph-memory)/, () => quiet],
    [/^\/api\/refresh-mail$/, () => ({ ok: true, secs: 0.2, new: { inbox: 0, sent: 0 }, last: stamp(), mail_running: true, loops_ok: true })],
    [/^\/refresh/, () => refuse('The demo holds one morning, so there is nothing newer to read. On your Mac, Refresh reads your mail, messages, meetings and calendar.')],
    [/^\/api\/refresh-/, () => refuse('The demo holds one morning, so there is nothing newer to read.')],
    [/^\/api\/ui\/([^/]+)$/, (d, b, m) => { over.set(`/api/ui/${m[1]}`, { value: b.value }); return quiet }],
    [/^\/api\/tasks\/(\d+)$/, (d, b, m) => { setTask(d, Number(m[1]), b); return quiet }],
    [/^\/api\/tasks$/, (d, b) => { const to = Number(b.add_to || b.parent_id) || null; if (to && b.subtasks) { b.subtasks.forEach((s) => newTask(d, s, to)); return { id: to } } return { id: newTask(d, b, to) } }],
    [/^\/api\/tasks\/\d+\/log$/, () => quiet],
    [/^\/api\/loops\/(\d+)$/, (d, b, m) => { loop.set(Number(m[1]), b.status); return quiet }],
    [/^\/api\/replies\/(\d+)\/needs$/, (d, b, m) => { answered.set(Number(m[1]), b.needs); return { ok: true, loop: 0 } }],
    [/^\/api\/topics\/(\d+)\/(pin|unpin|aside|restore|back)$/, (d, b, m) => { const t = Number(m[1]); topic.set(t, { ...topic.get(t), ...(m[2] === 'pin' ? { pinned: true } : m[2] === 'unpin' ? { pinned: false } : { aside: m[2] === 'aside' }) }); return quiet }],
    [/^\/api\/replies\/(\d+)\/working$/, (d, b, m) => { if (!(b.body || '').trim()) over.delete(`/api/replies/${m[1]}/working`); else keepReply(Number(m[1]), b); return { ...quiet, updated_at: stamp() } }],
    [/^\/api\/replies\/generate$/, (d, b) => revise(d, b)],
    [/^\/api\/mail\/(\d+)\/translate$/, (d, b, m) => {
      const p = Object.values(d.played).find((x) => x.post === `/api/mail/${m[1]}/translate`)
      if (!p || flat(p.sent.text) !== flat(b.text)) return p ? start(last(p), 4) : failed('The demo plays back one translation: Anke Petersen’s email.')
      const kept = over.get(`t${m[1]}`)
      return kept ? { translation: kept } : start(last(p), p.steps.at(-1).s, () => over.set(`t${m[1]}`, last(p).translation))
    }],
    [/^\/api\/mail\/(\d+)\/briefing$/, (d, b, m) => {
      const p = d.played.briefing
      if (p.post !== `/api/mail/${m[1]}/briefing`) return refuse('The demo plays back one briefing: open Lena Fischer’s email and choose Brief me. On your Mac, it works on every thread.')
      const got = copy(last(p)), then = copy(p.then)
      got.result.created_at = Object.values(then)[0].briefing.created_at = stamp()
      return start(got, p.steps.at(-1).s, () => Object.entries(then).forEach(([k, v]) => over.set(k, v)))
    }],
    [/^\/api\/tasks\/propose$/, (d, b) => (d.played.task.sent.mail === b.mail ? start(last(d.played.task), 12) : failed('The demo plays back one proposal: the task from Lena Fischer’s email. On your Mac, it works on any email or meeting.'))],
    [/^\/api\/mail\/(\d+)\/deliverable\/plan$/, (d, b, m) => (d.played.document.post.includes(`/mail/${m[1]}/`) ? start(last(d.played.document), 14) : failed('The demo plays back one plan: the board pre-read Priya Raman asks for. On your Mac, it works on any email.'))],
    [/^\/api\/dynamics\/landing$/, (d, b) => {
      const p = d.played[`landing-${b.item_id}`]
      return p && flat(p.sent.text) === flat(b.text) && last(p) ? { reasons: p.first.reasons, ...start(last(p), 7) } : { reasons: [], job: null }
    }],
    [/^\/api\/fill\/questions$/, (d, b) => { const p = d.played[`fill-${b.item_id}`]; return p ? start(last(p), 6) : failed('Fill the blank by hand here. On your Mac, SleePO asks you a quick question and fills it in.') }],
    [/^\/api\/fill\/answers$/, (d, b) => {
      const p = Object.entries(d.played).find(([k, x]) => k.startsWith('filled-') && flat(x.sent.draft) === flat(b.draft))?.[1]
      const same = p && b.answers.every((a, i) => flat(a.answer.join()) === flat(p.sent.answers[i]?.answer.join()))
      return same ? start(last(p), 5) : failed('The demo plays back the first answer. On your Mac, any answer works, in your own words too.')
    }],
    [/^\/api\/chat$/, (d, b) => ask(d, b)],
    [/^\/api\/chat\/live\/([^/]+)\/stop$/, (d, b, m) => { const a = answers.get(m[1]); if (a) { const secs = (Real.now() - a.at) / 1000; a.said = a.events.filter((e) => e[0] <= secs && e[1].type === 'text').map((e) => e[1].text).join(''); a.stopped = true } return { stopped: true } }],
    [/^\/api\/chat\/threads\/([^/]+)\/drafts$/, (d, b, m) => { const t = threads.get(m[1]) ?? [...talks.values()].map((x) => x.thread).find((x) => x.id === m[1]); const s = { ...b, at: stamp() }; if (t) t.drafts[b.key] = s; return s }],
    [/^\/api\/chat\/threads\/([^/]+)\/restore$/, (d, b, m) => { hidden.delete(m[1]); return quiet }],
    [/^DELETE \/api\/chat\/threads\/([^/]+)$/, (d, b, m) => { hidden.add(m[1]); return { deleted: true } }],
    [/^\/api\/draft-chat\/open$/, (d, b) => {
      const item = Number(String(b.ref ?? b.item_id ?? '').replace(/\D/g, '')), t = onScreen(d, item, b.shown?.body || over.get(`/api/replies/${item}/working`)?.working?.body)
      if (!threads.has(t.thread.id)) threads.set(t.thread.id, t.thread)
      return { thread: t.thread.id }
    }],
    [/^\/api\/outlook|\/outlook$/, () => refuse('On your Mac, this opens the draft in Outlook, in the email’s own thread. SleePO never sends anything itself.')],
    [/^\/api\/(claude|local)|\/(act|handoff|open)$/, () => refuse('On your Mac, this opens the app it names, with what SleePO knows already in it.')],
    [/^\/api\/dictate/, () => refuse('On your Mac, the microphone starts FluidVoice, and what you say is typed into the box.')],
    [/^\/api\/initiatives(\/[^/]+\/(edit|aside|fill))?$/, () => refuse('On your Mac, you add, change and set aside your bets here. In the demo they stay as they are.')],
    [/^\/api\/(profile|setup|memory|updates|demo|initiatives\/[^/]+\/update|companies)/, () => refuse('Settings stay as they are in the demo.')],
  ]
  function change(d, method, u, b) {
    for (const [re, f] of RULES) {
      const m = re.exec(u.pathname) ?? re.exec(`${method} ${u.pathname}`)
      if (m && !(re.source.startsWith('^DELETE') && method !== 'DELETE')) return f(d, b, m)
    }
    missed.add(`${method} ${u.pathname}`)
    return refuse('The demo only plays back what was recorded. On your Mac, SleePO does this with your own mail, meetings and files.')
  }

  window.fetch = async (input, init = {}) => {
    const u = new URL(input instanceof Request ? input.url : input, location.href)
    if (u.origin !== location.origin || !/^\/(api\/|status$|refresh)/.test(u.pathname)) return net(input, init)
    const d = await ready, method = (init.method || 'GET').toUpperCase()
    if (method === 'GET') return read(d, u)
    let b = {}
    try { b = JSON.parse(init.body || '{}') ?? {} } catch { /* a file: not for here */ }
    return json(change(d, method, u, b))
  }

  // ---- links out of SleePO (Outlook, Granola, SharePoint, Salesforce) lead to invented addresses: say what they do
  const outside = (href) => { try { return /\.example$/.test(new URL(href, location.href).hostname) || /^(message|mailto|msteams):/.test(href) } catch { return false } }
  document.addEventListener('click', (e) => {
    const a = e.target.closest?.('a[href]')
    if (a && outside(a.href)) { e.preventDefault(); e.stopPropagation(); say('On your Mac, this opens the original where it lives: Outlook, Teams, Granola or SharePoint.') }
  }, true)
  const open = window.open.bind(window)
  const stand = { location: { set href(_) { say('On your Mac, this opens the email in Outlook.') } }, close() {} }   // the window Open in Outlook fills once it has the email's address
  window.open = (href, ...a) => (!href ? stand : outside(String(href)) || /^\/api\//.test(String(href)) ? (say('On your Mac, this opens the original where it lives: Outlook, Teams, Granola or SharePoint.'), null) : open(href, ...a))

  // ---- for the tour in the page around it: type into a box of the app as a visitor would, and ask a question
  const until = async (f, ms = 8000) => { for (const t = Real.now(); Real.now() - t < ms; await new Promise((r) => setTimeout(r, 80))) { const x = f(); if (x) return x } return null }
  async function type(box, text) {
    const set = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(box), 'value').set
    box.focus()
    for (let i = 1; i <= text.length; i += 2) { set.call(box, text.slice(0, i + 1)); box.dispatchEvent(new Event('input', { bubbles: true })); await new Promise((r) => setTimeout(r, 16)) }
  }
  window.demo = {
    ready,
    go: (hash) => { location.hash = hash },
    async tour(f) { await until(() => (document.querySelector('main')?.innerText.length ?? 0) > 80); setTimeout(f, 500) },   // once the page is drawn
    async revise(text) {
      const box = await until(() => document.querySelector('textarea[placeholder^="What should change"]'))
      if (!box) return
      box.scrollIntoView({ block: 'center' })
      await type(box, text)
      ;[...document.querySelectorAll('button')].find((x) => x.textContent.trim() === 'Revise' && !x.disabled)?.click()
    },
    ask(text) {   // a new conversation in the app's own panel, asked at once
      const id = `ask-${++n}`
      threads.set(id, { id, title: text.slice(0, 60), drafts: {}, live: null, turns: [] })
      window.dispatchEvent(new CustomEvent('sleepo:chat', { detail: { thread: id, prompt: text, send: true } }))
    },
  }
})()
