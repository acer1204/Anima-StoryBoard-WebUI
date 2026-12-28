// The page 參考: somebody else's picture, its prompt sorted like 自己選, so that single parts of it can be taken over. The pictures stay on the server.
import { t, title, chinese } from './i18n.js';
import { h, fill, icon, toast, fail, dialog, ask } from './ui.js';
import { S, api, emit } from './state.js';
import { tile, wall } from './gallery.js';
import { promptBox, learn, order } from './chips.js';
import { wordsIn, has, add, remove, pieces } from './words-text.js';

const EMPTY = { id: '', name: '', text: '', own: 0, saved: '' };
const seen = { ...EMPTY };          // the open picture; own: the words come from its file and are never changed on the server
let loose = '';                    // text that was pasted without a picture; comes back with 清空
let typed = 0;
addEventListener('input', () => { typed += 1; }, true);
let all = false;                    // the list of all pictures instead of the open one
const bare = text => text.replaceAll('\\', '');

async function copy(text) {
  try { await navigator.clipboard.writeText(text); toast(t`已複製`); } catch { toast(t`瀏覽器不讓網頁複製，請改用「加入」。`); }
}

const urlOf = id => `/api/reference/${id}`;
const redraw = () => { if (location.hash === '#reference') emit('redraw'); };

// Words that were pasted for a picture without any are kept with it.
let line = Promise.resolve();
function store() {
  if (!seen.id || seen.own || seen.text === seen.saved) return;
  const { id, text } = seen;
  seen.saved = text;
  line = line.then(() => api('/api/references', { method: 'PUT', body: { id, prompt: text } })).catch(error => { if (seen.id === id) seen.saved = null; fail(error); });
}
function open(ref, dropped = false) {
  store();
  const pasted = dropped && !ref.prompt && !seen.id ? seen.text : '';        // pasted first, then the picture that belongs to it
  if (!seen.id) loose = pasted ? '' : seen.text;
  Object.assign(seen, { id: ref.id, name: ref.name, text: ref.prompt || pasted, own: ref.own, saved: ref.prompt });
  store();
  all = false;
  redraw();
}
function clear() { store(); Object.assign(seen, EMPTY, { text: loose }); loose = ''; redraw(); }

async function take(files) {
  files = [...files].filter(f => f.type.startsWith('image/'));
  if (!files.length) return toast(t`請放圖片檔。`);
  if (files.length > 1) toast(t`正在存 ${files.length} 張…`);
  const began = typed;
  let last = null, added = 0, known = 0;
  for (const file of files) {
    try {
      last = await api(`/api/references?name=${encodeURIComponent(file.name)}`, { method: 'POST', raw: file });
      if (last.known) known += 1; else added += 1;
    } catch (error) { toast(t`${file.name}：${error.message}`); }
  }
  if (!last) return;
  if (files.length > 1 || known) toast(files.length === 1 ? t`這張之前就存過了` : [added && t`已存 ${added} 張`, known && t`${known} 張之前就存過了`].filter(Boolean).join(t`，`));
  while (typed !== began && document.activeElement?.matches('textarea,input')) await new Promise(r => setTimeout(r, 300));      // not in the middle of a word
  if (files.length === 1) { open(last, true); return; }
  all = true;
  redraw();
}

const tabs = () => h('div', { class: 'segments' }, [[false, t`目前這張`], [true, t`已存的圖`]].map(([value, name]) => h('button', { type: 'button', 'aria-pressed': String(all === value), onclick: () => { store(); all = value; redraw(); } }, name)));
const chooser = () => {
  const input = h('input', { type: 'file', accept: 'image/png,image/webp,image/jpeg', multiple: true, hidden: true, onchange: () => { take([...input.files]); input.value = ''; } });
  return input;
};
function dropping(root) {
  root.addEventListener('dragover', e => { if (e.dataTransfer.types.includes('Files')) { e.preventDefault(); root.classList.add('over'); } });
  root.addEventListener('dragleave', e => { if (!root.contains(e.relatedTarget)) root.classList.remove('over'); });
  root.addEventListener('drop', e => { if (!e.dataTransfer.files.length) return; e.preventDefault(); root.classList.remove('over'); take(e.dataTransfer.files); });
  return root;
}

function saved() {
  const input = chooser();
  const { grid, more, find, sizes } = wall({ url: '/api/references?', ready: () => line, empty: t`還沒有參考圖。把圖片拖進來，或按「放圖片」。`,
    make: ref => tile({ id: ref.id, label: ref.name, src: urlOf(ref.id) + '?small', width: ref.width, height: ref.height, open: () => open(ref) }) });
  return dropping(h('div', { class: 'sheet', data: { view: 'all' } },
    h('div', { class: 'bar' }, tabs(), find, h('span', { class: 'grow' }), sizes, input, h('button', { type: 'button', onclick: () => input.click() }, icon('image'), t`放圖片`)),
    grid, more));
}

export function page(cleanup) {
  if (all) return saved();
  const list = h('div', { class: 'subjects' });
  const picture = h('div', {});
  const note = h('p', { class: 'warn', role: 'status' });
  const input = chooser();
  const box = h('textarea', { rows: 8, value: seen.text, placeholder: t`也可以直接把網頁上的提示詞貼在這裡`, onblur: store, oninput: () => { seen.text = box.value; clearTimeout(timer); timer = setTimeout(() => { sort(); store(); }, 400); drawNote(); } });
  const own = promptBox('prompt', { changed: () => draw() });
  let timer, turn = 0, rows = [], loras = [], hidden = 0;

  const written = r => r.weight ? `(${r.text}:${r.weight})` : r.text;
  function group(name, items, known) {
    const missing = items.filter(r => !has(known, r.text));
    return h('section', { class: 'shelf' },
      h('div', { class: 'row' }, h('h3', { class: 'grow' }, title(name)),
        h('button', { type: 'button', class: 'link', id: `add ${name}`, disabled: !missing.length, onclick: () => own.write(missing.reduce((text, r) => add(text, written(r)), S.prompt)) }, t`整組加入`),
        h('button', { type: 'button', class: 'link', onclick: () => copy(items.map(written).join(', ')) }, t`複製`)),
      h('div', { class: 'chips' }, items.map(r => {
        const there = has(known, r.text);
        const zh = chinese(r.zh);
        return h('button', { type: 'button', class: 'chip word', id: `r ${r.text}`, 'aria-pressed': String(there), title: there ? t`再點一下拿掉` : t`點一下加進「想畫什麼」`, onclick: () => own.write(there ? remove(S.prompt, r.text) : add(S.prompt, written(r))) },
          h('span', {}, zh || bare(written(r))), zh && h('small', {}, bare(written(r))));
      })));
  }
  function draw() {
    const focus = document.activeElement?.id;
    const top = list.scrollTop, place = window.scrollY;
    const known = wordsIn(S.prompt);
    fill(list, !rows.length && !hidden && !loras.length && h('p', { class: 'muted' }, t`放一張圖，或貼上提示詞，這裡會照「自己選」的分類列出來。點一下就加進「想畫什麼」。`),
      order.map(name => [name, rows.filter(r => r.shelf === name)]).filter(([, items]) => items.length).map(([name, items]) => group(name, items, known)),
      loras.length > 0 && h('p', { class: 'muted' }, t`這張圖另外用了 LoRA：${loras.join(t`、`)}。提示詞一樣，畫風也可能不同。`),
      hidden > 0 && h('p', { class: 'muted' }, t`有 ${hidden} 個成人或未成年相關的詞，這一頁不列出來。`));
    list.scrollTop = top;
    window.scrollTo(0, place);
    if (focus && document.activeElement === document.body) document.getElementById(focus)?.focus({ preventScroll: true });
  }
  async function sort() {
    const mine = ++turn;
    const found = pieces(seen.text);
    try {
      const answer = await learn(found.words.map(w => w.text));
      if (mine !== turn) return;
      const all = found.words.map((w, i) => ({ ...answer[i], weight: w.weight }));
      hidden = all.filter(r => !r.shelf).length;
      rows = all.filter((r, i) => r.shelf && all.findIndex(o => o.text === r.text) === i);
      loras = found.loras;
      draw();
    } catch (error) { fail(error); }
  }
  const drawNote = () => { note.textContent = seen.id && !seen.text.trim() ? t`這張圖裡沒有附提示詞。網頁上看得到的話，複製後貼到下面，會和圖一起存。` : ''; };
  function drawPicture() {
    drawNote();
    const link = (name, hint, onclick) => h('button', { type: 'button', class: 'link', title: hint, onclick }, name);
    fill(picture, !seen.id ? h('button', { type: 'button', class: 'quiet', onclick: () => input.click() }, icon('image'), t`放一張圖`) : [
      h('button', { type: 'button', class: 'shown', title: t`看大圖`, onclick: () => dialog(seen.name || t`參考圖`, h('div', { class: 'viewer-pic' }, h('img', { src: urlOf(seen.id), alt: '' })), { wide: true }) }, h('img', { src: urlOf(seen.id), alt: t`參考圖 ${seen.name}` })),
      h('div', { class: 'row' }, link(t`放另一張`, '', () => input.click()), link(t`清空`, t`回到空白，圖還在「已存的圖」`, clear), h('span', { class: 'grow' }), link(t`刪除`, t`從伺服器刪掉這張參考圖`, erase))]);
  }
  async function erase() {
    const { id } = seen;
    if (!await ask(t`刪除參考圖`, t`要刪掉這張參考圖嗎？存在伺服器上的圖和提示詞都會刪掉，找不回來。`, t`刪除`)) return;
    try {
      await line;
      await api('/api/references/remove', { method: 'POST', body: { id } });
      if (seen.id === id) { Object.assign(seen, EMPTY, { text: loose }); loose = ''; }
      all = true;
      redraw();
      toast(t`已刪除`);
    } catch (error) { fail(error); }
  }

  cleanup(() => { clearTimeout(timer); store(); });
  const root = dropping(h('div', { class: 'sheet builder own reference', data: { view: 'one' } },
  h('div', { class: 'builder-left' }, tabs(), input, picture, note, h('label', { class: 'field' }, h('span', {}, t`這張圖的提示詞`), box), h('small', {}, t`圖片會存在伺服器上，之後可以從「已存的圖」打開。`, seen.id && seen.own ? t`在這裡改字不會動到存下來的提示詞。` : '')),
  list, h('aside', { class: 'result' }, own.el, h('small', {}, t`和「生成」頁是同一段文字。`))));
  drawPicture();
  draw();
  if (seen.text) sort();
  return root;
}
