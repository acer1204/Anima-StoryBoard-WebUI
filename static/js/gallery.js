// Finished pictures.
import { t, lang } from './i18n.js';
import { h, fill, icon, dialog, ask, toast, fail } from './ui.js';
import { S, api, apply, applyPicture, live, emit, on } from './state.js';

export const imageUrl = (job, index) => `/api/image/${job.id}/${index}`;
export const thumbUrl = (job, index) => `/api/thumb/${job.id}/${index}?2`;      // 2: since v1.09.00 they are equally high, not older ones from the browser's store
const ROLE = { final: () => t`成品`, pass1: () => t`畫圖`, pass2: () => t`精修`, pass3: () => t`再次精修` };
const label = name => name.split(/[\\/]/).at(-1).replace(/\.\w+$/, '');

export async function keep(job) {
  try { changed(await api('/api/keep', { method: 'POST', body: { id: job.id } })); toast(t`已存到圖庫`); return true; } catch (error) { fail(error); return false; }
}
// A picture was saved, imported or changed, here or in another tab.
export function changed(job) {
  live.recent = live.recent.map(r => r.id === job.id ? job : r);
  if (live.last?.id === job.id) live.last = job;
  emit('changed', job);
}
export function gone(id) {
  live.recent = live.recent.filter(r => r.id !== id);
  if (live.last?.id === id) live.last = live.recent[0] || null;
  emit('removed', id);
  emit('jobs');
}

// The row on the page 生成 was cleared: `removed` are gone, `hidden` are in the gallery and only left the row.
export function cleared({ removed, hidden }) {
  const away = new Set([...removed, ...hidden]);
  live.recent = live.recent.filter(r => !away.has(r.id));
  if (away.has(live.last?.id)) live.last = live.recent[0] || null;
  for (const id of removed) emit('removed', id);
  emit('cleared', away);
  emit('recent');
  emit('jobs');
}
export async function clearRow() {
  try {
    const { unsaved, kept } = await api('/api/history/clear');
    if (!unsaved.length && !kept.length) return;
    const text = [unsaved.length ? t`會刪除 ${unsaved.length} 張沒存到圖庫的圖（包含「圖庫」頁「未保存」裡的），刪掉就找不回來。` : t`沒有要刪除的圖。`,
      kept.length && t`已存到圖庫的 ${kept.length} 張會留在圖庫，只是不再顯示在這一排。`].filter(Boolean).join('');
    if (!await ask(t`清空這排`, text, unsaved.length ? t`刪除 ${unsaved.length} 張` : t`清空`)) return;
    const { removed, left } = await api('/api/history/clear', { method: 'POST', body: { ids: [...unsaved, ...kept] } });
    toast([removed ? t`已刪除 ${removed} 張沒存的圖` : t`已清空這排`, left && t`${left} 張正在被讀取，請再按一次`].filter(Boolean).join(t`，`));
  } catch (error) { fail(error); }
}

export async function bring(files) {
  let added = 0, known = 0, partly = 0, last = null;
  if (!files.length) return;
  toast(files.length > 1 ? t`正在匯入 ${files.length} 張…` : t`正在匯入…`);
  for (const file of files) {
    try {
      const answer = await api(`/api/import?name=${encodeURIComponent(file.name)}`, { method: 'POST', raw: file });
      last = answer.job;
      if (answer.known) known += 1; else { added += 1; if (answer.found !== 'all') partly += 1; }
    } catch (error) { toast(t`${file.name}：${error.message}`); }
  }
  if (!last) return;
  toast([added && t`已匯入 ${added} 張`, known && t`${known} 張本來就在圖庫裡`, partly && t`${partly} 張沒有完整設定`].filter(Boolean).join(t`，`));
  if (files.length === 1) show(last);
}

export function show(job) {
  let index = Math.max(0, job.images.findIndex(i => i.role === 'final'));
  const s = job.settings;
  const img = h('img', { src: imageUrl(job, index), alt: job.positive.slice(0, 120), onerror: e => { if (!e.target.src.includes('/thumb/')) e.target.src = thumbUrl(job, index); } });
  const roles = h('div', { class: 'segments small' }, job.images.length > 1 && job.images.map((im, i) => h('button', { type: 'button', 'aria-pressed': String(i === index), onclick: e => {
    index = i; img.src = imageUrl(job, i); save.href = imageUrl(job, i) + '?download=1';
    for (const b of roles.children) b.setAttribute('aria-pressed', String(b === e.currentTarget));
  } }, ROLE[im.role]?.())));
  const full = !job.origin || job.origin === 'all';
  const save = h('a', { class: 'button', href: imageUrl(job, index) + '?download=1' }, icon('save'), t`下載`);
  const use = mode => async () => {
    try {
      const answer = await api(`/api/reuse/${job.id}/${index}`, { method: 'POST', body: {} });
      const { useImage } = await import('./generate.js');
      const old = structuredClone(S);
      // The words must be those of this picture: with other ones, two pictures get mixed.
      if (job.origin !== 'none') applyPicture(job, 'random');
      useImage(answer, mode);
      d.close();
      location.hash = '#generate';
      const then = mode === 'refine' ? t`按「生成」就會精修放大` : t`按「生成」就會照著重畫`;
      if (job.origin === 'none') toast(t`已放好圖，${then}。這個檔案沒有提示詞，請先在「想畫什麼」寫這張圖的內容，不然會和你現在寫的混在一起`);
      else toast(t`已帶入這張圖和它的提示詞${full ? t`、LoRA` : ''}，${then}`, { label: t`只要圖，用我原本寫的`, run: () => { apply(old); useImage(answer, mode); } });
    } catch (error) { fail(error); }
  };
  const fact = (name, value) => value && [h('dt', {}, name), h('dd', {}, value)];
  const im = job.images[index] || {};
  const used = s.loras.filter(l => l.on).map(l => t`${l.name || label(l.lora)}（${l.each ? l.each.join(' / ') : l.weight}）`).join(t`、`);
  const d = dialog(t`圖片`, h('div', { class: 'viewer' }, h('div', { class: 'viewer-pic' }, h('a', { href: imageUrl(job, index), target: '_blank', rel: 'noopener', onclick: e => { e.currentTarget.href = imageUrl(job, index); } }, img)),
    h('div', { class: 'viewer-side' }, roles,
      !job.kept && h('div', { class: 'row' }, h('button', { type: 'button', class: 'primary grow', onclick: async () => { if (await keep(job)) d.close(); } }, icon('mark'), t`存到圖庫`)),
      h('div', { class: 'row wrap' }, save,
        job.origin !== 'none' && h('button', { type: 'button', class: job.kept ? 'primary' : '', onclick: () => { const old = structuredClone(S); const { other } = applyPicture(job, 'fixed'); d.close(); location.hash = '#generate'; emit('redraw'); toast(full ? t`已帶入這張的「生成」內容和種子，「設定」頁沒有動${other ? t`。兩邊設定不同，畫出來不會完全一樣` : ''}` : t`已帶入讀得到的提示詞，LoRA 已清空，「設定」頁沒有動`, { label: t`復原`, run: () => { apply(old); emit('redraw'); } }); } }, t`帶入這張`),
        h('button', { type: 'button', onclick: use('redraw') }, t`照著重畫`), h('button', { type: 'button', onclick: use('refine') }, t`再精修放大`)),
      !full && h('p', { class: 'muted' }, job.origin === 'text' ? t`這張不是用這個工作流做的，只讀到提示詞和幾個數值。` : t`這個檔案裡沒有生成設定。`),
      h('h3', {}, t`提示詞`), h('p', { class: 'text' }, job.positive || '—'), job.negative && [h('h3', {}, t`不要的內容`), h('p', { class: 'text' }, job.negative)],
      h('dl', {}, fact(t`大小`, im.width && `${im.width} × ${im.height}`), fact(t`時間`, lang() === 'en' ? new Date(job.created).toLocaleString('en', { dateStyle: 'medium', timeStyle: 'medium' }) : new Date(job.created).toLocaleString('zh-TW')), fact(t`花了`, job.seconds && t`${job.seconds} 秒`), fact(t`模型`, full && label(s.model)), fact('LoRA', used),
        fact(t`步數 / CFG`, job.origin !== 'none' && `${s.steps} / ${s.cfg}`), fact(t`取樣器`, full && t`${s.sampler}、${s.scheduler}`), fact(t`種子`, job.origin !== 'none' && s.seed), fact(t`檔案`, im.type === 'output' && `output/${im.subfolder ? im.subfolder.replaceAll('\\', '/') + '/' : ''}${im.filename}`)),
      h('button', { type: 'button', class: 'danger', onclick: async () => {
        if (!await (job.kept ? ask(t`從圖庫移除`, t`要從圖庫移除這張嗎？硬碟裡的圖片檔會留著。`, t`移除`) : ask(t`丟掉這張`, t`這張還沒存到圖庫，丟掉後就找不回來了。`, t`丟掉`))) return;
        try {
          await api('/api/history/remove', { method: 'POST', body: { id: job.id } });
          d.close(); gone(job.id);
        } catch (error) { fail(error); }
      } }, job.kept ? t`從圖庫移除` : t`丟掉這張`))), { wide: true });
}

// ---- a wall of pictures: all equally high, as wide as each picture is
const SIZE = 'darkarts.size';
const SIZES = { small: () => t`小`, medium: () => t`中`, large: () => t`大` };
let size = (() => { try { return SIZES[localStorage.getItem(SIZE)] ? localStorage.getItem(SIZE) : 'medium'; } catch { return 'medium'; } })();

export const tile = ({ id, label, src, width, height, open }) => h('button', { type: 'button', data: { id }, title: label, 'aria-label': label || t`圖片`, style: width && height ? `aspect-ratio:${width}/${height}` : 'width:auto', onclick: open }, h('img', { src, alt: '', loading: 'lazy' }));

export function wall({ url, make, empty, ready = () => {} }) {        // ready: what must be finished before the list is read
  const grid = h('div', { class: 'grid', data: { size } });
  let search = '', last = null, busy = false, turn = 0;
  const more = h('button', { type: 'button', hidden: true, onclick: () => load() }, t`載入更多`);
  async function load(fresh) {
    if (busy && !fresh) return;
    busy = true;
    const mine = ++turn;
    try {
      await ready();
      const rows = await api(`${url}q=${encodeURIComponent(search)}&before=${fresh || !last ? '' : last}`);
      if (mine !== turn) return;
      if (fresh) fill(grid);
      grid.append(...rows.map(make));
      last = rows.at(-1)?.created || (fresh ? null : last);
      more.hidden = rows.length < 40;
      if (!grid.children.length) grid.append(h('p', { class: 'muted' }, search ? t`找不到。` : empty));
    } catch (error) { fail(error); } finally { if (mine === turn) busy = false; }
  }
  let timer;
  const find = h('input', { type: 'search', placeholder: t`搜尋提示詞`, 'aria-label': t`搜尋提示詞`, oninput: () => { clearTimeout(timer); timer = setTimeout(() => { search = find.value.trim(); load(true); }, 250); } });
  const sizes = h('div', { class: 'segments', role: 'group', 'aria-label': t`預覽圖大小` }, Object.entries(SIZES).map(([id, name]) => h('button', { type: 'button', title: t`預覽圖：${name()}`, 'aria-pressed': String(size === id), onclick: e => {
    const seen = [...grid.querySelectorAll('button')].find(b => b.getBoundingClientRect().bottom > 80);      // the picture at the top stays in sight
    const before = seen?.getBoundingClientRect().top;
    grid.dataset.size = size = id;
    try { localStorage.setItem(SIZE, id); } catch { /* private window */ }
    for (const b of sizes.children) b.setAttribute('aria-pressed', String(b === e.currentTarget));
    if (seen && before < 80) seen.scrollIntoView({ block: 'start' });
  } }, name())));
  load(true);
  return { grid, more, find, sizes, searched: () => search, at: id => grid.querySelector(`[data-id="${id}"]`) };
}

let unsaved = false;
export function page(cleanup) {
  const make = j => {
    const index = Math.max(0, j.images.findIndex(i => i.role === 'final'));
    const { width, height } = j.images[index] || {};
    return tile({ id: j.id, label: j.positive.slice(0, 80), src: thumbUrl(j, index), width, height, open: () => show(j) });
  };
  const { grid, more, find, sizes, searched, at } = wall({ url: `/api/history?unsaved=${unsaved ? 1 : 0}&`, make, empty: unsaved ? t`沒有未保存的圖。` : t`圖庫還是空的。生成後按「存到圖庫」，或把圖片拖進來匯入。` });
  const arrive = job => {      // add the new one in front; scrolling and loaded pictures stay
    if (job.kept === unsaved) { at(job.id)?.remove(); return; }
    if (searched() && !job.positive.toLowerCase().includes(searched().toLowerCase())) return;
    if (!grid.querySelector('button')) fill(grid);
    if (at(job.id)) at(job.id).replaceWith(make(job)); else grid.prepend(make(job));
  };
  cleanup(on('done', arrive));
  cleanup(on('changed', arrive));
  cleanup(on('removed', id => at(id)?.remove()));
  const input = h('input', { type: 'file', accept: 'image/png,image/webp,image/jpeg', multiple: true, hidden: true, onchange: () => { bring([...input.files]); input.value = ''; } });
  const tab = (value, name) => h('button', { type: 'button', 'aria-pressed': String(unsaved === value), onclick: () => { unsaved = value; emit('redraw'); } }, name);
  const sheet = h('div', { class: 'sheet', data: { view: String(unsaved) }, ondragover: e => { if (e.dataTransfer.types.includes('Files')) { e.preventDefault(); sheet.classList.add('over'); } }, ondragleave: e => { if (!sheet.contains(e.relatedTarget)) sheet.classList.remove('over'); },
    ondrop: e => { e.preventDefault(); sheet.classList.remove('over'); bring([...e.dataTransfer.files]); } },
  h('div', { class: 'bar' }, h('div', { class: 'segments' }, tab(false, t`圖庫`), tab(true, t`未保存`)), find, h('span', { class: 'grow' }), sizes, input, h('button', { type: 'button', onclick: () => input.click() }, icon('image'), t`匯入圖片`)),
  unsaved && h('p', { class: 'muted' }, t`只留最近 100 張，喜歡的請存到圖庫。`), grid, more);
  return sheet;
}
