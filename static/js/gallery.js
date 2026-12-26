// Finished pictures.
import { h, fill, icon, dialog, ask, toast, fail } from './ui.js';
import { S, api, apply, live, emit, on } from './state.js';

export const imageUrl = (job, index) => `/api/image/${job.id}/${index}`;
export const thumbUrl = (job, index) => `/api/thumb/${job.id}/${index}`;
const ROLE = { final: '成品', pass1: '畫圖', pass2: '精修', pass3: '再次精修' };
const label = name => name.split(/[\\/]/).at(-1).replace(/\.\w+$/, '');

export function show(job) {
  let index = Math.max(0, job.images.findIndex(i => i.role === 'final'));
  const s = job.settings;
  const img = h('img', { src: imageUrl(job, index), alt: job.positive.slice(0, 120), onerror: e => { if (!e.target.src.includes('/thumb/')) e.target.src = thumbUrl(job, index); } });
  const roles = h('div', { class: 'segments small' }, job.images.length > 1 && job.images.map((im, i) => h('button', { type: 'button', 'aria-pressed': String(i === index), onclick: e => {
    index = i; img.src = imageUrl(job, i); save.href = imageUrl(job, i) + '?download=1';
    for (const b of roles.children) b.setAttribute('aria-pressed', String(b === e.currentTarget));
  } }, ROLE[im.role])));
  const save = h('a', { class: 'button', href: imageUrl(job, index) + '?download=1' }, icon('save'), '下載');
  const use = mode => async () => {
    try {
      const answer = await api(`/api/reuse/${job.id}/${index}`, { method: 'POST', body: {} });
      (await import('./generate.js')).useImage(answer, mode);
      d.close();
      location.hash = '#generate';
      toast(mode === 'refine' ? '已放好圖，按「生成」就會精修放大' : '已放到參考圖，按「生成」就會照著重畫');
    } catch (error) { fail(error); }
  };
  const fact = (name, value) => value && [h('dt', {}, name), h('dd', {}, value)];
  const im = job.images[index] || {};
  const used = s.loras.filter(l => l.on).map(l => `${l.name || label(l.lora)}（${l.each ? l.each.join(' / ') : l.weight}）`).join('、');
  const d = dialog('圖片', h('div', { class: 'viewer' }, h('div', { class: 'viewer-pic' }, h('a', { href: imageUrl(job, index), target: '_blank', rel: 'noopener', onclick: e => { e.currentTarget.href = imageUrl(job, index); } }, img)),
    h('div', { class: 'viewer-side' }, roles,
      h('div', { class: 'row wrap' }, save,
        h('button', { type: 'button', class: 'primary', onclick: () => { const old = structuredClone(S); apply({ ...s, seed_mode: 'fixed', builder: { ...s.builder, fresh: false } }); d.close(); location.hash = '#generate'; emit('redraw'); toast('已套用這張圖的全部設定和種子', { label: '復原', run: () => { apply(old); emit('redraw'); } }); } }, '用這張的設定'),
        h('button', { type: 'button', onclick: use('redraw') }, '照著重畫'), h('button', { type: 'button', onclick: use('refine') }, '再精修放大')),
      h('h3', {}, '提示詞'), h('p', { class: 'text' }, job.positive || '—'), job.negative && [h('h3', {}, '不要的內容'), h('p', { class: 'text' }, job.negative)],
      h('dl', {}, fact('大小', im.width && `${im.width} × ${im.height}`), fact('時間', new Date(job.created).toLocaleString('zh-TW')), fact('花了', job.seconds && `${job.seconds} 秒`), fact('模型', label(s.model)), fact('LoRA', used),
        fact('步數 / CFG', `${s.steps} / ${s.cfg}`), fact('取樣器', `${s.sampler}、${s.scheduler}`), fact('種子', s.seed), fact('檔案', im.type === 'output' && `output/${im.subfolder ? im.subfolder.replaceAll('\\', '/') + '/' : ''}${im.filename}`)),
      h('button', { type: 'button', class: 'danger', onclick: async () => {
        if (!await ask('從圖庫移除', '要從圖庫移除這張嗎？硬碟裡的圖片檔會留著。', '移除')) return;
        try {
          await api('/api/history/remove', { method: 'POST', body: { id: job.id } });
          live.recent = live.recent.filter(r => r.id !== job.id);
          if (live.last?.id === job.id) live.last = live.recent[0] || null;
          (await import('./generate.js')).clearSelected(job.id);
          d.close(); emit('removed', job.id); emit('jobs');
        } catch (error) { fail(error); }
      } }, '從圖庫移除'))), { wide: true });
}

export function page(cleanup) {
  const grid = h('div', { class: 'grid' });
  let search = '', last = null, busy = false, turn = 0;
  const more = h('button', { type: 'button', hidden: true, onclick: () => load() }, '載入更多');
  const tile = j => h('button', { type: 'button', data: { id: j.id }, 'aria-label': j.positive.slice(0, 80) || '圖片', onclick: () => show(j) }, h('img', { src: thumbUrl(j, Math.max(0, j.images.findIndex(i => i.role === 'final'))), alt: '', loading: 'lazy' }));
  const find = id => grid.querySelector(`[data-id="${id}"]`);
  async function load(fresh) {
    if (busy && !fresh) return;
    busy = true;
    const mine = ++turn;
    try {
      const rows = await api(`/api/history?q=${encodeURIComponent(search)}&before=${fresh || !last ? '' : last}`);
      if (mine !== turn) return;
      if (fresh) fill(grid);
      grid.append(...rows.map(tile));
      last = rows.at(-1)?.created || last;
      more.hidden = rows.length < 40;
      if (!grid.children.length) grid.append(h('p', { class: 'muted' }, search ? '找不到。' : '還沒有圖。這裡只會有從這個網頁生成的圖。'));
    } catch (error) { fail(error); } finally { if (mine === turn) busy = false; }
  }
  let timer;
  load(true);
  cleanup(on('done', job => {      // add the new one in front; scrolling and loaded pictures stay
    if (search && !job.positive.toLowerCase().includes(search.toLowerCase())) return;
    if (!grid.querySelector('button')) fill(grid);
    if (!find(job.id)) grid.prepend(tile(job));
  }));
  cleanup(on('removed', id => find(id)?.remove()));
  return h('div', { class: 'sheet' }, h('div', { class: 'bar' }, h('input', { type: 'search', placeholder: '搜尋提示詞', 'aria-label': '搜尋提示詞', oninput: e => { clearTimeout(timer); timer = setTimeout(() => { search = e.target.value.trim(); last = null; load(true); }, 250); } })), grid, more);
}
