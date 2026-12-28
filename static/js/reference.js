// The page 參考: somebody else's picture, its prompt sorted like 自己選, so that single parts of it can be taken over.
import { h, fill, icon, toast, fail } from './ui.js';
import { S, api } from './state.js';
import { promptBox, learn, order } from './chips.js';
import { wordsIn, has, add, remove, pieces } from './words-text.js';

const seen = { url: '', name: '', text: '', note: '' };      // stays while the page is open; nothing is saved
const bare = text => text.replaceAll('\\', '');

async function copy(text) {
  try { await navigator.clipboard.writeText(text); toast('已複製'); } catch { toast('瀏覽器不讓網頁複製，請改用「加入」。'); }
}

export function page() {
  const list = h('div', { class: 'subjects' });
  const picture = h('div', {});
  const note = h('p', { class: 'warn', role: 'status' });
  const input = h('input', { type: 'file', accept: 'image/png,image/webp,image/jpeg', hidden: true, onchange: () => { take(input.files[0]); input.value = ''; } });
  const box = h('textarea', { rows: 8, value: seen.text, placeholder: '也可以直接把網頁上的提示詞貼在這裡', oninput: () => { seen.text = box.value; clearTimeout(timer); timer = setTimeout(sort, 250); } });
  const own = promptBox('prompt', { changed: () => draw() });
  let timer, turn = 0, rows = [], loras = [], hidden = 0;

  const written = r => r.weight ? `(${r.text}:${r.weight})` : r.text;
  function group(name, items, known) {
    const missing = items.filter(r => !has(known, r.text));
    return h('section', { class: 'shelf' },
      h('div', { class: 'row' }, h('h3', { class: 'grow' }, name),
        h('button', { type: 'button', class: 'link', id: `add ${name}`, disabled: !missing.length, onclick: () => own.write(missing.reduce((text, r) => add(text, written(r)), S.prompt)) }, '整組加入'),
        h('button', { type: 'button', class: 'link', onclick: () => copy(items.map(written).join(', ')) }, '複製')),
      h('div', { class: 'chips' }, items.map(r => {
        const there = has(known, r.text);
        return h('button', { type: 'button', class: 'chip word', id: `r ${r.text}`, 'aria-pressed': String(there), title: there ? '再點一下拿掉' : '點一下加進「想畫什麼」', onclick: () => own.write(there ? remove(S.prompt, r.text) : add(S.prompt, written(r))) },
          h('span', {}, r.zh || bare(written(r))), r.zh && h('small', {}, bare(written(r))));
      })));
  }
  function draw() {
    const focus = document.activeElement?.id;
    const top = list.scrollTop, place = window.scrollY;
    const known = wordsIn(S.prompt);
    fill(list, !rows.length && !hidden && !loras.length && h('p', { class: 'muted' }, '放一張圖，或貼上提示詞，這裡會照「自己選」的分類列出來。點一下就加進「想畫什麼」。'),
      order.map(name => [name, rows.filter(r => r.shelf === name)]).filter(([, items]) => items.length).map(([name, items]) => group(name, items, known)),
      loras.length > 0 && h('p', { class: 'muted' }, `這張圖另外用了 LoRA：${loras.join('、')}。提示詞一樣，畫風也可能不同。`),
      hidden > 0 && h('p', { class: 'muted' }, `有 ${hidden} 個成人或未成年相關的詞，這一頁不列出來。`));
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
  function drawPicture() {
    note.textContent = seen.note;
    fill(picture, h('button', { type: 'button', class: seen.url ? 'shown' : 'quiet', onclick: () => input.click() }, seen.url ? h('img', { src: seen.url, alt: `參考圖 ${seen.name}，點一下換一張` }) : [icon('image'), '放一張圖']));
  }
  async function take(file) {
    if (!file) return;
    if (!file.type.startsWith('image/')) return toast('請放圖片檔。');
    const mine = ++turn;
    try {
      const answer = await api('/api/look', { method: 'POST', raw: file });
      if (mine !== turn) return;
      if (seen.url) URL.revokeObjectURL(seen.url);
      Object.assign(seen, { url: URL.createObjectURL(file), name: file.name, text: answer.prompt, note: answer.prompt ? '' : '這張圖裡沒有附提示詞。網頁上看得到的話，複製後貼到下面。' });
      box.value = seen.text;
      drawPicture();
      await sort();
    } catch (error) { fail(error); }
  }

  const root = h('div', { class: 'sheet builder own reference', ondragover: e => { if (e.dataTransfer.types.includes('Files')) { e.preventDefault(); root.classList.add('over'); } }, ondragleave: e => { if (!root.contains(e.relatedTarget)) root.classList.remove('over'); },
    ondrop: e => { if (!e.dataTransfer.files.length) return; e.preventDefault(); root.classList.remove('over'); take(e.dataTransfer.files[0]); } },
  h('div', { class: 'builder-left' }, input, picture, note, h('label', { class: 'field' }, h('span', {}, '這張圖的提示詞'), box), h('small', {}, '圖片只用來讀提示詞，不會存起來。')),
  list, h('aside', { class: 'result' }, own.el, h('small', {}, '和「生成」頁是同一段文字。')));
  drawPicture();
  draw();
  if (seen.text) sort();
  return root;
}
