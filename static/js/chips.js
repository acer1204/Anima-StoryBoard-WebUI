// The prompt as single words: x takes one out, a double click changes it. The text itself stays the only truth, so nothing the user wrote gets lost or rearranged.
import { t, chinese } from './i18n.js';
import { h, fill, icon } from './ui.js';
import { S, api, set } from './state.js';
import { parts, inner, cut, glue, open } from './words-text.js';

const KEY = 'darkarts.write';       // 'text': one box of text instead of single words
const asText = () => { try { return localStorage.getItem(KEY) === 'text'; } catch { return false; } };
const past = { prompt: [], negative: [] };      // the texts before each change

const names = new Map();            // word: { text, zh, shelf } from the server
export let order = [];
export async function learn(words) {
  const unknown = [...new Set(words)].filter(w => !names.has(w));
  for (let i = 0; i < unknown.length; i += 500) {
    const some = unknown.slice(i, i + 500);
    const answer = await api('/api/sort', { method: 'POST', body: { words: some } });
    order = answer.order;
    some.forEach((w, n) => names.set(w, answer.rows[n]));
  }
  return words.map(w => names.get(w));
}
const plain = text => text.replaceAll('\\(', '(').replaceAll('\\)', ')');

export function promptBox(side, { label = t`想畫什麼`, placeholder = '', changed: tell = () => {}, clear = false } = {}) {
  const root = h('div', { class: 'prompt-box' });
  const back = h('button', { type: 'button', class: 'link', onclick: undo }, icon('again'), t`復原`);
  const empty = clear && h('button', { type: 'button', class: 'link', title: t`清除全部的「${label}」`, onclick: () => write('') }, t`清除`);
  const mark = () => { if (empty) empty.hidden = !S[side].trim(); };
  const changed = () => { mark(); tell(); };
  const flow = h('div', { class: 'flow', role: 'group', 'aria-label': label, onclick: e => { if (e.target === flow) entry.focus(); } });
  const entry = h('textarea', { class: 'entry', data: { tags: '' }, rows: 1, 'aria-label': t`${label}：加入新的詞`, oninput: typing, onblur: commit, onkeydown: e => {
    if (e.key === 'Enter' && !e.isComposing && !e.ctrlKey && !e.metaKey) { e.preventDefault(); commit(); }
  } });
  let base = null;          // the text before the word that is being typed
  let editing = null;       // finishes the word that is being changed

  const last = () => past[side].at(-1);
  function record(before) {
    if (before === S[side]) return;
    past[side].push([before, S[side]]);
    if (past[side].length > 50) past[side].shift();
  }
  function write(text) {
    settle();
    const before = S[side];
    set({ [side]: text });
    record(before);
    draw();
    changed();
  }
  function undo() {
    settle();
    if (last()?.[1] !== S[side]) return;
    set({ [side]: past[side].pop()[0] });
    draw();
    changed();
  }
  const settle = () => { if (document.activeElement === area) area.blur(); editing?.(true, false); commit(); };

  // ---- a new word at the end; it counts from the first letter on, so nothing is missing when 生成 is pressed
  function typing(e) {
    const text = entry.value;
    if (base === null) { if (!text.trim()) return; base = S[side]; }
    set({ [side]: text.trim() ? glue(base, text) : base });
    if (!text.trim()) base = null;
    if (!e.isComposing && !open(text) && (/[,，、\n]\s*$/.test(text) || (e.inputType === 'insertFromPaste' && /[,，、\n]/.test(text)))) commit();
    else changed();
  }
  function commit() {
    if (base === null) { entry.value = ''; return; }
    const before = base;
    const text = entry.value.replace(/[\s,，、]+$/, '');
    base = null;
    entry.value = '';
    set({ [side]: text.trim() ? glue(before, text) + ', ' : before });
    record(before);
    draw();
    changed();
  }

  function edit(index, el) {
    settle();
    const text = S[side];
    const part = parts(text)[index];
    if (!part) return;
    el = flow.querySelectorAll('.part')[index] || el;
    const box = h('textarea', { class: 'entry part-edit', data: { tags: '' }, rows: 1, 'aria-label': t`修改這個詞`, value: text.slice(part.start, part.end) });
    const finish = editing = (keep, redraw = true) => {
      if (editing !== finish) return;
      editing = null;
      const word = box.value.replace(/^[\s,，、]+|[\s,，、]+$/g, '');
      if (keep && S[side] === text) {
        set({ [side]: word ? text.slice(0, part.start) + word + text.slice(part.end) : cut(text, part) });
        record(text);
      }
      if (redraw) { draw(); changed(); }
    };
    box.addEventListener('blur', () => finish(true));
    box.addEventListener('keydown', e => {
      if (e.isComposing || !['Enter', 'Escape'].includes(e.key) || e.ctrlKey || e.metaKey) return;
      e.preventDefault();
      finish(e.key === 'Enter');
      flow.querySelectorAll('.part > button:first-child')[index]?.focus();
    });
    el.replaceWith(box);
    box.focus();
    box.select();
  }
  function drop(index, word) {
    settle();
    const all = parts(S[side]);
    const same = p => p && S[side].slice(p.start, p.end) === word;
    const part = same(all[index]) ? all[index] : all.find(same);        // the word before may just have become two
    if (part) write(cut(S[side], part));
  }

  function draw() {
    root.classList.toggle('as-text', asText());
    back.disabled = last()?.[1] !== S[side];
    mark();
    if (asText()) { if (document.activeElement !== area) area.value = S[side]; return; }
    const text = S[side];
    const list = parts(text);
    const words = list.map(p => inner(text.slice(p.start, p.end)));
    const chips = list.map((p, i) => {
      const word = text.slice(p.start, p.end);
      const zh = chinese(names.get(words[i])?.zh);
      return [p.line && i > 0 && h('i', { class: 'line' }), h('span', { class: 'part' },
        h('button', { type: 'button', title: t`點兩下可以修改`, 'aria-label': t`${zh ? zh + ' ' : ''}${plain(word)}，按 Enter 修改`, ondblclick: e => edit(i, e.currentTarget.parentNode), onkeydown: e => {
          if (e.key === 'Enter' || e.key === 'F2') { e.preventDefault(); edit(i, e.currentTarget.parentNode); }
          if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); drop(i, word); (flow.querySelectorAll('.part > button:first-child')[i] || entry).focus(); }
        } }, zh && h('b', {}, zh), h('span', {}, plain(word))),
        h('button', { type: 'button', class: 'x', 'aria-label': t`移除 ${plain(word)}`, onpointerdown: e => e.preventDefault(), onclick: () => drop(i, word) }, icon('close')))];
    }).flat().filter(Boolean);
    const top = flow.scrollTop;
    while (flow.firstChild && flow.firstChild !== entry) flow.firstChild.remove();
    if (!entry.isConnected && entry.parentNode !== flow) flow.append(entry);
    entry.before(...chips);
    entry.placeholder = list.length ? t`再加一個詞…` : placeholder;
    flow.scrollTop = top;
    if (words.some(w => !names.has(w))) learn(words).then(() => { if (S[side] === text && !editing) draw(); }).catch(() => { /* the words are shown without Chinese */ });
  }

  let start = null;
  const area = h('textarea', { data: { tags: '' }, rows: 7, placeholder, 'aria-label': label, value: S[side], onfocus: () => { start = S[side]; }, oninput: () => { start ??= S[side]; set({ [side]: area.value }); changed(); },
    onblur: () => { if (start !== null) record(start); start = null; back.disabled = last()?.[1] !== S[side]; } });
  const ways = h('div', { class: 'segments small' });
  const drawWays = () => fill(ways, [['chips', t`標籤`], ['text', t`文字`]].map(([id, name]) => h('button', { type: 'button', 'aria-pressed': String(asText() === (id === 'text')), onclick: () => {
    settle();
    try { localStorage.setItem(KEY, id); } catch { /* private window */ }
    drawWays();
    draw();
  } }, name)));
  drawWays();
  root.append(h('div', { class: 'row' }, h('span', { class: 'title grow' }, label), back, empty, ways), flow, area);
  draw();
  return { el: root, draw, write };
}
