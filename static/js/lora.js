// LoRA page: the user's menus (LoRAs and prompt used together), and every installed file with its category.
import { t } from './i18n.js';
import { h, fill, icon, toast, fail, dialog, ask, askText, slider, toggle } from './ui.js';
import { S, D, api, lora, addLora, dropLora, fromFile, emit, load, useSet, usedSet, dropSet } from './state.js';

const NONE = ' ';      // the filter 未分類; a real category never is a blank
const view = { tab: 'menu', group: '', search: '', ticked: new Set() };
let blur = localStorage.getItem('darkarts.blur') !== '0';

export const picture = (kind, item) => item?.preview
  ? h('div', { class: 'pic' + (item.adult && blur ? ' blur' : '') }, media(`/api/preview?kind=${kind}&name=${encodeURIComponent(item.name)}`))
  : h('div', { class: 'pic none' }, (item?.label || '?').slice(0, 2));
function media(url) {
  const img = h('img', { src: url, alt: '', loading: 'lazy', onerror: () => {   // some previews are short videos
    const video = h('video', { src: url, muted: true, loop: true, playsInline: true, preload: 'metadata', onmouseenter: () => video.play(), onmouseleave: () => video.pause(), onerror: () => video.remove() });
    img.replaceWith(video);
  } });
  return img;
}

async function changeMenu(change) {
  D.menu = await api('/api/menu', { method: 'POST', body: change });
  emit('redraw');
}

function editItem(item) {
  const isNew = !item.id;
  const draft = { group: '', note: '', ...structuredClone(item) };
  const file = () => lora(draft.lora);
  const name = h('input', { type: 'text', value: draft.name || '', maxLength: 80 });
  const trigger = h('textarea', { data: { tags: '' }, rows: 3, value: draft.trigger || '', placeholder: t`例如：hinata hyuga, purple eyes` });
  const note = h('input', { type: 'text', value: draft.note || '', placeholder: t`給自己看的，不會送出` });
  const groups = h('div', { class: 'chips', role: 'group', 'aria-label': t`分類` });
  const drawGroups = () => fill(groups, ...['', ...new Set([...D.menu.groups, draft.group].filter(Boolean))].map(g =>
    h('button', { type: 'button', class: 'chip', 'aria-pressed': String((draft.group || '') === g), onclick: () => { draft.group = g; drawGroups(); } }, g || t`未分類`)),
  h('button', { type: 'button', class: 'chip', onclick: async () => {
    const name = (await askText(t`新分類`, t`名稱`))?.trim();
    if (name) { draft.group = name.slice(0, 40); drawGroups(); }
  } }, icon('plus'), t`新分類`));
  drawGroups();
  const words = h('div', { class: 'chips' });
  const drawWords = () => fill(words, ...(file()?.words || []).map(w => h('button', { type: 'button', class: 'chip', title: w, onclick: () => {
    const now = trigger.value.trim().replace(/,$/, '');
    if (!now.includes(w)) trigger.value = now ? `${now}, ${w}` : w;
  } }, '+ ' + (w.length > 60 ? w.slice(0, 60) + '…' : w))));
  drawWords();
  const passes = draft.passes ||= [true, true, true];
  const form = h('form', { onsubmit: async e => {
    e.preventDefault();
    const done = { ...draft, name: name.value, trigger: trigger.value, note: note.value };
    try { await changeMenu({ do: 'save', item: done }); toast(t`記住了，以後加入這個 LoRA 會用這些設定`); d.close(); } catch (error) { fail(error); }
  } },
  h('p', { class: 'muted' }, draft.lora.replaceAll('\\', '/')),
  h('label', { class: 'field' }, h('span', {}, t`名稱`), name),
  h('div', { class: 'field' }, h('span', {}, t`分類`), groups),
  h('label', { class: 'field' }, h('span', {}, t`觸發詞`), trigger), words,
  slider(t`強度`, draft.weight ?? 1, [0, 2, .05], v => { draft.weight = v; }, t`一般是 0.6～1。作者有寫建議值就用作者的`),
  h('div', { class: 'field' }, h('span', {}, t`用在哪幾次`), passButtons(passes, () => {})),
  h('label', { class: 'field' }, h('span', {}, t`備註`), note),
  h('div', { class: 'row end' },
    !isNew && h('button', { type: 'button', class: 'danger left', onclick: async () => {
      if (!await ask(t`清除設定`, t`要清除「${item.name}」的分類、觸發詞和強度嗎？LoRA 檔案不會被刪掉。`, t`清除`)) return;
      try { await changeMenu({ do: 'remove', id: item.id }); d.close(); } catch (error) { fail(error); }
    } }, t`清除設定`),
    h('button', { type: 'button', onclick: () => d.close() }, t`取消`), h('button', { class: 'primary' }, t`儲存`)));
  const d = dialog(t`分類和設定`, form);
}

export function passButtons(passes, change) {
  const names = [t`畫圖`, t`精修`, t`再次精修`];
  return h('div', { class: 'chips' }, names.map((n, i) => h('button', { type: 'button', class: 'chip', 'aria-pressed': String(passes[i]), onclick: e => {
    passes[i] = !passes[i];
    e.currentTarget.setAttribute('aria-pressed', String(passes[i]));
    change();
  } }, n)));
}

const search = (value, change) => h('input', { type: 'search', placeholder: t`搜尋`, 'aria-label': t`搜尋 LoRA`, value, oninput: e => change(e.target.value) });
const matches = (file, words) => `${file.name} ${file.title} ${file.words.join(' ')}`.toLowerCase().includes(words.toLowerCase());
const saved = file => D.menu.items.filter(i => lora(i.lora) === file);
const inGroup = (file, group) => !group || (saved(file).length ? saved(file) : [{}]).some(i => (i.group || NONE) === group);
const ready = file => ({ ...fromFile(file), ...(saved(file)[0] || {}), lora: file.name });      // with the weight and words the user wrote for it
const groupChips = (now, change) => D.menu.groups.length > 0 && h('div', { class: 'chips' }, ['', ...D.menu.groups, NONE].map(g =>
  h('button', { type: 'button', class: 'chip', 'aria-pressed': String(now === g), onclick: () => change(g) }, g === NONE ? t`未分類` : g || t`全部`)));

const setRow = file => { const { lora: path, name, weight, trigger, passes } = ready(file); return { lora: path, name, weight, trigger, passes: [...passes] }; };

// Tick as many files as wanted.
function pickFiles(chosen, done) {
  const ticked = new Set(chosen);
  const state = { group: '', words: '' };
  const top = h('div', {});
  const list = h('div', { class: 'file-list' });
  const ok = h('button', { type: 'button', class: 'primary', onclick: () => { done(D.loras.filter(l => ticked.has(l.name))); d.close(); } });
  const count = () => { ok.textContent = t`完成（勾了 ${ticked.size} 個）`; };
  const draw = () => {
    fill(top, groupChips(state.group, g => { state.group = g; draw(); }) || '');
    const files = D.loras.filter(l => inGroup(l, state.group) && matches(l, state.words));
    fill(list, ...files.map(l => h('label', { class: 'file' }, h('input', { type: 'checkbox', checked: ticked.has(l.name), onchange: e => { e.target.checked ? ticked.add(l.name) : ticked.delete(l.name); count(); } }),
      picture('l', l), h('span', {}, h('b', {}, l.title), h('small', {}, l.name.replaceAll('\\', '/'))))));
    if (!files.length) list.append(h('p', { class: 'muted' }, t`沒有符合的 LoRA。`));
  };
  draw(); count();
  const d = dialog(t`勾選 LoRA`, h('div', { class: 'picker' }, search('', v => { state.words = v; draw(); }), top, list, h('div', { class: 'row end stay' }, h('button', { type: 'button', onclick: () => d.close() }, t`取消`), ok)));
}

const changeSets = async change => { D.sets = await api('/api/sets', { method: 'POST', body: change }); emit('redraw'); };

function editSet(set, done) {
  const draft = structuredClone({ name: '', prompt: '', loras: [], ...set });
  const name = h('input', { type: 'text', value: draft.name, maxLength: 60, placeholder: t`例如：火影三人組` });
  const prompt = h('textarea', { data: { tags: '' }, rows: 4, value: draft.prompt, placeholder: t`例如：3girls, ninja village, sunset` });
  const rows = h('div', { class: 'set-rows' });
  const add = files => {
    const old = new Map(draft.loras.map(r => [lora(r.lora)?.name || r.lora, r]));
    draft.loras = [...draft.loras.filter(r => !lora(r.lora) || files.includes(lora(r.lora))), ...files.filter(f => !old.has(f.name)).map(setRow)];
    draw();
  };
  const extra = (row, box) => (lora(row.lora)?.words || []).length > 1 && h('div', { class: 'chips' }, lora(row.lora).words.map(w => h('button', { type: 'button', class: 'chip', title: w, onclick: () => {
    if (!box.value.includes(w)) row.trigger = box.value = box.value.trim() ? `${box.value.trim().replace(/,$/, '')}, ${w}` : w;
  } }, '+ ' + (w.length > 50 ? w.slice(0, 50) + '…' : w))));
  const words = row => {
    const box = h('textarea', { data: { tags: '' }, rows: 2, value: row.trigger, placeholder: t`這個 LoRA 的提示詞（可以留空）`, 'aria-label': t`${row.name} 提示詞`, oninput: e => { row.trigger = e.target.value; } });
    return [box, extra(row, box)];
  };
  const draw = () => fill(rows, ...draft.loras.map(row => h('div', { class: 'set-row' },
    h('div', { class: 'row' }, h('b', { class: 'grow', title: row.lora }, row.name), !lora(row.lora) && h('em', { class: 'warn' }, t`找不到檔案`),
      h('label', { class: 'row' }, h('span', { class: 'muted' }, t`權重`), h('input', { type: 'number', class: 'num', step: .05, min: -5, max: 5, value: row.weight, 'aria-label': t`${row.name} 權重`, oninput: e => { row.weight = e.target.value === '' ? 1 : Number(e.target.value); } })),
      h('button', { type: 'button', class: 'icon-button', 'aria-label': t`移除 ${row.name}`, onclick: () => { draft.loras = draft.loras.filter(r => r !== row); draw(); } }, icon('close'))),
    words(row))),
  !draft.loras.length && h('p', { class: 'muted' }, t`還沒有勾 LoRA。`));
  draw();
  const now = S.loras.filter(r => r.on && lora(r.lora));
  const d = dialog(set.id ? t`編輯選單` : t`新增選單`, h('form', { onsubmit: async e => {
    e.preventDefault();
    try {
      await changeSets({ do: 'save', item: { ...draft, name: name.value, prompt: prompt.value } });
      if (set.id && usedSet()?.id === set.id) { useSet(D.sets.find(s => s.id === set.id)); emit('redraw'); }     // the page shows the changed menu at once 
      toast(t`已存好「${name.value.trim()}」，在「我的選單」`); d.close(); done?.();
    } catch (error) { fail(error); }
  } },
  h('label', { class: 'field' }, h('span', {}, t`名稱`), name),
  h('div', { class: 'field' }, h('span', {}, 'LoRA'), h('small', {}, t`每個 LoRA 各自的權重和提示詞。提示詞已放入它的觸發詞，可以自己改`), rows, h('div', { class: 'row wrap' },
    h('button', { type: 'button', onclick: () => pickFiles(draft.loras.map(r => lora(r.lora)?.name), add) }, icon('plus'), t`勾選 LoRA`),
    !set.id && !set.loras && now.length > 0 && h('button', { type: 'button', onclick: e => {
      draft.loras = now.map(r => ({ lora: r.lora, name: r.name, weight: r.weight, trigger: r.use_trigger ? r.trigger : '', passes: [...r.passes] }));
      draw(); e.currentTarget.remove();
    } }, t`用生成頁現在的 ${now.length} 個`))),
  h('label', { class: 'field' }, h('span', {}, t`共用提示詞（可以不填）`), prompt, h('small', {}, t`例如場景、姿勢、畫風。帶入時會加到「想畫什麼」`)),
  h('div', { class: 'row end' },
    set.id && h('button', { type: 'button', class: 'danger left', onclick: async () => {
      if (!await ask(t`刪除選單`, t`要刪除選單「${set.name}」嗎？LoRA 檔案不會被刪掉。`, t`刪除`)) return;
      try { await changeSets({ do: 'remove', id: set.id }); d.close(); } catch (error) { fail(error); }
    } }, t`刪除選單`),
    h('button', { type: 'button', onclick: () => d.close() }, t`取消`), h('button', { class: 'primary' }, t`儲存`))), { wide: true });
}

function setCard(set, close) {
  const used = usedSet()?.id === set.id;
  const files = set.loras.map(r => lora(r.lora));
  return h('article', { class: 'card set' + (used ? ' chosen' : '') },
    set.loras.length > 0 && h('div', { class: 'pics' }, files.slice(0, 4).map(f => picture('l', f || { label: '?' }))),
    h('div', { class: 'card-body' }, h('b', {}, set.name),
      set.loras.map((r, i) => h('div', { class: 'row set-line' }, h('span', { class: 'grow' + (files[i] ? '' : ' warn'), title: r.name }, files[i] ? r.name : t`${r.name}（找不到檔案）`), h('span', { class: 'muted' }, String(r.weight)))),
      set.prompt && h('p', { class: 'words', title: set.prompt }, set.prompt)),
    h('div', { class: 'row' }, h('button', { type: 'button', class: used ? 'on' : 'primary', onclick: () => {
      if (used) { dropSet(); emit('redraw'); toast(t`已拿掉「${set.name}」`); return; }
      const { missing, undo } = useSet(set);
      close?.();
      emit('redraw');
      toast(t`已帶入「${set.name}」` + (missing.length ? t`，但找不到：${missing.join(t`、`)}` : ''), { label: t`復原`, run: undo });
    } }, used ? t`已帶入，按一下拿掉` : t`帶入`), h('button', { type: 'button', class: 'icon-button', 'aria-label': t`編輯 ${set.name}`, onclick: () => editSet(set) }, icon('edit'))));
}

function useButton(item) {
  const used = S.loras.some(r => r.lora === item.lora);
  return h('button', { type: 'button', class: used ? 'on' : 'primary', onclick: () => {
    if (used) dropLora(item.lora); else addLora(item);
    emit('redraw');
  } }, used ? t`已加入` : t`加入`);
}

function fileCard(file, tick) {
  const known = saved(file);
  const groups = [...new Set(known.map(i => i.group).filter(Boolean))];
  return h('article', { class: 'card' + (tick && view.ticked.has(file.name) ? ' chosen' : '') }, picture('l', file),
    tick && h('label', { class: 'tick', title: t`勾起來存成選單` }, h('input', { type: 'checkbox', checked: view.ticked.has(file.name), 'aria-label': t`勾選 ${file.title}`, onchange: e => {
      e.target.checked ? view.ticked.add(file.name) : view.ticked.delete(file.name);
      e.target.closest('.card').classList.toggle('chosen', e.target.checked);
      tick();
    } })),
    h('div', { class: 'card-body' }, h('b', { title: file.name }, file.title), h('p', { class: 'words', title: file.words.join('\n') }, file.words[0] || t`沒有觸發詞資料`),
      groups.length > 0 && h('div', { class: 'chips' }, groups.map(g => h('span', { class: 'tag' }, g))),
      h('small', {}, file.name.replaceAll('\\', '/').replace(/\.\w+$/, ''))),
    h('div', { class: 'row' }, useButton(ready(file)),
      h('button', { type: 'button', onclick: () => editItem(known[0] || fromFile(file)) }, t`分類／設定`)));
}

async function editGroups() {
  const body = h('div', {});
  const draw = () => fill(body, 
    ...D.menu.groups.map(g => h('div', { class: 'row line' }, h('span', { class: 'grow' }, g),
      h('button', { type: 'button', onclick: async () => {
        const name = await askText(t`改分類名稱`, t`名稱`, g);
        if (!name || name === g) return;
        await changeMenu({ do: 'rename group', old: g, name }).catch(fail);
        if (view.group === g) view.group = name;
        draw(); emit('redraw');
      } }, t`改名`),
      h('button', { type: 'button', class: 'danger', onclick: async () => {
        if (!await ask(t`刪除分類`, t`要刪除「${g}」這個分類嗎？裡面的 LoRA 會留著，變成未分類。`, t`刪除`)) return;
        await changeMenu({ do: 'remove group', old: g }).catch(fail);
        if (view.group === g) view.group = '';
        draw(); emit('redraw');
      } }, t`刪除`))),
    !D.menu.groups.length && h('p', { class: 'muted' }, t`還沒有分類。`),
    h('div', { class: 'row end' }, h('button', { type: 'button', class: 'primary', onclick: async () => {
      const name = await askText(t`新增分類`, t`名稱`);
      if (name) { await changeMenu({ do: 'add group', name }).catch(fail); draw(); }
    } }, t`新增分類`)));
  draw();
  dialog(t`分類`, body);
}

let reading = false;
export const refreshButton = text => h('button', { type: 'button', class: 'refresh', disabled: reading, onclick: async e => {
  const button = e.currentTarget;
  reading = button.disabled = true;
  button.lastChild.textContent = t`讀取中…`;
  try {
    const found = await api('/api/refresh', { method: 'POST', body: {} });
    await load(false);
    toast(found.new.length ? t`找到 ${found.new.length} 個新的：${found.new.slice(0, 3).join(t`、`)}${found.new.length > 3 ? '…' : ''}`
      : t`沒有新的檔案（${found.loras} 個 LoRA、${found.models} 個模型）。這裡只列 Anima 的檔案：放在名稱有 anima 的資料夾，或到 ComfyUI 的「LoRA 管理」把基礎模型改成 Anima`);
  } catch (error) { fail(error); }
  reading = button.disabled = false;
  button.lastChild.textContent = text;
  emit('refreshed');
} }, icon('again'), reading ? t`讀取中…` : text);

function cards(close) {
  if (view.group !== NONE && !D.menu.groups.includes(view.group)) view.group = '';
  const menu = view.tab === 'menu';
  const box = h('div', { class: 'cards' + (menu ? ' sets' : '') });
  const bar = h('div', { class: 'ticked' });
  const ticks = () => {
    const files = D.loras.filter(l => view.ticked.has(l.name));
    bar.hidden = !files.length;
    fill(bar, h('span', { class: 'grow' }, t`勾了 ${files.length} 個 LoRA`), h('button', { type: 'button', onclick: () => { view.ticked.clear(); emit('redraw'); } }, t`取消勾選`),
      h('button', { type: 'button', class: 'primary', onclick: () => editSet({ loras: files.map(setRow) }, () => { view.ticked.clear(); view.tab = 'menu'; view.search = ''; emit('redraw'); }) }, t`存成選單`));
  };
  const draw = () => {
    if (menu) {
      const words = view.search.toLowerCase();
      const sets = D.sets.filter(s => `${s.name} ${s.prompt} ${s.loras.map(r => r.name).join(' ')}`.toLowerCase().includes(words));
      fill(box, ...sets.map(s => setCard(s, close)));
      if (!sets.length) box.append(h('div', { class: 'empty' }, h('p', {}, D.sets.length ? t`沒有符合的選單。` : t`一個選單是一組搭配：勾好幾個 LoRA，設好權重和提示詞。之後按「帶入」就全部一起用。`),
        !D.sets.length && h('button', { type: 'button', class: 'primary', onclick: () => editSet({}) }, icon('plus'), t`建立第一個選單`)));
    } else {
      const files = D.loras.filter(l => inGroup(l, view.group) && matches(l, view.search));
      fill(box, ...files.map(f => fileCard(f, !close && ticks)));
      if (!files.length) box.append(h('p', { class: 'muted' }, view.search || !view.group ? t`沒有符合的 Anima LoRA。` : view.group === NONE ? t`全部都已經分類了。` : t`這個分類還沒有 LoRA。到「全部」找到要放的，按「分類／設定」。`));
    }
  };
  draw();
  ticks();
  const tab = (id, name) => h('button', { type: 'button', 'aria-pressed': String(view.tab === id), onclick: () => { view.tab = id; emit('redraw'); } }, name);
  return [h('div', { class: 'bar' }, h('div', { class: 'segments' }, tab('menu', t`我的選單`), tab('files', t`所有檔案`)),
    search(view.search, v => { view.search = v; draw(); }),
    h('span', { class: 'grow' }), toggle(t`模糊成人預覽圖`, blur, v => { blur = v; localStorage.setItem('darkarts.blur', v ? '1' : '0'); emit('redraw'); }),
    !menu && refreshButton(t`重新整理`),
    !menu && !close && h('button', { type: 'button', onclick: editGroups }, t`管理分類`),
    menu && h('button', { type: 'button', class: close ? '' : 'primary', onclick: () => editSet({}) }, icon('plus'), t`新增選單`)),
  (!menu || D.manager === 'login') && managerNote(close),
  !menu && groupChips(view.group, g => { view.group = g; emit('redraw'); }),
  box, !menu && !close && bar];
}

/** Why preview pictures and trigger words are missing. */
function managerNote(close) {
  if (D.manager === 'login' && D.connection.own) {
    return h('div', { class: 'row wrap' }, h('p', { class: 'muted' }, t`這裡沒有預覽圖和觸發詞，因為 ComfyUI 的「LoRA 管理」設了密碼。名稱和資料夾都沒有 anima 的檔案也不會列出。`),
      h('button', { type: 'button', onclick: () => { close?.(); location.hash = 'settings'; } }, t`到「設定」登入`));
  }
  const text = D.manager === 'none' ? t`這裡沒有預覽圖和觸發詞，因為 ComfyUI 沒有安裝 ComfyUI-CivitAI-Manager-Plus 或 ComfyUI-Lora-Manager。名稱和資料夾都沒有 anima 的檔案也不會列出。`
    : D.manager === 'login' ? t`這裡沒有預覽圖和觸發詞，因為 ComfyUI 的「LoRA 管理」設了密碼。名稱和資料夾都沒有 anima 的檔案也不會列出。要登入，請在執行 Anima StoryBoard 的那台電腦上，用 127.0.0.1 或 localhost 打開「設定」頁。`
      : D.manager === 'busy' ? t`ComfyUI 的「LoRA 管理」還在讀取檔案，有些預覽圖和觸發詞還沒出現。讀完會自動更新。第一次用 ComfyUI-Lora-Manager 的話，請先打開它的頁面完成設定。` : '';
  return text && h('p', { class: 'muted' }, text);
}

export const page = () => h('div', { class: 'sheet', data: { view: view.tab } }, cards());

export function chooser(onRedraw, tab) {
  view.tab = tab;
  let d;
  const close = () => d.close();
  const body = h('div', { class: 'chooser' }, cards(close));
  const off = onRedraw(() => { const top = body.parentElement?.scrollTop; fill(body, ...cards(close).filter(Boolean)); if (body.parentElement) body.parentElement.scrollTop = top; });
  d = dialog(t`加入 LoRA`, body, { wide: true, onclose: off });
}
