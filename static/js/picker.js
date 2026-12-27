// The page 選詞: click words together. A click puts the word into the prompt itself, a second click takes it out again.
import { h, fill, icon, fail } from './ui.js';
import { S, api, set, picked } from './state.js';
import { wordsIn, has, add, remove, swap } from './words-text.js';
import * as random from './builder.js';

const KEY = 'darkarts.words';       // which of the two ways was used last
const ADULT = 'darkarts.adult';     // '1': the category 成人 stays open in this browser
const FEW = 30;                     // so many words of a group are shown at first
const COLOURS = { black: '#222', white: '#fff', grey: '#8b8b8b', red: '#d3342f', pink: '#f29bbb', orange: '#ee8a2c', yellow: '#f3d447', green: '#46a24f', aqua: '#5fd4d6', blue: '#3b6fd8', purple: '#8a52c4', brown: '#7d5236',
  silver: '#c9ced6', gold: '#d8ac3c', light_blue: '#a5d3f5', dark_blue: '#1f2f6b', light_green: '#a9e0a0', dark_green: '#1f5a32', light_purple: '#cbaaeb', light_brown: '#b98a63' };
let shelves = null;
let adultOpen = (() => { try { return localStorage.getItem(ADULT) === '1'; } catch { return false; } })();
let open = 0;
let search = '';
let side = 'prompt';
const whole = new Set();            // groups that are shown completely

const way = () => { try { return localStorage.getItem(KEY) === 'random' ? 'random' : 'own'; } catch { return 'own'; } };
const go = to => { try { localStorage.setItem(KEY, to); } catch { /* private window */ } };
export const goRandom = () => go('random');
export const goOwn = () => go('own');

export function page() {
  const root = h('div', { class: 'words' });
  const draw = () => {
    const now = way();
    const tabs = h('div', { class: 'segments ways' }, [['own', '自己選'], ['random', `隨機靈感${now === 'own' && picked() ? `（${picked()} 項）` : ''}`]].map(([id, title]) => h('button', { type: 'button', 'aria-pressed': String(now === id), onclick: () => { go(id); draw(); } }, title)));
    root.replaceChildren(now === 'random' ? random.page(tabs) : own(tabs));
  };
  draw();
  return root;
}

const squeeze = text => text.toLowerCase().replaceAll('_', ' ').replace(/[\s色的]/g, '');

function own(tabs) {
  const root = h('div', { class: 'sheet builder own' });
  const nav = h('nav', { class: 'cats', 'aria-label': '分類' });
  const list = h('div', { class: 'subjects' });
  const chosen = h('div', { class: 'chips' });
  const title = h('h3', { class: 'grow' }, '提示詞');
  const back = h('button', { type: 'button', disabled: true, onclick: () => { if (!before) return; set(before); before = null; drawAll(true); } }, icon('again'), '復原');
  const box = h('textarea', { data: { tags: '' }, rows: 7, oninput: () => { before = null; set({ [side]: box.value }); drawAll(); } });
  const sides = h('div', { class: 'segments' });
  let before = null;
  let known = new Set();

  const change = text => { before = { [side]: S[side] }; set({ [side]: text }); drawAll(true); };
  const forms = item => [item.text, ...(item.looks || []).map(l => l[1])];
  const inside = item => forms(item).filter(t => has(known, t));
  const all = () => shelves.flatMap(s => s.groups.flatMap(g => g.items));

  function press(item) {
    const there = inside(item);
    change(there.length ? there.reduce(remove, S[side]) : add(S[side], item.text));
  }
  function wear(item, text) {         // a colour in place of the one that is there
    const [now, ...rest] = inside(item);
    change(now === text ? S[side] : swap(rest.reduce(remove, S[side]), now, text));
  }
  const english = text => text.replaceAll('\\', '');

  function chip(item, id, label = item.zh) {
    const now = inside(item);
    return h('button', { type: 'button', class: 'chip word', id, 'aria-pressed': String(now.length > 0), title: item.also || '', onclick: () => press(item) }, h('span', {}, label), h('small', {}, english(now[0] || item.text)));
  }

  function looks(item, id) {
    const now = inside(item);
    const one = (label, text, name) => h('button', { type: 'button', class: 'look', id: `${id} ${name}`, 'aria-pressed': String(now.includes(text)), title: english(text), onclick: () => wear(item, text) },
      COLOURS[name] && h('i', { style: `background:${COLOURS[name]}` }), label);
    return h('div', { class: 'looks', role: 'group', 'aria-label': `${item.zh}的顏色和花樣` }, h('b', {}, item.zh), one('不指定', item.text, 'none'), item.looks.map(([label, text, name]) => one(label, text, name)));
  }

  function group(g, key, name) {
    const full = whole.has(key) || g.items.length <= FEW + 6;
    const shown = full ? g.items : g.items.filter((x, i) => i < FEW || inside(x).length);
    return h('section', { class: 'shelf' }, h('h3', {}, name),
      h('div', { class: 'chips' }, shown.map(x => [chip(x, `w ${key} ${x.text}`), x.looks && inside(x).length > 0 && looks(x, `l ${key} ${x.text}`)]),
        g.items.length > FEW + 6 && h('button', { type: 'button', class: 'chip rest', id: `m ${key}`, onclick: () => { full ? whole.delete(key) : whole.add(key); drawList(); } }, full ? '收起' : `看全部 ${g.items.length} 個`)));
  }

  function openAdult(yes) {
    adultOpen = yes;
    try { localStorage.setItem(ADULT, yes ? '1' : '0'); } catch { /* private window */ }
    drawList();
    if (!search) list.scrollTop = 0;      // in a search the words appear where the button was
  }
  const closed = text => h('div', { class: 'shut' }, h('p', {}, text), h('button', { type: 'button', id: 'adult', onclick: () => openAdult(true) }, '展開'));

  function results() {
    const q = squeeze(search);
    const out = [];
    let hidden = 0;
    for (const s of shelves) for (const g of s.groups) {
      const items = [];
      for (const x of g.items) {
        if (squeeze(`${x.zh} ${x.also} ${english(x.text)}`).includes(q)) items.push(x);
        for (const [label, text] of x.looks || []) if (squeeze(label + x.zh) === q || (q.length > 2 && squeeze(english(text)) === q)) items.push({ text, zh: label + x.zh, also: '' });
      }
      if (s.adult && !adultOpen) hidden += items.length;
      else if (items.length) out.push(group({ items }, `s ${s.name} ${g.name}`, s.name === g.name ? s.name : `${s.name}：${g.name}`));
    }
    if (hidden) return [...out, closed(`「成人」分類裡還有 ${hidden} 個，展開後才會列出。`)];
    return out.length ? out : [h('p', { class: 'muted' }, '這裡沒有。在右邊的框裡打字，可以找全部的標籤。')];
  }

  function drawNav() {
    const left = nav.scrollLeft;        // on a phone the categories are one long line
    fill(nav, shelves.map((s, i) => {
      const n = s.groups.reduce((sum, g) => sum + g.items.filter(x => inside(x).length).length, 0);
      return h('button', { type: 'button', 'aria-pressed': String(!search && i === open), onclick: () => { open = i; search = ''; find.value = ''; drawNav(); drawList(); list.scrollTop = 0; } }, h('span', {}, s.name), n > 0 && h('b', {}, n));
    }));
    nav.scrollLeft = left;
  }
  function drawList() {
    const focus = document.activeElement?.id;
    const top = list.scrollTop;
    const page = window.scrollY;
    const s = shelves[open];
    fill(list, search ? results() : s.adult && !adultOpen ? closed('這裡是裸露和性行為的詞，未滿 18 歲請勿展開。') : [
      s.adult && h('div', { class: 'chips' }, h('button', { type: 'button', class: 'chip', id: 'adult', onclick: () => openAdult(false) }, '收起成人分類')),
      s.groups.map(g => group(g, `${s.name} ${g.name}`, g.name))]);
    list.scrollTop = top;
    window.scrollTo(0, page);
    if (focus && !root.contains(document.activeElement)) document.getElementById(focus)?.focus({ preventScroll: true });
  }
  function drawText(write) {
    const here = all().map(x => [x, inside(x)]).filter(([, t]) => t.length);
    if (write) box.value = S[side];
    const name = side === 'prompt' ? '想畫什麼' : '不要的內容';
    box.setAttribute('aria-label', name);
    back.disabled = !before;
    fill(sides, [['prompt', '想畫什麼'], ['negative', '不要的內容']].map(([id, text]) => h('button', { type: 'button', 'aria-pressed': String(side === id), onclick: () => { side = id; before = null; drawAll(true); } }, text)));
    fill(chosen, here.length ? here.map(([x, t]) => h('button', { type: 'button', class: 'chip', title: `拿掉 ${english(t[0])}`, onclick: () => press(x) }, (x.looks?.find(l => l[1] === t[0])?.[0] || '') + x.zh, icon('close'))) : h('small', {}, '點中間的詞就會加進來，可以選很多個。'));
  }
  function drawAll(write) {
    if (!shelves) return;
    known = wordsIn(S[side]);
    drawNav();
    drawList();
    drawText(write);
  }

  const find = h('input', { type: 'search', placeholder: '搜尋，例如：白襯衫', 'aria-label': '搜尋', value: search, oninput: () => { search = find.value.trim(); drawNav(); drawList(); list.scrollTop = 0; } });
  root.append(h('div', { class: 'builder-left' }, tabs, find, nav), list,
    h('aside', { class: 'result' }, sides, h('div', { class: 'row' }, title, back), box, h('h3', {}, '已選，點一下拿掉'), chosen, h('small', {}, '和「生成」頁是同一段文字，兩邊都可以改。')));
  (async () => {
    try {
      shelves ||= await api('/api/picker');
      drawAll(true);
    } catch (error) { fill(list, h('p', { class: 'muted' }, error.message)); fail(error); }
  })();
  return root;
}
