// The page's own logic, without a browser: pnpm test. What a failure says, what a reload would lose, times, tracked changes,
// saving on leaving, the days a long list draws, the language guess, notices.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { plain, refused, stopped } from '../src/lib/plain.ts'
import { holding, noteTyping } from '../src/lib/holding.ts'
import { configure, dayKey, dayLabel, hm, parse, wall, ago } from '../src/lib/time.ts'
import { diffRedline, diffStats, diffWords } from '../src/lib/diff.ts'
import { saveSoon } from '../src/lib/saveSoon.ts'
import { near } from '../src/lib/dayWindow.ts'
import { notEnglish } from '../src/lib/lang.ts'
import { draftAsks } from '../src/lib/draftSync.ts'

test('a failure reads as a sentence, never a code or a path', () => {
  assert.match(plain(new TypeError('Failed to fetch')), /not answering/)
  assert.equal(plain(new Error('404 /api/tasks/9')), 'It is no longer in SleePO.')
  assert.equal(plain(new Error('500 Internal Server Error')), 'Something went wrong in SleePO. Try again.')
  assert.match(plain(new Error('database is locked')), /busy saving/)
  assert.equal(plain(new Error('409 It is being written already.')), 'It is being written already.')
  assert.equal(plain(new Error('Only a dismissed suggestion can go back.')), 'Only a dismissed suggestion can go back.')
  assert.equal(plain('x'.repeat(400)).length, 200)
  assert.ok(refused(new Error('404 gone')) && !refused(new Error('Failed to fetch')))
  assert.ok(stopped(Object.assign(new Error(''), { name: 'AbortError' })) && !stopped(new Error('500')))
})

test('typing holds a reload only while there are words to lose', () => {
  const box = { isConnected: true, value: '' } as unknown as HTMLElement & { value: string }
  noteTyping(box); assert.equal(holding(), false)
  box.value = 'say that we'; assert.equal(holding(), true)
  ;(box as unknown as { isConnected: boolean }).isConnected = false; assert.equal(holding(), false)
  noteTyping({ isConnected: true, textContent: ' \n' } as unknown as HTMLElement); assert.equal(holding(), false)
})

test('times: no zone means UTC, a wall time is the user\'s own, also across a clock change', () => {
  configure('Europe/London')
  assert.equal(hm('2026-07-01T14:05:00'), '15:05')
  assert.equal(hm('2026-07-01T14:05:00Z'), '15:05')
  assert.equal(dayKey('2026-07-01T23:30:00Z'), '2026-07-02')
  assert.equal(wall('2026-07-01T09:00').toISOString(), '2026-07-01T08:00:00.000Z')
  assert.equal(wall('2026-10-25T09:00').toISOString(), '2026-10-25T09:00:00.000Z')   // the clocks went back that night
  assert.equal(wall('2026-12-22T16:00+01:00').toISOString(), '2026-12-22T15:00:00.000Z')
  configure('Asia/Tokyo')
  assert.equal(hm('2026-07-01T14:05:00Z'), '23:05')
  assert.equal(wall('2026-11-04T08:30').toISOString(), '2026-11-03T23:30:00.000Z')
  assert.equal(parse('2026-07-01').toISOString(), '2026-07-01T12:00:00.000Z')
  assert.equal(dayLabel('2026-07-02', '2026-07-02'), 'Today')
  assert.equal(dayLabel('2026-07-01', '2026-07-02'), 'Yesterday')
  assert.equal(ago(new Date(Date.now() - 5 * 60_000)), '5 min ago')
  assert.equal(ago(null), '')
})

const kept = (p: { type: string; text: string }[], t: string) => p.filter((x) => x.type !== t).map((x) => x.text).join('')
test('tracked changes give back both versions whole', () => {
  const a = 'Hi Rowan,\n\nThe review is on Friday at 16:00. Please send the deck by Thursday.\n\nThanks,\n-S'
  const b = 'Hi Rowan,\n\nThe review is on Monday at 16:00 instead. Bring the numbers for the two open deals and the plan.\n\nThanks,\n-S'
  for (const f of [diffWords, diffRedline]) { const d = f(a, b); assert.equal(kept(d, 'add'), a); assert.equal(kept(d, 'del'), b) }
  assert.deepEqual(diffRedline(a, a).map((p) => p.type), ['same'])
  assert.deepEqual(diffStats(diffWords('one two', 'one two three four')), { added: 2, removed: 0 })
})

test('a waiting save goes out at once on leaving, once, and not after a cancel', async () => {
  const s = saveSoon(20); let n = 0
  s.later(() => { n += 1 }); s.later(() => { n += 10 }); s.flush(); s.flush()
  assert.equal(n, 10)
  s.later(() => { n += 100 }); s.cancel()
  await new Promise((r) => setTimeout(r, 40))
  assert.equal(n, 10)
  s.later(() => { n += 1 }); await new Promise((r) => setTimeout(r, 40)); assert.equal(n, 11)
})

test('only the days near the screen are drawn', () => {
  const boxes = [0, 1, 2, 3, 4].map((i) => ({ day: `d${i}`, top: i * 1000, height: 1000 }))
  assert.deepEqual(near(boxes, 0, 800, 100), ['d0'])
  assert.deepEqual(near(boxes, 1950, 800, 100), ['d1', 'd2'])
})

test('another language is recognised, English is not', () => {
  assert.ok(notEnglish('Vielen Dank für die Nachricht. Wir haben das Angebot geprüft und werden uns nächste Woche bei Ihnen melden, sobald die Zahlen vorliegen.'))
  assert.ok(!notEnglish('Thanks for the note. We checked the offer and will come back to you next week, once the numbers are in.'))
})

test('a reply is asked what it misses from the thread, a new email is not', () => {
  assert.ok(draftAsks('reply:12').some((x) => /from the thread/.test(x)))
  assert.ok(!draftAsks('draft:3').some((x) => /from the thread/.test(x)))
})

test('notices: Undo puts it back, a stop says nothing, a standing one returns after a passing one', async (t) => {
  t.mock.timers.enable({ apis: ['setTimeout'] })
  const { say, hush, removed, failed, useNotice } = await import('../src/lib/notice.ts')
  let back = 0
  removed('Dismissed: x', async () => { back += 1 }, () => { back += 10 })
  assert.equal(useNotice()?.text, 'Dismissed: x')
  useNotice()!.action!.run(); await Promise.resolve(); await Promise.resolve()
  assert.equal(back, 11)
  hush(); failed(Object.assign(new Error('x'), { name: 'AbortError' }))
  assert.equal(useNotice(), null)
  say('A new version is ready.', { stay: true })
  failed(new Error('500'))
  assert.match(useNotice()!.text, /did not work/); assert.ok(useNotice()!.bad)
  t.mock.timers.tick(9001)
  assert.equal(useNotice()?.text, 'A new version is ready.')
  hush()
})
