// Prompt picker page ("DaSiWa Wildcard & Preset Prompt Builder").
import { h, fill, icon, toggle, fail, toast } from './ui.js';
import { S, api, save, picked } from './state.js';
import { CATEGORY, SUBJECT } from './words.js';

const ADULT = new Set(['NSFW', 'Intimate Backgrounds', 'Body Visibility']);
const adultKey = key => ADULT.has(key.split('/')[0]) || key.includes('Lingerie');
const uniform = key => key.startsWith('Wardrobe/School');
let library = null;
let open = '';
let search = '';
let withAdult = false;
let turn = 0;
const expanded = new Set();     // items whose candidates are shown

export const words = () => api('/api/words', { method: 'POST', body: { prompt: S.prompt, negative: S.negative, loras: S.loras, builder: S.builder } });
const b = () => S.builder;
const count = c => Object.entries(b().state).filter(([k, v]) => v.enabled && k.startsWith(c + '/')).length;
const subject = name => SUBJECT[name] || name.replace(/^Negative: /, '');

// Lists are not rebuilt while a mouse button is down, or the click would be lost.
let pointer = false;
let later = null;
addEventListener('pointerdown', () => { pointer = true; }, true);
for (const name of ['pointerup', 'pointercancel']) addEventListener(name, () => setTimeout(() => { pointer = false; const run = later; later = null; run?.(); }, 0), true);
const calm = run => { if (pointer) later = run; else run(); };

export function page(tabs) {
  const root = h('div', { class: 'sheet builder' });
  const side = h('nav', { class: 'cats', 'aria-label': '分類' });
  const list = h('div', { class: 'subjects' });
  const result = h('aside', { class: 'result' });
  let now = { picks: {}, positive: '', negative: '' };

  async function refresh() {
    const mine = ++turn;
    try {
      const answer = await words();
      if (mine === turn) { now = answer; calm(drawAll); }
    } catch (error) { fail(error); }
  }
  const change = () => { save(); refresh(); };

  function drawSide() {
    fill(side, ...Object.keys(library).map(c => h('button', { type: 'button', 'aria-pressed': String(!search && c === open), onclick: () => { open = c; search = ''; box.value = ''; drawAll(); list.scrollTop = 0; } },
      h('span', {}, CATEGORY[c] || c), count(c) > 0 && h('b', {}, count(c)))));
  }

  // The candidates of an item, one list per group. Clicking one fixes it; the other groups are still drawn.
  function candidates(key, s, item, update) {
    const nl = b().style === 'Natural Language';
    const groups = x => (s[(x ? 'nl' : 'booru') + '_wildcards'] || []).map(e => /\{([^{}]*)\}/.exec(e)?.[1].split('|') || []);
    const here = groups(nl), there = groups(!nl);
    const fixed = i => { const p = item.pins?.[i]; if (p === undefined || here[i].includes(p)) return p; const n = there[i]?.length === here[i].length ? there[i].indexOf(p) : -1; return here[i][n]; };
    const put = (i, word) => {
      const pins = { ...item.pins };
      if (word === undefined) delete pins[i]; else pins[i] = word;
      update({ pins, enabled: word === undefined ? item.enabled : true });
    };
    const many = here.filter(g => g.length).length;
    return h('div', { class: 'candidates' }, here.map((g, i) => g.length > 0 && h('div', { class: 'chips', role: 'group', 'aria-label': `第 ${i + 1} 組` }, many > 1 && h('small', {}, `第 ${i + 1} 組`),
      h('button', { type: 'button', class: 'chip', 'aria-pressed': String(fixed(i) === undefined), onclick: () => put(i) }, '隨機'),
      g.map(w => h('button', { type: 'button', class: 'chip', 'aria-pressed': String(fixed(i) === w), onclick: () => put(i, w) }, w)))));
  }

  function row(key, title, kind, s) {
    const text = now.picks[key];
    if (!text) return null;
    const item = b().state[key] || { enabled: false, weight: 1 };
    const update = values => { b().state[key] = { ...item, ...b().state[key], ...values }; change(); };
    const sizes = kind === 'wildcards' ? (s[(b().style === 'Natural Language' ? 'nl' : 'booru') + '_wildcards'] || []).map(e => /\{([^{}]*)\}/.exec(e)?.[1].split('|').length || 0).filter(Boolean) : [];
    const pins = Object.keys(item.pins || {}).length;
    const how = !sizes.length ? '固定，全部都會加' : pins ? (pins >= sizes.length ? '已指定' : `已指定 ${pins} 組，其他隨機`) : sizes.length > 1 ? `${sizes.length} 組，各抽 1 個` : `從 ${sizes[0]} 個抽 1 個`;
    const shown = expanded.has(key);
    return h('div', { class: 'subject' + (item.enabled ? ' on' : '') },
      h('label', {}, h('input', { type: 'checkbox', id: 'c ' + key, checked: item.enabled, onchange: e => update({ enabled: e.target.checked }) }),
        h('span', {}, h('b', {}, title), h('em', { class: pins ? 'pinned' : '' }, how), now.dropped?.includes(key) && h('em', { class: 'warn' }, '超過字數，這次不會送出'), h('p', {}, text))),
      item.enabled && h('label', { class: 'weight' }, '權重', h('input', { type: 'number', class: 'num', id: 'w ' + key, step: .05, min: -10, max: 10, value: item.weight, onchange: e => update({ weight: Number(e.target.value) || 1 }) })),
      sizes.length > 0 && h('button', { type: 'button', class: 'chip', id: 'o ' + key, 'aria-expanded': String(shown), onclick: () => { shown ? expanded.delete(key) : expanded.add(key); drawList(); } }, shown ? '收起' : '看全部'),
      shown && sizes.length > 0 && candidates(key, s, item, update));
  }

  function drawList() {
    const rows = [];
    for (const [category, subjects] of Object.entries(library)) {
      if (!search && category !== open) continue;
      for (const s of subjects) for (const kind of ['presets', 'wildcards']) {
        const key = `${category}/${s.subject}/${kind}`;
        if (search && !`${s.subject} ${subject(s.subject)} ${now.picks[key] || ''} ${kind === 'wildcards' ? (s[(b().style === 'Natural Language' ? 'nl' : 'booru') + '_wildcards'] || []).join(' ') : ''}`.toLowerCase().includes(search)) continue;
        rows.push(row(key, search ? `${CATEGORY[category] || category}：${subject(s.subject)}` : subject(s.subject), kind, s));
      }
    }
    const focus = document.activeElement?.id;
    const top = list.scrollTop;
    fill(list, ...rows);
    list.scrollTop = top;
    if (focus && !list.contains(document.activeElement)) document.getElementById(focus)?.focus({ preventScroll: true });
    if (!list.children.length) list.append(h('p', { class: 'muted' }, '沒有符合的項目。'));
  }

  function drawResult() {
    fill(result, 
      h('div', { class: 'row' }, h('h2', { class: 'grow' }, picked() ? `已選 ${picked()} 項` : '還沒選'),
        h('button', { type: 'button', disabled: !picked(), onclick: () => { for (const i of Object.values(b().state)) i.enabled = false; change(); } }, '全部取消')),
      h('div', { class: 'row' },
        h('button', { type: 'button', onclick: () => { b().reroll += 1; change(); } }, icon('dice'), '重抽'),
        h('button', { type: 'button', onclick: randomPick }, icon('spark'), '隨機幫我選')),
      toggle('隨機幫我選時包含成人分類', withAdult, v => { withAdult = v; }),
      toggle('每張圖都重新抽', b().fresh, v => { b().fresh = v; save(); }, '關掉的話，每張都用下面這組字。你指定的不會變'),
      h('div', { class: 'segments' }, [['Booru', '標籤'], ['Natural Language', '句子']].map(([v, t]) => h('button', { type: 'button', 'aria-pressed': String(b().style === v), onclick: () => { b().style = v; change(); } }, t))),
      h('small', {}, '標籤是作者的預設'),
      h('h3', {}, '會加到提示詞後面'), h('p', { class: 'text' }, [now.positive_pinned, now.positive].filter(Boolean).join(', ') || '—'),
      h('h3', {}, '會加到不要的內容後面'), h('p', { class: 'text' }, [now.negative_pinned, now.negative].filter(Boolean).join(', ') || '—'),
      h('label', { class: 'weight' }, '字數上限', h('input', { type: 'number', class: 'num', min: 1, max: 10000, value: b().budget, onchange: e => { b().budget = Math.min(10000, Math.max(1, Math.round(Number(e.target.value)) || 200)); change(); } }),
        h('span', { class: 'muted' }, `目前 ${now.positive_tokens || 0} / ${now.negative_tokens || 0}`)));
  }

  function randomPick() {
    const keys = Object.keys(now.picks).filter(k => withAdult ? !uniform(k) : !adultKey(k));
    for (const i of Object.values(b().state)) i.enabled = false;
    const wanted = 1 + Math.floor(Math.random() * 10);
    for (let i = 0; i < wanted && keys.length; i++) {
      const key = keys.splice(Math.floor(Math.random() * keys.length), 1)[0];
      b().state[key] = { ...b().state[key], weight: b().state[key]?.weight || 1, enabled: true };
    }
    toast(`隨機選了 ${picked()} 項`);
    change();
  }

  const drawAll = () => { if (library) { drawSide(); drawList(); drawResult(); } };
  const box = h('input', { type: 'search', placeholder: '搜尋所有分類', 'aria-label': '搜尋', value: search, oninput: e => { search = e.target.value.trim().toLowerCase(); drawSide(); drawList(); } });
  root.append(h('div', { class: 'builder-left' }, tabs, box, side), list, result);
  (async () => {
    try {
      if (!library || !Object.keys(library).length) library = await api('/api/library');
      if (!Object.keys(library).length) throw new Error('讀不到選詞庫，請確認 ComfyUI 已啟動。');
      open ||= Object.keys(library)[0];
      await refresh();
    } catch (error) { fill(list, h('p', { class: 'muted' }, error.message)); }
  })();
  return root;
}
