// SleePO inside Outlook (assist/outlook_addin.py; Sam, 16 Dec 2026). The pane shows SleePO's reply for the email open in
// Outlook, changes it with the Inbox's own writer, and opens Outlook's own reply in the thread with the text in it. Outlook
// sends; this pane never does. Text from the email (subject, names, SleePO's notes) is only ever set as text, never as HTML.
"use strict";

const S = { seq: 0, d: null, base: "", loaded: "", asks: [], mode: "reply", busy: false };
const main = document.getElementById("main");
const openLink = document.getElementById("open-sleepo");
let box = null, input = null, statusEl = null, labelEl = null, blanksEl = null, buttons = [];

function el(tag, props, kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "text") e.textContent = v;
    else if (k === "cls") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids || []) if (c) e.appendChild(c);
  return e;
}

const p = (text, cls) => el("p", { cls: cls || "muted", text });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function show(kids) {
  main.replaceChildren(...kids);
}

async function api(path, opts = {}) {
  const init = { cache: "no-store", method: opts.method || "GET", headers: {} };
  if (opts.body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(opts.body);
  }
  const r = await fetch(path, init);
  let data = null;
  try { data = await r.json(); } catch (_) { /* not JSON */ }
  if (!r.ok) throw new Error((data && data.detail) || `SleePO answered ${r.status}`);
  return data;
}

function when(iso) {
  if (!iso) return "";
  const d = new Date(String(iso).replace(" ", "T"));
  if (isNaN(d)) return "";
  const hm = d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  const today = new Date().toDateString() === d.toDateString();
  return today ? hm : `${d.getDate()} ${d.toLocaleString("en-GB", { month: "short" })} ${hm}`;
}

function sourceLabel(dr) {
  if (!dr) return "No reply yet";
  const at = when(dr.at);
  const by = { recommended: "Recommended reply", generated: "Written for you", chat: "From Ask SleePO", edit: "Your version" }[dr.source] || "Reply";
  return at ? `${by} · ${at}` : by;
}

function modeLabel(m) {
  return { reply: "Reply", replyall: "Reply all", forward: "Forward", followup: "Follow-up" }[m] || "Reply";
}

// the user's own Outlook font (assist/outlook_format.py), so the reply opens and pastes in it
let font = { family: "Aptos, Arial, Helvetica, sans-serif", size: "12pt" };
api("/api/outlook/font").then((f) => { if (f && f.family && f.size) font = f; }).catch(() => { /* Outlook's default */ });

function toHtml(t) {
  const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  return t.replace(/\r\n?/g, "\n").replace(/\s+$/, "").split("\n")
    .map((l) => `<div style="font-family: ${font.family}; font-size: ${font.size}; color: rgb(0, 0, 0);">${l.trim() ? esc(l) : "<br>"}</div>`).join("");
}

function setStatus(text, spinning) {
  if (!statusEl) return;
  statusEl.replaceChildren();
  if (spinning) statusEl.appendChild(el("span", { cls: "spin" }));
  statusEl.appendChild(document.createTextNode(text || ""));
}

function setBusy(on) {
  S.busy = on;
  for (const b of buttons) b.disabled = on || (b.dataset.needsText === "1" && !(box && box.value.trim()));
}

function refreshDraftBits() {
  const text = box ? box.value : "";
  const n = (text.match(/\[FILL:[^\]]*\]/g) || []).length;
  if (blanksEl) {
    blanksEl.hidden = !n;
    blanksEl.textContent = n ? `${n} blank${n > 1 ? "s" : ""} to fill ([FILL: …]) before you send.` : "";
  }
  setBusy(S.busy);
}

function openUrl(u) {
  try {
    if (Office.context.ui && Office.context.ui.openBrowserWindow) { Office.context.ui.openBrowserWindow(u); return; }
  } catch (_) { /* fall through */ }
  window.open(u, "_blank", "noopener");
}

// ---- the email Outlook has open
async function load() {
  const seq = ++S.seq;
  S.busy = false;
  openLink.hidden = true;
  const item = Office.context.mailbox.item;
  if (!item) return show([p("Select an email to see SleePO's reply.")]);
  const mid = item.internetMessageId;
  if (!mid) return show([p("This item has no Message-ID, so SleePO can't match it. Open a received or sent email.")]);
  show([p("Loading…")]);
  try {
    const d = await api("/api/outlook/item?mid=" + encodeURIComponent(mid));
    if (seq !== S.seq) return;
    S.d = d;
    S.asks = [];
    if (d.found) render(d, seq); else notFound(d, seq);
  } catch (e) {
    if (seq === S.seq) show([p(`Couldn't reach SleePO: ${e.message}. Is it running?`, "note warn")]);
  }
}

function notFound(d, seq) {
  const btn = el("button", { text: "Check Mail now", onclick: async () => {
    btn.disabled = true;
    btn.textContent = "Checking…";
    try { await api("/api/refresh-mail", { method: "POST" }); } catch (_) { /* shown by the reload */ }
    if (seq === S.seq) load();
  } });
  show([
    p("SleePO doesn't have this email yet. It reads your mail from Apple Mail, which may not have synced it."),
    d.newest ? p(`Newest email SleePO has: ${when(d.newest)}.`) : null,
    el("div", { cls: "row" }, [btn]),
  ].filter(Boolean));
}

function render(d, seq) {
  openLink.hidden = false;
  openLink.onclick = (e) => { e.preventDefault(); openUrl(d.href); };
  const dr = d.draft;
  S.mode = (dr && dr.mode) || d.response || "reply";
  S.base = dr ? dr.body : "";
  S.loaded = S.base;

  const head = el("div", {}, [el("p", { cls: "subject", text: d.subject || "(no subject)" }),
                              d.from_name ? el("p", { cls: "from", text: `From ${d.from_name}` }) : null]);
  const tag = d.needs_reply
    ? el("span", { cls: "tag hot" }, [el("span", { cls: "dot" }), document.createTextNode("Waiting on you" + (d.why ? ` · ${d.why}` : ""))])
    : el("span", { cls: "tag", text: d.answered ? "Answered" : "No response needed" + (d.why ? ` · ${d.why}` : "") });

  labelEl = el("div", { cls: "label" }, [el("span", { text: sourceLabel(dr) }), el("span", { text: modeLabel(S.mode) })]);
  box = el("textarea", { spellcheck: "true", placeholder: "No reply yet. Ask SleePO to draft one below, or write your own." });
  box.value = S.base;
  box.addEventListener("input", refreshDraftBits);
  blanksEl = el("p", { cls: "note warn" });
  statusEl = el("p", { cls: "status" });

  const replyAll = el("button", { text: "Reply all with this", onclick: () => openReply(true) });
  const reply = el("button", { text: "Reply with this", onclick: () => openReply(false) });
  const copy = el("button", { text: "Copy", onclick: copyText });
  const primary = S.mode === "forward" ? copy : S.mode === "replyall" ? replyAll : reply;
  primary.classList.add("primary");
  for (const b of [replyAll, reply, copy]) b.dataset.needsText = "1";
  const acts = S.mode === "forward" ? [copy, replyAll, reply] : S.mode === "replyall" ? [replyAll, reply, copy] : [reply, replyAll, copy];

  const fwd = S.mode === "forward"
    ? p(`SleePO suggests forwarding this${dr && dr.to && dr.to.length ? ` to ${dr.to.join(", ")}` : ""}. An add-in can't open a forward: Copy, then Forward in Outlook and paste.`, "note")
    : null;

  input = el("input", { type: "text", placeholder: dr ? "What should change?" : "What should the reply say? (optional)" });
  const revise = el("button", { text: "Revise", onclick: () => generate("revise", seq) });
  const fresh = el("button", { text: dr ? "Write new" : "Draft a reply", onclick: () => generate(dr ? "fresh" : "draft", seq) });
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); generate(box.value.trim() && !(e.metaKey || e.ctrlKey) ? "revise" : (box.value.trim() ? "fresh" : "draft"), seq); }
  });
  if (!dr) fresh.classList.add("primary");
  revise.dataset.needsText = "1";
  buttons = [replyAll, reply, copy, revise, fresh];

  const notes = dr && (dr.notes || dr.why)
    ? el("details", {}, [el("summary", { cls: "muted", text: "SleePO's notes" }), p([dr.why, dr.notes].filter(Boolean).join("\n\n"), "note")])
    : null;
  const waiting = !dr && d.predraft
    ? p(d.predraft === "error" ? "SleePO's recommended reply for this email failed. Draft one below." : "SleePO hasn't written a recommended reply for this one yet.")
    : null;

  show([head, tag, labelEl, waiting, box, blanksEl, fwd, el("div", { cls: "row" }, acts), statusEl, el("hr"), input,
        el("div", { cls: "row" }, dr ? [revise, fresh] : [fresh]), notes].filter(Boolean));
  refreshDraftBits();
}

// ---- open Outlook's own reply, in the thread, with the text in it
async function openReply(all) {
  const seq = S.seq;
  const text = box.value;
  if (!text.trim()) return;
  if (text !== S.loaded) {   // his edits: kept as the reply he is working on, as in SleePO's Inbox
    try {
      await api(`/api/replies/${S.d.item_id}/working`, { method: "PUT", body: { body: text, mode: all ? "replyall" : "reply", source: "edit" } });
      S.loaded = text;
    } catch (_) { /* the reply still opens */ }
  }
  if (seq !== S.seq) return;
  try {
    const item = Office.context.mailbox.item;
    if (all) item.displayReplyAllForm({ htmlBody: toHtml(text) });
    else item.displayReplyForm({ htmlBody: toHtml(text) });
    setStatus("Opened as your reply in Outlook. Check it, then send it from there.");
  } catch (e) {
    setStatus(`Outlook didn't open the reply: ${e.message}`);
  }
}

async function copyText() {
  try {
    await navigator.clipboard.write([new ClipboardItem({
      "text/plain": new Blob([box.value], { type: "text/plain" }), "text/html": new Blob([toHtml(box.value)], { type: "text/html" }) })]);
  }
  catch (_) { box.select(); document.execCommand("copy"); }
  setStatus("Copied.");
}

// ---- change it: the Inbox's own writer (replies.start), polled as its job
async function generate(kind, seq) {
  if (S.busy || seq !== S.seq) return;
  const ask = input.value.trim();
  const cur = box.value;
  if (kind === "revise" && !ask) { input.focus(); setStatus("Say what should change, then Revise."); return; }
  const body = { item_id: S.d.item_id, instructions: ask, mode: S.mode };
  if (kind === "revise") Object.assign(body, { current: cur, base: S.base, history: S.asks.slice(-5) });
  else if (kind === "fresh") body.shown = cur;
  setBusy(true);
  setStatus(kind === "revise" ? "Revising…" : "Writing…", true);
  try {
    const { job } = await api("/api/replies/generate", { method: "POST", body });
    let j = null;
    for (let i = 0; i < 240; i++) {
      await sleep(1500);
      if (seq !== S.seq) return;   // he moved to another email; the run finishes on the server and is kept with that email
      j = await api("/api/replies/jobs/" + encodeURIComponent(job));
      if (!j.running) break;
    }
    if (!j || j.running) { setStatus("Still writing. Open this email again in a minute."); return; }
    if (!j.ok) { setStatus(j.error || "No reply came back. Try again."); return; }
    if (ask) S.asks.push(ask);
    input.value = "";
    if (box.value.trim() && box.value !== cur) {   // he changed the text while it was being written: his stays, the new one is offered
      const mine = box.value;
      S.loaded = j.held ? S.loaded : j.body;   // kept with SleePO when he opens the reply
      setStatus("You changed the text while SleePO was writing, so yours is kept. ");
      statusEl.append(el("button", { text: "Use the new version", onclick: () => {
        if (seq !== S.seq) return;
        box.value = j.body; S.base = j.body; S.loaded = j.held ? mine : j.body;
        setStatus("The new version is in."); refreshDraftBits();
      } }));
      return;
    }
    box.value = j.body;
    S.base = S.loaded = j.body;
    labelEl.firstChild.textContent = sourceLabel({ source: "generated", at: new Date().toISOString() });
    setStatus(j.unchanged ? "Little to change." : kind === "revise" ? "Revised." : "Written.");
  } catch (e) {
    setStatus(e.message);
  } finally {
    if (seq === S.seq) { setBusy(false); refreshDraftBits(); }
  }
}

if (typeof Office === "undefined") {
  show([p("Office.js didn't load, so this pane can only run inside Outlook.", "note warn")]);
} else {
  Office.onReady((info) => {
    if (info.host !== Office.HostType.Outlook) { show([p("Open SleePO from Outlook.")]); return; }
    load();
    try { Office.context.mailbox.addHandlerAsync(Office.EventType.ItemChanged, () => load()); } catch (_) { /* not pinned */ }
  });
}
