// One draft, two places (Sam, 8 Dec 2026: "when I click on the assistant ... on a draft response, it opens up the email thread,
// great, but it also has the context of what's already been drafted. So I can edit it there. So it could work in parallel to
// the ... what should change, shorter, warmer"). A reply's draft is worked on in the Inbox (views/inbox/composer.tsx: the
// card, the pill's Revise and Write new) and in its own Ask SleePO conversation (assist/draft_chat.py), whose newest version of
// the reply is that same draft (components/ChatEmail.tsx, linked). This module keeps the two in step inside one tab; the server
// keeps them in step across tabs and visits (assist/reply_working.py, draft_chat.settle).
import type { DraftShown } from './api'

// A change to a reply's text, and where it came from:
//  reply  - the Inbox reply changed by Sam (typing, a blank filled, Undo) or by Use in reply: the chat's linked card follows
//  card   - Sam edited the chat's linked card: the Inbox reply follows
//  answer - the chat wrote a new version (its answer ended): the Inbox reply takes it as a revision, with Changes and Undo
// mode: Sam switched between Reply and Reply all there: the other place follows
export type DraftSync = { mail: number; body: string; from: 'reply' | 'card' | 'answer'; mode?: string }
const SYNC = 'sleepo:draft-sync'
export const syncDraft = (d: DraftSync) => window.dispatchEvent(new CustomEvent(SYNC, { detail: d }))
export function onDraftSync(f: (d: DraftSync) => void) {
  const h = (e: Event) => { const d = (e as CustomEvent<DraftSync>).detail; if (d) f(d) }
  window.addEventListener(SYNC, h)
  return () => window.removeEventListener(SYNC, h)
}

// A draft's conversation changed outside the chat (a request typed under the draft started or came back): the chat reloads it
// if it is on screen.
const CHANGED = 'sleepo:draft-chat-changed'
export const draftChatChanged = (ref: string) => window.dispatchEvent(new CustomEvent(CHANGED, { detail: ref }))
export function onDraftChatChanged(f: (ref: string) => void) {
  const h = (e: Event) => f(String((e as CustomEvent<string>).detail ?? ''))
  window.addEventListener(CHANGED, h)
  return () => window.removeEventListener(CHANGED, h)
}

// The draft on screen, for the floating button and ⌘J (components/Chat.tsx): the Inbox composer and Drafts name it while they show one.
export type OnScreen = { ref: string; shown: () => DraftShown; mode?: string }
let screen: OnScreen | null = null
export const draftOnScreen = {
  set: (s: OnScreen) => { screen = s },
  clear: (ref: string) => { if (screen?.ref === ref) screen = null },
  get: () => screen,
}

// What the chat offers under a draft, as the pill under the Inbox draft does: each is
// asked at once in the draft's conversation.
const ASKS = ['Shorter', 'Warmer', 'More direct', 'Add a clear next step', 'How will it land with everyone on it?']
export const draftAsks = (ref: string) => [...ASKS, ref.startsWith('reply:') ? 'What does it miss from the thread?' : 'What does it miss?']
