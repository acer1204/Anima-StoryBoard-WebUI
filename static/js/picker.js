// The page 選詞: click words together. A click puts the word into the prompt itself, a second click takes it out again.
import { t, title, lang } from './i18n.js';
import { h, fill, fail } from './ui.js';
import { S, api } from './state.js';
import { promptBox } from './chips.js';
import { wordsIn, form, add, remove, swap } from './words-text.js';

const ADULT = 'darkarts.adult';     // '1': the category 成人 stays open in this browser
const FEW = 30;                     // so many words of a group are shown at first
const COLOURS = { black: '#222', white: '#fff', grey: '#8b8b8b', red: '#d3342f', pink: '#f29bbb', orange: '#ee8a2c', yellow: '#f3d447', green: '#46a24f', aqua: '#5fd4d6', blue: '#3b6fd8', purple: '#8a52c4', brown: '#7d5236',
  silver: '#c9ced6', gold: '#d8ac3c', light_blue: '#a5d3f5', dark_blue: '#1f2f6b', light_green: '#a9e0a0', dark_green: '#1f5a32', light_purple: '#cbaaeb', light_brown: '#b98a63' };
let shelves = null;
let adultOpen = (() => { try { return localStorage.getItem(ADULT) === '1'; } catch { return false; } })();
let open = 0;
let search = '';
let side = 'prompt';
const STEP = 200;                   // and so many more with each click
const more = new Map();             // group: how many of its words are shown

const english = text => text.replaceAll('\\', '');
const squeeze = text => text.toLowerCase().replaceAll('_', ' ').replace(/[\s色的]/g, '');

// 40,000 words: what is compared again and again is made only once.
function prepare(all) {
  for (const s of all) for (const g of s.groups) for (const x of g.items) {
    x.forms = [x.text, ...(x.looks || []).map(l => l[1])].map(text => [form(text), text]);
    x.find = squeeze(`${x.zh} ${x.also || ''} ${english(x.text)}`);
  }
  return all;
}

export function page() {
  const root = h('div', { class: 'sheet builder own' });
  const nav = h('nav', { class: 'cats', 'aria-label': t`分類` });
  const list = h('div', { class: 'subjects' });
  const sides = h('div', { class: 'segments' });
  const place = h('div', {});
  const NAMES = { prompt: t`想畫什麼`, negative: t`不要的內容` };
  const makeBox = () => promptBox(side, { label: NAMES[side], placeholder: t`點中間的詞，或在這裡打字`, changed: () => drawAll() });
  let box = makeBox();
  let known = new Set();

  let front = new Set();        // words that were there when the list was made stand first; one that is clicked stays where it is
  const inside = item => item.forms.filter(f => known.has(f[0])).map(f => f[1]);
  const change = text => { clicked = true; box.write(text); clicked = false; };
  let clicked = false;

  function press(item) {
    const there = inside(item);
    change(there.length ? there.reduce(remove, S[side]) : add(S[side], item.text));
  }
  function wear(item, text) {         // a colour in place of the one that is there
    const [now, ...rest] = inside(item);
    change(now === text ? S[side] : swap(rest.reduce(remove, S[side]), now, text));
  }

  function chip(item, id) {
    const now = inside(item);
    return h('button', { type: 'button', class: 'chip word', id, 'aria-pressed': String(now.length > 0), title: item.loose ? t`一般的描述，不是標籤，效果比較不固定` : lang() === 'zh' && item.also || '', onclick: () => press(item) }, lang() === 'zh' ? [h('span', {}, item.zh), h('small', {}, english(now[0] || item.text))] : h('span', {}, english(now[0] || item.text)));
  }

  const name = item => lang() === 'zh' ? item.zh : english(item.text);
  function looks(item, id) {
    const now = inside(item);
    const one = (label, text, colour) => h('button', { type: 'button', class: 'look', id: `${id} ${colour}`, 'aria-pressed': String(now.includes(text)), title: english(text), onclick: () => wear(item, text) },
      COLOURS[colour] && h('i', { style: `background:${COLOURS[colour]}` }), label);
    return h('div', { class: 'looks', role: 'group', 'aria-label': t`${name(item)}的顏色和花樣` }, h('b', {}, name(item)), one(t`不指定`, item.text, 'none'), item.looks.map(([label, text, colour]) => one(lang() === 'zh' ? label : colour.replaceAll('_', ' '), text, colour)));
  }

  function group(g, key, heading) {
    const total = g.items.length;
    const limit = total <= FEW + 6 ? total : more.get(key) || FEW;
    const next = total - limit <= STEP + 50 ? total : limit + STEP;
    const items = [...g.items.filter(x => front.has(x.text)), ...g.items.filter(x => !front.has(x.text))];
    const shown = items.filter((x, i) => i < limit || inside(x).length);
    return h('section', { class: 'shelf' }, h('h3', {}, heading),
      h('div', { class: 'chips' }, shown.map(x => [chip(x, `w ${key} ${x.text}`), x.looks && inside(x).length > 0 && looks(x, `l ${key} ${x.text}`)]),
        limit < total && h('button', { type: 'button', class: 'chip rest', id: `m ${key}`, onclick: () => { more.set(key, next); drawList(); } }, next === total ? t`看全部 ${total} 個` : t`再看 ${STEP} 個（共 ${total} 個）`),
        limit > FEW && total > FEW + 6 && h('button', { type: 'button', class: 'chip rest', id: `c ${key}`, onclick: () => { more.delete(key); drawList(); } }, t`收起`)));
  }

  function openAdult(yes) {
    adultOpen = yes;
    try { localStorage.setItem(ADULT, yes ? '1' : '0'); } catch { /* private window */ }
    drawList();
    if (!search) list.scrollTop = 0;      // in a search the words appear where the button was
  }
  const closed = text => h('div', { class: 'shut' }, h('p', {}, text), h('button', { type: 'button', id: 'adult', onclick: () => openAdult(true) }, t`展開`));

  function results() {
    const q = squeeze(search);
    const first = [];       // groups with exactly this word
    const out = [];
    let hidden = 0;
    for (const s of shelves) for (const g of s.groups) {
      const items = [];
      for (const x of g.items) {
        if (x.find.includes(q)) items.push(x);
        for (const [label, text] of x.looks || []) if (squeeze(label + x.zh) === q || (q.length > 2 && squeeze(english(text)) === q)) items.push({ text, zh: label + x.zh, also: '', forms: [[form(text), text]] });
      }
      const same = x => squeeze(x.zh) === q || squeeze(english(x.text)) === q;
      items.sort((a, b) => same(b) - same(a));
      if (s.adult && !adultOpen) hidden += items.length;
      else if (items.length) (same(items[0]) ? first : out).push(group({ items }, `s ${s.name} ${g.name}`, s.name === g.name ? title(s.name) : t`${title(s.name)}：${title(g.name)}`));
    }
    out.unshift(...first);
    if (hidden) return [...out, closed(t`「成人」分類裡還有 ${hidden} 個，展開後才會列出。`)];
    return out.length ? out : [h('p', { class: 'muted' }, t`這裡沒有。在右邊的框裡打字，可以找全部的標籤。`)];
  }

  function drawNav() {
    const left = nav.scrollLeft;        // on a phone the categories are one long line
    fill(nav, shelves.map((s, i) => {
      const n = s.groups.reduce((sum, g) => sum + g.items.filter(x => inside(x).length).length, 0);
      return h('button', { type: 'button', 'aria-pressed': String(!search && i === open), onclick: () => { open = i; search = ''; sortFront(); find.value = ''; drawNav(); drawList(); list.scrollTop = 0; } }, h('span', {}, title(s.name)), n > 0 && h('b', {}, n));
    }));
    nav.scrollLeft = left;
  }
  function drawList() {
    const focus = document.activeElement?.id;
    const top = list.scrollTop;
    const page = window.scrollY;
    const s = shelves[open];
    fill(list, search ? results() : s.adult && !adultOpen ? closed(t`這裡是裸露和性行為的詞，未滿 18 歲請勿展開。`) : [
      s.adult && h('div', { class: 'chips' }, h('button', { type: 'button', class: 'chip', id: 'adult', onclick: () => openAdult(false) }, t`收起成人分類`)),
      s.groups.map(g => group(g, `${s.name} ${g.name}`, title(g.name)))]);
    list.scrollTop = top;
    window.scrollTo(0, page);
    if (focus && !root.contains(document.activeElement)) document.getElementById(focus)?.focus({ preventScroll: true });
  }
  const sortFront = () => { front = new Set(shelves[open].groups.flatMap(g => g.items).filter(x => inside(x).length).map(x => x.text)); };
  function drawSides() {
    fill(sides, Object.entries(NAMES).map(([id, text]) => h('button', { type: 'button', 'aria-pressed': String(side === id), onclick: () => { side = id; box = makeBox(); drawSides(); drawAll(); } }, text)));
    fill(place, box.el);
  }
  function drawAll() {
    if (!shelves) return;
    known = wordsIn(S[side]);
    if (!clicked) sortFront();
    drawNav();
    drawList();
  }

  const find = h('input', { type: 'search', placeholder: t`搜尋，例如：白襯衫`, 'aria-label': t`搜尋`, value: search, oninput: () => { search = find.value.trim(); drawNav(); drawList(); list.scrollTop = 0; } });
  root.append(h('div', { class: 'builder-left' }, find, nav), list,
    h('aside', { class: 'result' }, sides, place, h('small', {}, t`和「生成」頁是同一段文字，兩邊都可以改。`)));
  drawSides();
  (async () => {
    try {
      shelves ||= prepare(await api('/api/picker'));
      drawAll();
    } catch (error) { fill(list, h('p', { class: 'muted' }, error.message)); fail(error); }
  })();
  return root;
}
