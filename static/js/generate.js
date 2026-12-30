// The main page: only what is changed for almost every picture.
import { t, fromServer } from './i18n.js';
import { h, fill, icon, toast, fail, slider, toggle, dialog } from './ui.js';
import { S, D, live, api, set, save, flush, on, emit, model, lora, size, finalSize, RATIOS, QUALITY, quality, picked, dropLora, clearLoras, useModel, usedSet } from './state.js';
import { chooser, passButtons, picture, refreshButton } from './lora.js';
import { promptBox } from './chips.js';
import { show, keep, clearRow, imageUrl, thumbUrl } from './gallery.js';

let count = 1;
let sending = false;
let typed = '';            // a seed the user wrote is kept until pictures with other seeds are made
let opened = new Set();
let selected = null;       // the finished picture on the stage

export function chooseModel() {
  const bar = h('div', { class: 'bar' });
  const list = h('div', { class: 'cards models' });
  const draw = () => {
    const shown = [...D.models].sort((a, b) => a.label.localeCompare(b.label));
    fill(bar, h('span', { class: 'grow' }), refreshButton(t`重新整理`));
    fill(list, ...shown.map(m => h('button', { type: 'button', class: 'card' + (m.name === S.model ? ' chosen' : ''), onclick: () => {
      d.close();
      if (m.name === S.model) return;
      const change = useModel(m.name);
      toast(change.text, { label: t`復原`, run: change.undo });
      emit('redraw');
    } }, picture('m', m), h('div', { class: 'card-body' }, h('b', { title: m.name }, m.label), h('small', {}, m.folder)))));
    if (!shown.length) list.append(h('p', { class: 'muted' }, t`找不到 Anima 模型。`));
  };
  draw();
  const off = on('redraw', draw);
  const d = dialog(t`選擇模型`, h('div', { class: 'chooser' }, bar, list), { wide: true, onclose: off });
}

function loraRow(row) {
  const file = lora(row.lora);
  const name = row.name || file?.title || row.lora;
  const more = opened.has(row.lora);
  const el = h('div', { class: 'lora' + (row.on ? '' : ' off') },
    h('div', { class: 'row' },
      h('label', { class: 'toggle bare' }, h('input', { type: 'checkbox', checked: row.on, 'aria-label': t`使用 ${name}`, onchange: e => { row.on = e.target.checked; el.classList.toggle('off', !row.on); save(); } }), h('i', {})),
      h('button', { type: 'button', class: 'name', title: row.lora, 'aria-expanded': String(more), onclick: () => { more ? opened.delete(row.lora) : opened.add(row.lora); emit('redraw'); } }, h('span', {}, name), icon('down')),
      row.each ? h('span', { class: 'muted' }, row.each.join(' / ')) : h('input', { type: 'number', class: 'num', step: .05, min: -5, max: 5, value: row.weight, 'aria-label': t`${name} 強度`, onchange: e => { row.weight = e.target.value === '' ? 1 : Number(e.target.value); save(); } }),
      h('button', { type: 'button', class: 'icon-button', 'aria-label': t`移除 ${name}`, onclick: () => { dropLora(row.lora); emit('redraw'); } }, icon('close'))),
    !file && h('em', { class: 'warn' }, t`找不到這個檔案`));
  if (more) {
    el.append(h('div', { class: 'more' },
      h('label', { class: 'field' }, h('span', {}, t`觸發詞`), h('textarea', { data: { tags: '' }, rows: 2, value: row.trigger, placeholder: t`沒有觸發詞`, oninput: e => { row.trigger = e.target.value; save(); } })),
      toggle(t`把觸發詞加進提示詞`, row.use_trigger, v => { row.use_trigger = v; save(); }),
      h('div', { class: 'field' }, h('span', {}, t`用在哪幾次`), passButtons(row.passes, save)),
      toggle(t`每一次用不同強度`, !!row.each, v => { row.each = v ? [row.weight, row.weight, row.weight] : undefined; if (!v) delete row.each; save(); emit('redraw'); }),
      row.each && [t`畫圖`, t`精修`, t`再次精修`].map((n, i) => slider(n, row.each[i], [0, 2, .05], v => { row.each[i] = v; save(); })),
      S.lora_type !== 'Basic' && [slider('V×', row.vs ?? 1, [0, 2, .05], v => { row.vs = v; save(); }), slider('A×', row.as ?? 1, [0, 2, .05], v => { row.as = v; save(); })]));
  }
  return el;
}

function emptyLoras() {
  const count = S.loras.length;
  const undo = clearLoras();
  emit('redraw');
  toast(t`已拿掉 ${count} 個 LoRA`, { label: t`復原`, run: () => { undo(); emit('redraw'); } });
}

async function takeFile(file) {
  if (!file) return;
  if (!file.type.startsWith('image/')) return toast(t`請放圖片檔。`);
  try {
    const answer = await api('/api/upload', { method: 'POST', raw: file });
    useImage(answer);
  } catch (error) { fail(error); }
}

export function useImage(answer, mode) {
  const changes = { image: answer.name, image_size: [answer.width, answer.height] };
  if (mode === 'refine') Object.assign(changes, { i2i: false, pass1: false, from_image: true, pass2: true });
  else if (mode === 'redraw' || (!S.i2i && S.pass1)) Object.assign(changes, { i2i: true, pass1: true, from_image: true });
  set(changes);
  emit('redraw');
}

function reference() {
  const active = S.i2i || !S.pass1 || S.from_image;
  const input = h('input', { type: 'file', accept: 'image/*', hidden: true, onchange: () => takeFile(input.files[0]) });
  const zone = h('div', { class: 'drop', ondragover: e => { e.preventDefault(); zone.classList.add('over'); }, ondragleave: () => zone.classList.remove('over'), ondrop: e => { e.preventDefault(); zone.classList.remove('over'); takeFile(e.dataTransfer.files[0]); } });
  if (!S.image) {
    fill(zone, input, h('button', { type: 'button', class: 'quiet', onclick: () => input.click() }, icon('image'), t`放一張參考圖（可以不用）`),
      active && h('em', { class: 'warn' }, t`目前的設定需要一張參考圖`));
    return zone;
  }
  const mode = !S.pass1 ? 'refine' : S.i2i ? 'redraw' : 'off';
  const pick = values => { set(values); emit('redraw'); };
  zone.append(input, h('div', { class: 'ref' },
    h('button', { type: 'button', class: 'ref-pic', 'aria-label': t`換一張圖`, onclick: () => input.click() }, h('img', { src: `/api/input?name=${encodeURIComponent(S.image)}`, alt: t`參考圖`, onerror: e => { e.target.alt = t`圖片不見了，請重新放`; } })),
    h('div', { class: 'grow' }, h('div', { class: 'segments small' },
      h('button', { type: 'button', 'aria-pressed': String(mode === 'redraw'), onclick: () => pick({ i2i: true, pass1: true }) }, t`照著重畫`),
      h('button', { type: 'button', 'aria-pressed': String(mode === 'refine'), onclick: () => pick({ pass1: false, i2i: false }) }, t`只精修放大`),
      h('button', { type: 'button', 'aria-pressed': String(mode === 'off'), onclick: () => pick({ i2i: false, pass1: true, from_image: false }) }, t`不用`)),
    mode === 'redraw' && slider(t`改動`, S.i2i_strength, [.05, 1, .05], v => set({ i2i_strength: v }), t`越大改越多`),
    mode === 'refine' && h('small', {}, S.pass2 || S.pass3 ? t`不重新畫，只補細節和放大` : t`精修是關的，只會放大。要補細節請把品質改成「標準」`),
    mode !== 'off' && toggle(t`用這張圖的比例`, S.from_image, v => pick({ from_image: v }))),
    h('button', { type: 'button', class: 'icon-button', 'aria-label': t`拿掉參考圖`, onclick: () => { pick({ image: '', image_size: null, i2i: false, pass1: true, from_image: false }); } }, icon('close'))));
  return zone;
}

function shapes() {
  const locked = S.from_image && S.image;
  return h('div', { class: 'shapes' + (locked ? ' locked' : ''), role: 'group', 'aria-label': t`比例` }, Object.entries(RATIOS).filter(([k]) => k !== 'CUSTOM' && D.options.aspect?.includes(k)).map(([key, [a, b]]) => {
    const [w, tall] = S.swap ? [b, a] : [a, b];
    const unit = 22 / Math.max(w, tall);
    return h('button', { type: 'button', disabled: locked, 'aria-pressed': String(S.aspect === key), onclick: () => { set({ aspect: key }); emit('redraw'); } },
      h('i', { style: `width:${w * unit}px;height:${tall * unit}px` }), `${w}:${tall}`);
  }), h('button', { type: 'button', disabled: locked || S.aspect === '1:1 - Square', title: t`直式和橫式對調`, onclick: () => { set({ swap: !S.swap }); emit('redraw'); } }, icon('turn'), S.swap ? t`橫式` : t`直式`));
}

const words = () => api('/api/words', { method: 'POST', body: { prompt: S.prompt, negative: S.negative, loras: S.loras, builder: S.builder } });

// Older pictures can bring words from the author's word list along (up to v1.06.00 there was a page for them).
function dropRandom() {
  const old = structuredClone(S.builder.state);
  for (const item of Object.values(S.builder.state)) item.enabled = false;
  save();
  emit('redraw');
  toast(t`已拿掉舊圖帶進來的隨機詞`, { label: t`復原`, run: () => { S.builder.state = old; save(); emit('redraw'); } });
}

async function preview() {
  try {
    const w = await words();
    const part = (title, text) => [h('h3', {}, title), h('p', { class: 'text' }, text || '—')];
    dialog(t`實際會送出的文字`, [...part(t`提示詞`, w.final_positive), ...part(t`不要的內容`, w.final_negative),
      h('p', { class: 'muted' }, t`順序是：LoRA 觸發詞、你寫的。程式沒有另外加字。`, picked() ? t`最後面是舊圖帶進來的隨機詞。` : '')]);
  } catch (error) { fail(error); }
}

async function generate() {
  if (sending) return;
  document.activeElement?.blur?.();
  sending = true;
  if (S.seed_mode !== 'fixed') typed = '';
  emit('jobs');
  try {
    flush();
    const answer = await api('/api/generate', { method: 'POST', body: { settings: S, count } });
    selected = null;
    if (answer.jobs.length < count && !answer.stopped) toast(t`只排進 ${answer.jobs.length} 張，其他的沒有送出。`);
  } catch (error) { fail(error); } finally { sending = false; emit('jobs'); }
}

const cancel = body => api('/api/cancel', { method: 'POST', body }).catch(fail);

function seedLine() {
  const fixed = S.seed_mode === 'fixed';
  const last = () => live.last?.settings.seed;
  return h('div', { class: 'row seed' }, h('div', { class: 'segments small' },
    h('button', { type: 'button', 'aria-pressed': String(!fixed), onclick: () => { set({ seed_mode: 'random' }); emit('redraw'); } }, t`每次不同`),
    h('button', { type: 'button', 'aria-pressed': String(fixed), onclick: () => { if (fixed) return; set({ seed_mode: 'fixed', seed: typed || last() || S.seed }); emit('redraw'); } }, t`固定種子`)),
  fixed && h('input', { type: 'text', inputMode: 'numeric', class: 'seed-box', 'aria-label': t`種子`, value: S.seed, onchange: e => { const v = e.target.value.replace(/\D/g, ''); e.target.value = v || '0'; typed = v || '0'; set({ seed: typed }); } }),
  fixed && last() && last() !== S.seed && h('button', { type: 'button', class: 'link', onclick: () => { set({ seed: last() }); emit('redraw'); } }, t`用上一張的`));
}

export function page(cleanup) {
  const panel = h('form', { class: 'panel', noValidate: true, onsubmit: e => { e.preventDefault(); generate(); } });
  const stage = h('section', { class: 'stage', 'aria-label': t`結果` });
  const m = model(S.model);
  const q = quality();
  const sizeText = h('small', { class: 'sizes' });
  const drawSize = () => { const a = size(), z = finalSize(); sizeText.textContent = z ? t`成品 ${z[0]} × ${z[1]}${a[0] !== z[0] ? t`（先畫 ${a[0]} × ${a[1]}）` : ''}` : ''; };
  drawSize();
  const go = h('button', { class: 'primary go' });
  const seeds = h('div', {}, seedLine());
  const number = h('output', {}, count);
  const step = by => () => { count = Math.min(20, Math.max(1, count + by)); number.textContent = count; drawStage(); };

  panel.append(
    h('div', { class: 'scroll' },
      h('button', { type: 'button', class: 'pick', onclick: chooseModel }, h('small', {}, t`模型`), h('span', {}, m?.label || S.model), icon('down')),
      promptBox('prompt', { clear: true, placeholder: t`打中文或英文，會列出標籤給你選。例如打「微笑」或「smi」` }).el,
      h('div', { class: 'row tools' },
        h('button', { type: 'button', class: 'chip', onclick: () => { location.hash = '#words'; } }, t`選詞`),
        picked() > 0 && h('button', { type: 'button', class: 'chip', 'aria-pressed': 'true', title: t`這張設定來自舊圖，會接在你寫的後面。點一下拿掉`, onclick: dropRandom }, t`舊圖的隨機詞 ${picked()} 項`, icon('close')),
        h('button', { type: 'button', class: 'chip', onclick: preview }, t`看實際送出的字`)),
      h('details', { open: !!S.negative, class: 'plain' }, h('summary', {}, t`不要的內容`), h('textarea', { data: { tags: '' }, rows: 2, value: S.negative, 'aria-label': t`不要的內容`, placeholder: t`例如：blurry, text, watermark`, oninput: e => set({ negative: e.target.value }) })),
      h('div', { class: 'block' }, h('div', { class: 'row' }, h('span', { class: 'title grow' }, 'LoRA'), S.loras.length > 0 && h('button', { type: 'button', class: 'link', title: t`拿掉這裡全部的 LoRA，檔案不會刪除`, onclick: emptyLoras }, t`清除`), h('button', { type: 'button', class: 'chip', title: t`整組帶入 LoRA 和提示詞`, 'aria-pressed': String(!!usedSet()), onclick: () => chooser(fn => on('redraw', fn), 'menu') }, D.sets.find(s => s.id === usedSet()?.id)?.name || t`我的選單`), h('button', { type: 'button', class: 'chip', onclick: () => chooser(fn => on('redraw', fn), 'files') }, icon('plus'), t`加入`)), S.loras.map(loraRow)),
      h('div', { class: 'block' }, h('span', { class: 'title' }, t`比例`), shapes()),
      h('div', { class: 'block' }, h('span', { class: 'title' }, t`品質`), h('div', { class: 'segments' }, QUALITY.map(x => h('button', { type: 'button', title: x.hint, 'aria-pressed': String(q === x.id), onclick: () => { const { pass1, ...rest } = x.set; set(rest); emit('redraw'); } }, x.name)), q === 'custom' && h('button', { type: 'button', 'aria-pressed': 'true', onclick: () => { location.hash = '#settings'; } }, t`自訂`)),
        h('small', {}, QUALITY.find(x => x.id === q)?.hint || t`用「設定」裡自己選的步驟`), sizeText),
      reference()),
    h('div', { class: 'foot' }, seeds, h('div', { class: 'row' }, h('div', { class: 'stepper', role: 'group', 'aria-label': t`張數` }, h('button', { type: 'button', 'aria-label': t`少一張`, onclick: step(-1) }, '−'), number, h('button', { type: 'button', 'aria-label': t`多一張`, onclick: step(1) }, '+')), go)));

  // ---- the right side
  const big = h('div', { class: 'big' });
  const info = h('div', { class: 'info' });
  const strip = h('div', { class: 'strip' });
  const clear = h('button', { type: 'button', class: 'link', title: t`刪除沒存到圖庫的圖。已存到圖庫的會留在圖庫`, onclick: clearRow }, t`清空這排`);
  stage.append(big, info, h('div', { class: 'row' }, strip, h('div', { class: 'strip-side' }, toggle(t`自動存到圖庫`, S.autosave, v => set({ autosave: v }), t`關掉就自己挑`), clear)));
  // Buttons are only made again when they mean something else: a click must not get lost while progress comes in.
  const keys = {};
  const once = (part, key, make) => { if (keys[part] !== key) { keys[part] = key; make(); } };
  const stageText = h('span', {});
  const bar = h('progress', { max: 100, value: 0 });
  const early = h('img', { alt: t`生成中的預覽` });
  const finalIndex = job => Math.max(0, job.images.findIndex(i => i.role === 'final'));

  function drawStage() {
    const jobs = [...live.jobs.values()];
    const running = jobs.find(j => j.status === 'running');
    go.textContent = sending ? t`送出中…` : jobs.length ? count > 1 ? t`再排 ${count} 張（還有 ${jobs.length} 張）` : t`再排一張（還有 ${jobs.length} 張）` : t`生成`;
    go.disabled = sending;
    const job = selected || (jobs.length ? null : live.last);
    if (job) {
      const index = finalIndex(job);
      const i = job.images[index] || {};
      once('big', job.id, () => fill(big, h('button', { type: 'button', class: 'view', 'aria-label': t`放大看`, onclick: () => show(job) }, h('img', { src: imageUrl(job, index), alt: job.positive.slice(0, 120), onerror: e => { e.target.onerror = null; e.target.src = thumbUrl(job, index); } }))));
      once('info', `${job.id} ${job.kept}`, () => fill(info, h('span', { class: 'grow' }, [i.width && `${i.width} × ${i.height}`, job.seconds && t`${job.seconds} 秒`].filter(Boolean).join(' · ')),
        job.kept ? h('span', { class: 'kept' }, icon('mark'), t`在圖庫裡`) : h('button', { type: 'button', class: 'keep', onclick: () => keep(job) }, icon('mark'), t`存到圖庫`),
        h('button', { type: 'button', onclick: () => show(job) }, t`看細節`),
        h('button', { type: 'button', onclick: () => { set({ seed_mode: 'fixed', seed: job.settings.seed }); emit('redraw'); toast(t`種子已固定，改其他設定會畫出相近的構圖`); } }, t`固定這張的種子`),
        h('a', { class: 'button', href: imageUrl(job, index) + '?download=1' }, icon('save'), t`下載`)));
    } else if (jobs.length) {
      const j = running || jobs[0];
      const url = j.images.length ? imageUrl(j, j.images.length - 1) + `?${j.images.at(-1).role}` : live.preview;
      once('big', `run ${j.id} ${j.status} ${!!url}`, () => fill(big, url ? early : h('p', { class: 'muted' }, j.status === 'running' ? t`開始畫了…` : t`排隊中`)));
      if (url && early.getAttribute('src') !== url) early.src = url;
      once('info', `run ${j.id} ${jobs.length > 1}`, () => fill(info, h('div', { class: 'grow' }, stageText, bar), h('button', { type: 'button', onclick: () => cancel({ id: j.id }) }, t`停止這張`), jobs.length > 1 && h('button', { type: 'button', onclick: () => cancel({ all: true }) }, t`全部停止`)));
      stageText.textContent = `${fromServer(j.stage)} ${j.progress ? j.progress + '%' : ''}`;
      bar.value = j.progress;
    } else {
      once('big', 'none', () => fill(big, h('p', { class: 'muted' }, t`寫好想畫的內容，按「生成」，圖會出現在這裡。`)));
      once('info', 'none', () => fill(info));
    }
    clear.hidden = !live.recent.length;
    const back = jobs.length > 0 && !!job;
    once('strip', `${back} ${job?.id} ${live.recent.map(r => r.id + r.kept)}`, () => fill(strip, back && h('button', { type: 'button', class: 'now', onclick: () => { selected = null; drawStage(); } }, t`生成中`),
      live.recent.map(r => h('button', { type: 'button', class: r.kept ? 'saved' : '', title: r.kept ? t`在圖庫裡` : t`還沒存`, 'aria-label': r.kept ? t`看這張（在圖庫裡）` : t`看這張（還沒存）`, 'aria-pressed': String(job?.id === r.id), onclick: () => { selected = r; drawStage(); } }, h('img', { src: thumbUrl(r, finalIndex(r)), alt: '', loading: 'lazy' })))));
  }
  const fresh = () => { if (!seeds.contains(document.activeElement)) fill(seeds, seedLine()); drawStage(); };
  drawStage();
  cleanup(on('jobs', drawStage));
  cleanup(on('settings', drawSize));
  cleanup(on('done', fresh));
  cleanup(on('changed', job => { if (selected?.id === job.id) selected = job; drawStage(); }));
  cleanup(on('removed', id => { if (selected?.id === id) { selected = null; drawStage(); } }));
  cleanup(on('cleared', away => { if (away.has(selected?.id)) selected = null; }));
  cleanup(on('recent', fresh));
  return h('div', { class: 'generate' }, panel, stage);
}
