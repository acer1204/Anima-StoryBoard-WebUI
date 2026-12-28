// Suggestions under a prompt box while typing, in English or Chinese. Used by every textarea with data-tags.
import { t, lang, chinese } from './i18n.js';
import { h, fill } from './ui.js';
import { api, on } from './state.js';

const KEY = 'darkarts.tags';
export const wanted = () => localStorage.getItem(KEY) !== '0';
export const want = on => { localStorage.setItem(KEY, on ? '1' : '0'); close(); };

const KIND = { '-1': () => t`一次全加`, 1: () => t`畫師`, 3: () => t`作品`, 4: () => t`角色`, 5: () => t`畫質` };
const BREAK = /[,，、;；\n]/;
const list = h('div', { class: 'suggest', role: 'listbox', id: 'suggest' });
let box = null, found = null, at = -1, turn = 0, timer;

// What is being written: from the last comma to the cursor, without brackets in front.
function part() {
  if (box.selectionStart !== box.selectionEnd) return null;
  const end = box.selectionStart;
  let start = end;
  while (start && !BREAK.test(box.value[start - 1])) start -= 1;
  const text = box.value.slice(start, end);
  const lead = /^[\s([{|]*/.exec(text)[0].length;
  const q = text.slice(lead);
  return !q.trim() || q.indexOf(':') > 0 || /\s\s$/.test(q) ? null : { start: start + lead, end, q, bracket: /[([{]/.test(text.slice(0, lead)) };       // after a colon comes a weight
}

function close() {
  turn += 1;
  clearTimeout(timer);
  list.remove();
  box?.removeAttribute('aria-expanded');
  box?.removeAttribute('aria-activedescendant');
  found = null;
}

function place() {
  if (!found) return;
  if (!box.isConnected) return close();
  const r = box.getBoundingClientRect();
  const view = window.visualViewport;
  const bottom = view ? view.height + view.offsetTop : innerHeight;
  const below = bottom - r.bottom - 10, above = r.top - 10 - (view?.offsetTop || 0);
  const up = below < 180 && above > below;
  const width = Math.min(Math.max(r.width, 340), innerWidth - 16);        // the box for one more word can be small
  Object.assign(list.style, { left: `${Math.max(8, Math.min(r.left, innerWidth - width - 8))}px`, width: `${width}px`, maxHeight: `${Math.max(110, Math.min(360, up ? above : below))}px`,
    top: up ? 'auto' : `${Math.min(r.bottom + 4, bottom - 114)}px`, bottom: up ? `${innerHeight - r.top + 4}px` : 'auto' });
}

function mark(i, scroll) {
  at = i;
  [...list.children].forEach((el, n) => el.setAttribute('aria-selected', String(n === i)));
  if (i < 0) box.removeAttribute('aria-activedescendant'); else box.setAttribute('aria-activedescendant', `suggest-${i}`);
  if (scroll) list.children[i]?.scrollIntoView({ block: 'nearest' });
}

const number = n => lang() === 'en' ? new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 }).format(n) : n >= 1e4 ? `${Math.round(n / 1e4)} 萬` : n >= 1000 ? `${(n / 1000).toFixed(1)} 千` : String(n);

async function look() {
  const now = box && document.activeElement === box && part();
  if (!now) return close();
  const mine = ++turn;
  let answer;
  try { answer = await api('/api/tags?q=' + encodeURIComponent(now.q)); } catch { return close(); }       // typing goes on without suggestions
  if (mine !== turn || document.activeElement !== box) return;
  if (!answer.rows.length) return close();
  found = { ...answer, start: now.end - answer.used, end: now.end, bracket: now.bracket };
  fill(list, ...answer.rows.map((r, i) => h('div', { class: 'tag-row', role: 'option', id: `suggest-${i}`, onpointerdown: e => e.preventDefault(), onclick: () => take(i) },
    h('b', {}, r.text.replaceAll('\\', '')), h('span', {}, chinese(r.zh)), r.only && h('small', { class: 'only', title: t`Danbooru 沒有這個標籤，Anima 不一定認得` }, t`只在 Gelbooru`), h('small', {}, KIND[r.kind]?.() || number(r.count)))));
  (box.closest('dialog') || document.body).append(list);      // only inside an open dialog it is on top
  list.scrollTop = 0;
  list.setAttribute('aria-label', t`標籤建議`);
  box.setAttribute('aria-expanded', 'true');
  mark(answer.whole ? 0 : -1);        // in a sentence Enter stays a new line until a word is chosen
  place();
}

function take(i) {
  const { start, whole, bracket } = found;
  let { end } = found;
  const text = found.rows[i].text;
  while (end < box.value.length && /[^\s,，、;；()[\]{}:|]/.test(box.value[end])) end += 1;      // the rest of the word the cursor is in
  const next = box.value.slice(end);
  const tail = whole && !bracket && !/^\s*([,，、;；)\]}:|])/.test(next) ? ', ' : '';      // in a bracket a weight may follow
  close();
  box.focus();
  box.setSelectionRange(start, end);
  if (!document.execCommand('insertText', false, text + tail)) {       // execCommand keeps Ctrl+Z working
    box.setRangeText(text + tail, start, end, 'end');
    box.dispatchEvent(new Event('input', { bubbles: true }));
  }
  close();
}

const later = () => { clearTimeout(timer); timer = setTimeout(look, 90); };
document.addEventListener('input', e => {
  if (e.target.dataset?.tags === undefined || !wanted()) return;
  if (box !== e.target) { close(); box = e.target; }
  if (e.inputType === 'insertFromPaste' || e.inputType?.startsWith('history')) return close();
  if (!e.isComposing) later();
});
document.addEventListener('compositionend', e => { if (e.target === box && wanted()) later(); });
document.addEventListener('keydown', e => {
  if (!found || e.target !== box || e.isComposing || e.ctrlKey || e.metaKey || e.altKey) return;
  const n = found.rows.length;
  if (e.key === 'ArrowDown') mark((at + 1) % n, true);
  else if (e.key === 'ArrowUp') mark(at <= 0 ? n - 1 : at - 1, true);
  else if (e.key === 'Tab' && !e.shiftKey) take(Math.max(at, 0));
  else if (e.key === 'Enter' && !e.shiftKey && at >= 0) take(at);
  else if (e.key === 'Escape') close();
  else { if (['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) close(); return; }
  e.preventDefault();
  e.stopPropagation();
}, true);
document.addEventListener('focusout', e => { if (e.target === box) close(); });
on('lang', close);
document.addEventListener('pointerdown', e => { if (found && e.target === box) close(); });
document.addEventListener('scroll', e => { if (e.target !== list) place(); }, true);
window.addEventListener('resize', place);
window.visualViewport?.addEventListener('resize', place);
