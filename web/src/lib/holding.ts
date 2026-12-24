// Whether a reload now would lose what the user is typing (24 Dec 2026: a new version reloaded the page mid-sentence). True
// while the box they last typed in is still on the page with words in it. No imports: node's own test runner reads it (tests/).
let typed: HTMLElement | null = null
const words = (el: HTMLElement) => ('value' in el ? String((el as HTMLInputElement).value ?? '') : el.textContent ?? '').trim()
export const noteTyping = (el: EventTarget | null) => { typed = el as HTMLElement | null }
export const holding = () => !!typed && typed.isConnected && !!words(typed)
export function watchTyping() { document.addEventListener('input', (e) => noteTyping(e.target), true) }
