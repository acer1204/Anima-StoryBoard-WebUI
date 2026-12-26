// LoRA page: the user's own menu, and every installed file.
import { h, fill, icon, toast, fail, dialog, ask, askText, slider, toggle } from './ui.js';
import { S, D, api, lora, addLora, dropLora, fromFile, emit, load } from './state.js';

const NONE = ' ';      // the filter 未分類; a real category never is a blank
const view = { tab: 'menu', group: '', search: '' };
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

export function editItem(item) {
  const isNew = !item.id;
  const draft = { group: '', note: '', ...structuredClone(item) };
  const file = () => lora(draft.lora);
  const name = h('input', { type: 'text', value: draft.name || '', maxLength: 80 });
  const trigger = h('textarea', { rows: 3, value: draft.trigger || '', placeholder: '例如：hinata hyuga, purple eyes' });
  const note = h('input', { type: 'text', value: draft.note || '', placeholder: '給自己看的，不會送出' });
  const groups = h('div', { class: 'chips', role: 'group', 'aria-label': '分類' });
  const drawGroups = () => fill(groups, ...['', ...new Set([...D.menu.groups, draft.group].filter(Boolean))].map(g =>
    h('button', { type: 'button', class: 'chip', 'aria-pressed': String((draft.group || '') === g), onclick: () => { draft.group = g; drawGroups(); } }, g || '未分類')),
  h('button', { type: 'button', class: 'chip', onclick: async () => {
    const name = (await askText('新分類', '名稱'))?.trim();
    if (name) { draft.group = name.slice(0, 40); drawGroups(); }
  } }, icon('plus'), '新分類'));
  drawGroups();
  const words = h('div', { class: 'chips' });
  const drawWords = () => fill(words, ...(file()?.words || []).map(w => h('button', { type: 'button', class: 'chip', title: w, onclick: () => {
    const now = trigger.value.trim().replace(/,$/, '');
    if (!now.includes(w)) trigger.value = now ? `${now}, ${w}` : w;
  } }, '+ ' + (w.length > 60 ? w.slice(0, 60) + '…' : w))));
  const chosen = h('button', { type: 'button', class: 'pick', onclick: () => pickFile(f => {
    draft.lora = f.name;
    if (!name.value.trim()) name.value = f.title;
    if (!trigger.value.trim()) trigger.value = f.words[0] || '';
    chosen.firstChild.textContent = f.label;
    drawWords();
  }) }, h('span', {}, file()?.label || draft.lora || '選擇檔案…'), icon('down'));
  drawWords();
  const passes = draft.passes ||= [true, true, true];
  const form = h('form', { onsubmit: async e => {
    e.preventDefault();
    if (!draft.lora) return toast('請先選 LoRA 檔案。');
    const done = { ...draft, name: name.value, trigger: trigger.value, note: note.value };
    try { await changeMenu({ do: 'save', item: done }); toast('已存到你的選單'); d.close(); } catch (error) { fail(error); }
  } },
  h('div', { class: 'field' }, h('span', {}, '檔案'), chosen),
  h('label', { class: 'field' }, h('span', {}, '名稱'), name),
  h('div', { class: 'field' }, h('span', {}, '分類'), groups),
  h('label', { class: 'field' }, h('span', {}, '觸發詞'), trigger), words,
  slider('強度', draft.weight ?? 1, [0, 2, .05], v => { draft.weight = v; }, '一般是 0.6～1。作者有寫建議值就用作者的'),
  h('div', { class: 'field' }, h('span', {}, '用在哪幾次'), passButtons(passes, () => {})),
  h('label', { class: 'field' }, h('span', {}, '備註'), note),
  h('div', { class: 'row end' },
    !isNew && h('button', { type: 'button', class: 'danger left', onclick: async () => {
      if (!await ask('從選單移除', `要把「${item.name}」從選單移除嗎？LoRA 檔案不會被刪掉。`, '移除')) return;
      try { await changeMenu({ do: 'remove', id: item.id }); d.close(); } catch (error) { fail(error); }
    } }, '從選單移除'),
    h('button', { type: 'button', onclick: () => d.close() }, '取消'), h('button', { class: 'primary' }, '儲存')));
  const d = dialog(isNew ? '加到我的選單' : '編輯', form);
}

export function passButtons(passes, change) {
  const names = ['畫圖', '精修', '再次精修'];
  return h('div', { class: 'chips' }, names.map((n, i) => h('button', { type: 'button', class: 'chip', 'aria-pressed': String(passes[i]), onclick: e => {
    passes[i] = !passes[i];
    e.currentTarget.setAttribute('aria-pressed', String(passes[i]));
    change();
  } }, n)));
}

function pickFile(done) {
  const list = h('div', { class: 'file-list' });
  const search = h('input', { type: 'search', placeholder: '搜尋檔名', oninput: () => draw() });
  const draw = () => {
    const words = search.value.toLowerCase();
    fill(list, ...D.loras.filter(l => `${l.name} ${l.title}`.toLowerCase().includes(words)).map(l =>
      h('button', { type: 'button', class: 'file', onclick: () => { done(l); d.close(); } }, picture('l', l), h('span', {}, h('b', {}, l.title), h('small', {}, l.name)))));
  };
  draw();
  const d = dialog('選擇 LoRA 檔案', [search, list]);
}

function useButton(item) {
  const used = S.loras.some(r => r.lora === item.lora);
  return h('button', { type: 'button', class: used ? 'on' : 'primary', onclick: () => {
    if (used) dropLora(item.lora); else addLora(item);
    emit('redraw');
  } }, used ? '已加入' : '加入');
}

function menuCard(item) {
  const file = lora(item.lora);
  return h('article', { class: 'card' + (file ? '' : ' off') }, picture('l', file || { label: '?' }),
    h('div', { class: 'card-body' }, h('b', { title: item.lora }, item.name), h('p', { class: 'words', title: item.trigger }, item.trigger || '沒有觸發詞'),
      h('small', {}, `強度 ${item.weight}`, item.note && ` · ${item.note}`), !file && h('em', { class: 'warn' }, '找不到檔案')),
    h('div', { class: 'row' }, useButton(item), h('button', { type: 'button', class: 'icon-button', 'aria-label': `編輯 ${item.name}`, onclick: () => editItem(item) }, icon('edit'))));
}

const saved = file => D.menu.items.filter(i => lora(i.lora) === file);
const inGroup = group => !view.group || (group || NONE) === view.group;

function fileCard(file) {
  const known = saved(file);
  const groups = [...new Set(known.map(i => i.group).filter(Boolean))];
  return h('article', { class: 'card' }, picture('l', file),
    h('div', { class: 'card-body' }, h('b', { title: file.name }, file.title), h('p', { class: 'words', title: file.words.join('\n') }, file.words[0] || '沒有觸發詞資料'),
      groups.length > 0 && h('div', { class: 'chips' }, groups.map(g => h('span', { class: 'tag' }, g))),
      h('small', {}, file.name.replaceAll('\\', '/').replace(/\.\w+$/, ''))),
    h('div', { class: 'row' }, useButton(fromFile(file)),
      h('button', { type: 'button', onclick: () => editItem(known[0] || fromFile(file)) }, known.length ? '改分類' : '存到選單')));
}

async function editGroups() {
  const body = h('div', {});
  const draw = () => fill(body, 
    ...D.menu.groups.map(g => h('div', { class: 'row line' }, h('span', { class: 'grow' }, g),
      h('button', { type: 'button', onclick: async () => {
        const name = await askText('改分類名稱', '名稱', g);
        if (!name || name === g) return;
        await changeMenu({ do: 'rename group', old: g, name }).catch(fail);
        if (view.group === g) view.group = name;
        draw(); emit('redraw');
      } }, '改名'),
      h('button', { type: 'button', class: 'danger', onclick: async () => {
        if (!await ask('刪除分類', `要刪除「${g}」這個分類嗎？裡面的 LoRA 會留著，變成未分類。`, '刪除')) return;
        await changeMenu({ do: 'remove group', old: g }).catch(fail);
        if (view.group === g) view.group = '';
        draw(); emit('redraw');
      } }, '刪除'))),
    !D.menu.groups.length && h('p', { class: 'muted' }, '還沒有分類。'),
    h('div', { class: 'row end' }, h('button', { type: 'button', class: 'primary', onclick: async () => {
      const name = await askText('新增分類', '名稱');
      if (name) { await changeMenu({ do: 'add group', name }).catch(fail); draw(); }
    } }, '新增分類')));
  draw();
  dialog('分類', body);
}

let reading = false;
export const refreshButton = text => h('button', { type: 'button', class: 'refresh', disabled: reading, onclick: async e => {
  const button = e.currentTarget;
  reading = button.disabled = true;
  button.lastChild.textContent = '讀取中…';
  try {
    const found = await api('/api/refresh', { method: 'POST', body: {} });
    await load(false);
    toast(found.new.length ? `找到 ${found.new.length} 個新的：${found.new.slice(0, 3).join('、')}${found.new.length > 3 ? '…' : ''}`
      : `沒有新的檔案（${found.loras} 個 LoRA、${found.models} 個模型）。這裡只列 Anima 的檔案：放在名稱有 anima 的資料夾，或在 LoRA Manager 標示為 Anima`);
  } catch (error) { fail(error); }
  reading = false;
  emit('redraw');
} }, icon('again'), reading ? '讀取中…' : text);

function cards(inDialog) {
  if (view.group !== NONE && !D.menu.groups.includes(view.group)) view.group = '';
  const box = h('div', { class: 'cards' });
  const draw = () => {
    const words = view.search.toLowerCase();
    if (view.tab === 'menu') {
      const items = D.menu.items.filter(i => inGroup(i.group) && `${i.name} ${i.trigger} ${i.lora} ${i.note}`.toLowerCase().includes(words));
      fill(box, ...items.map(menuCard));
      if (!items.length) box.append(h('div', { class: 'empty' }, h('p', {}, D.menu.items.length || view.group ? (words ? '沒有符合的項目。' : view.group === NONE ? '選單裡的 LoRA 都已經分類了。' : '這個分類還沒有 LoRA。到「所有檔案」找到要放的，按「存到選單」再選分類。') : '選單還是空的。把常用的 LoRA 存進來，以後點一下就能用，觸發詞和強度都會自動帶入。'),
        !words && view.group !== NONE && h('button', { type: 'button', class: 'primary', onclick: () => { view.tab = 'files'; view.group = ''; emit('redraw'); } }, '從已安裝的檔案挑')));
    } else {
      const files = D.loras.filter(l => (saved(l).length ? saved(l).some(i => inGroup(i.group)) : inGroup('')) && `${l.name} ${l.title} ${l.words.join(' ')}`.toLowerCase().includes(words));
      fill(box, ...files.map(fileCard));
      if (!files.length) box.append(h('p', { class: 'muted' }, view.group && !words ? view.group === NONE ? '全部都已經分類了。' : '這個分類還沒有 LoRA。到「全部」找到要放的，按「存到選單」再選分類。' : '沒有符合的 Anima LoRA。'));
    }
  };
  draw();
  const tab = (id, name) => h('button', { type: 'button', 'aria-pressed': String(view.tab === id), onclick: () => { view.tab = id; emit('redraw'); } }, name);
  return [h('div', { class: 'bar' }, h('div', { class: 'segments' }, tab('menu', '我的選單'), tab('files', '所有檔案')),
    h('input', { type: 'search', placeholder: '搜尋', 'aria-label': '搜尋 LoRA', value: view.search, oninput: e => { view.search = e.target.value; draw(); } }),
    h('span', { class: 'grow' }), toggle('模糊成人預覽圖', blur, v => { blur = v; localStorage.setItem('darkarts.blur', v ? '1' : '0'); emit('redraw'); }),
    refreshButton('重新整理'),
    !inDialog && h('button', { type: 'button', onclick: editGroups }, '管理分類'),
    h('button', { type: 'button', class: inDialog ? '' : 'primary', onclick: () => editItem({ lora: '', name: '', weight: 1, trigger: '' }) }, icon('plus'), '新增')),
  D.menu.groups.length > 0 && h('div', { class: 'chips' }, ['', ...D.menu.groups, NONE].map(g =>
    h('button', { type: 'button', class: 'chip', 'aria-pressed': String(view.group === g), onclick: () => { view.group = g; emit('redraw'); } }, g === NONE ? '未分類' : g || '全部'))),
  box];
}

export const page = () => h('div', { class: 'sheet' }, cards(false));

export function chooser(onRedraw) {
  const body = h('div', { class: 'chooser' }, cards(true));
  const off = onRedraw(() => { const top = body.parentElement?.scrollTop; fill(body, ...cards(true).filter(Boolean)); if (body.parentElement) body.parentElement.scrollTop = top; });
  dialog('加入 LoRA', body, { wide: true, onclose: off });
}
