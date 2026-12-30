// Things that are set once and rarely touched.
import { wanted, want } from './complete.js';
import { t, fromServer } from './i18n.js';
import { h, toast, fail, ask, askText, slider, select, toggle } from './ui.js';
import { S, D, live, api, set, apply, emit, on, model, startWords } from './state.js';
import { chooseModel } from './generate.js';
import { refreshButton } from './lora.js';

const NOTE = ['steps', 'cfg', 'sampler', 'scheduler', 'clip', 'clip_type', 'vae'];
const card = (title, hint, ...body) => h('section', { class: 'group' }, h('h2', {}, title), hint && h('p', { class: 'muted' }, hint), body);
const redraw = changes => { set(changes); emit('redraw'); };

function presets() {
  const put = async change => { try { D.presets = await api('/api/presets', { method: 'POST', body: change }); emit('redraw'); } catch (error) { fail(error); } };
  return card(t`常用設定`, t`把現在的全部設定（模型、LoRA、比例、提示詞…）存起來，以後點一下就換回來。`,
    D.presets.map(p => h('div', { class: 'row line' }, h('span', { class: 'grow' }, p.name),
      h('button', { type: 'button', onclick: () => { const old = structuredClone(S); apply(p.settings); emit('redraw'); toast(t`已套用「${p.name}」`, { label: t`復原`, run: () => { apply(old); emit('redraw'); } }); } }, t`套用`),
      h('button', { type: 'button', onclick: async () => { if (await ask(t`覆蓋設定`, t`要用現在的設定蓋掉「${p.name}」嗎？`, t`覆蓋`)) put({ do: 'save', name: p.name, settings: S }); } }, t`覆蓋`),
      h('button', { type: 'button', class: 'danger', onclick: async () => { if (await ask(t`刪除設定`, t`要刪除「${p.name}」嗎？`, t`刪除`)) put({ do: 'remove', name: p.name }); } }, t`刪除`))),
    h('button', { type: 'button', onclick: async () => { const name = await askText(t`存成常用設定`, t`名稱`); if (name && (!D.presets.some(p => p.name === name) || await ask(t`覆蓋設定`, t`已經有「${name}」了，要用現在的設定蓋掉嗎？`, t`覆蓋`))) put({ do: 'save', name, settings: S }); } }, t`存下現在的設定`));
}

let typed = null;       // an address that is not saved yet, and the last answer: both survive a redraw
let answer = null;
on('lang', () => { answer = null; });
function connection(cleanup) {
  const c = D.connection;
  const state = h('p', { class: 'link-state' });
  const result = h('p', { class: 'link-answer', role: 'status' });
  const show = () => {
    if (answer && live.online !== answer.online && live.online === !!answer.bad) answer = null;     // the state has changed since and says the opposite
    state.classList.toggle('good', live.online);
    state.textContent = live.online ? t`已連上` : c.set ? t`沒有連上` : t`還沒設定位址`;
    result.hidden = !answer;
    result.className = 'link-answer' + (answer?.bad ? ' warn' : '');
    result.textContent = answer?.text || '';
  };
  cleanup(on('jobs', show));
  const buttons = [];
  let field = null;
  const say = (text, bad = false) => { answer = { text, bad, online: live.online }; };
  const work = async (button, run) => {
    const lock = yes => { buttons.forEach(b => { b.disabled = yes; }); if (field) field.readOnly = yes; };      // the answer belongs to the address that was sent
    lock(true);
    say(t`連線中…`); show();
    try { await run(); } catch (error) { say(error.message, true); }
    lock(false);
    emit('jobs');       // the page may have been drawn again meanwhile
  };
  const note = r => say(fromServer(r.text), !r.ok || r.missing);
  const test = h('button', { type: 'submit' }, t`測試`);
  buttons.push(test);
  const testing = body => e => { e.preventDefault(); work(test, async () => note(await api('/api/connection/test', { method: 'POST', body: body() }))); };
  if (!c.own) {
    show();
    return card(t`ComfyUI 連線`, '', state, h('form', { class: 'row', onsubmit: testing(() => ({})) }, test), result,
      h('p', { class: 'muted' }, t`位址只能在執行 Anima StoryBoard 的那台電腦上改（用 127.0.0.1 或 localhost 打開這一頁）。這樣外面的人不能把它連到別的地方。`));
  }
  field = h('input', { type: 'text', inputmode: 'url', spellcheck: false, autocomplete: 'off', placeholder: 'http://127.0.0.1:8188', 'aria-label': t`ComfyUI 位址`, value: typed ?? c.url,
    oninput: e => { typed = e.target.value; answer = null; show(); } });
  const keep = async (url, anyway) => {
    const r = await api('/api/connection', { method: 'POST', body: { url, anyway } });
    if (!r.saved) {
      note(r); show();
      if (await ask(t`還是要保存嗎？`, t`${fromServer(r.text)}保存的話，等那個 ComfyUI 啟動後會自動連上。`, t`還是保存`)) return keep(url, true);
      return;
    }
    typed = null;
    D.connection = r.connection;
    if (r.ok) say(t`已保存。${fromServer(r.text)}`, r.missing); else say(t`已保存。ComfyUI 啟動後會自動連上。`);
    emit('redraw');
  };
  const save = h('button', { type: 'button', onclick: () => work(save, () => keep(field.value, false)) }, t`保存`);
  buttons.push(save);
  show();
  return card(t`ComfyUI 連線`, '', state, h('form', { class: 'row', onsubmit: testing(() => ({ url: field.value })) }, field, test, save), result,
    h('p', { class: 'muted' }, t`填 ComfyUI 啟動後顯示的位址。圖庫的原圖由 ComfyUI 保管：換成另一台時，舊圖只看得到預覽，換回來就恢復。`));
}

let secret = '';        // a password that is being typed: it survives a redraw, but not leaving the page
let refused = null;     // why the last login failed
const forget = () => { secret = ''; refused = null; };
on('lang', () => { refused = null; });
window.addEventListener('hashchange', forget);
/** Only there when the 「LoRA 管理」 page of ComfyUI has a password. */
function manager() {
  if (!D.locked && !D.signed) return null;
  if (!D.connection.own) return D.manager === 'login' && card(t`LoRA 管理`, t`ComfyUI 的「LoRA 管理」設了密碼，只能在執行 Anima StoryBoard 的那台電腦上登入（用 127.0.0.1 或 localhost 打開這一頁）。`);
  const send = async (button, password) => {
    button.disabled = true;
    refused = null;
    try {
      Object.assign(D, await api('/api/manager', { method: 'POST', body: { password } }));
      secret = '';
      toast(!password ? t`已登出` : D.signed ? t`已登入` : t`「LoRA 管理」現在沒有密碼，不用登入`);
    } catch (error) { refused = { text: error.message, online: live.online }; }
    button.disabled = false;
    emit('redraw');
    if (refused) document.querySelector('.settings input[type=password]')?.select();
  };
  if (!D.locked) {
    return card(t`LoRA 管理`, t`ComfyUI 的「LoRA 管理」設了密碼，這裡已經登入。`, h('button', { type: 'button', onclick: e => send(e.target, '') }, t`登出`));
  }
  const field = h('input', { type: 'password', autocomplete: 'off', 'aria-label': t`「LoRA 管理」的密碼`, placeholder: t`「LoRA 管理」的密碼`, value: secret, oninput: e => { secret = e.target.value; } });
  const button = h('button', { type: 'submit' }, t`登入`);
  return card(t`LoRA 管理`, t`ComfyUI 的「LoRA 管理」設了密碼。在這裡登入，才讀得到預覽圖和觸發詞。密碼不會存下來；90 天後，或改了密碼之後，要再登入一次。`,
    h('form', { class: 'row', onsubmit: e => { e.preventDefault(); if (field.value && !button.disabled) send(button, field.value); } }, field, button),
    refused && refused.online === live.online && h('p', { class: 'link-answer warn', role: 'alert' }, refused.text));
}

export function page(cleanup) {
  const o = D.options;
  const noted = D.notes[S.model];
  const remember = async values => {
    try { D.notes = await api('/api/model-notes', { method: 'PUT', body: { model: S.model, values } }); toast(values ? t`記住了，下次選這個模型會自動套用` : t`已忘記`); emit('redraw'); } catch (error) { fail(error); }
  };
  return h('div', { class: 'sheet' }, h('div', { class: 'settings' },
    connection(cleanup), manager(), presets(),
    card(t`畫圖`, '',
      slider(t`步數`, S.steps, [1, 80, 1], v => set({ steps: Math.round(v) }), t`越多越細，也越慢`),
      slider('CFG', S.cfg, [0, 12, .1], v => set({ cfg: v }), t`多聽提示詞的話。太高顏色會過重`),
      h('div', { class: 'two' }, select(t`取樣器`, S.sampler, o.sampler || [], v => set({ sampler: v })), select(t`排程`, S.scheduler, o.scheduler || [], v => set({ scheduler: v })),
        select(t`解析度`, S.resolution, o.resolution || [], v => set({ resolution: v }), t`第一次畫圖的大小`), select(t`比例`, S.aspect, (o.aspect || []).map(a => [a, a === 'CUSTOM' ? t`16:9（原本的 CUSTOM）` : a]), v => set({ aspect: v }))),
      toggle(t`寬高對調`, S.swap, v => set({ swap: v })), toggle(t`比例跟著參考圖`, S.from_image, v => set({ from_image: v }))),
    card(t`精修與放大`, t`「生成」頁的品質按鈕會一起改這幾項。`,
      toggle(t`第 1 次：畫圖`, S.pass1, v => redraw({ pass1: v }), t`關掉就只處理參考圖`), toggle(t`第 2 次：精修`, S.pass2, v => set({ pass2: v })), toggle(t`第 3 次：再次精修`, S.pass3, v => set({ pass3: v })),
      slider(t`精修強度`, S.refine, [.05, 1, .05], v => set({ refine: v }), t`越大改越多`), slider(t`精修時放大`, S.refine_scale, [1, 2, .05], v => set({ refine_scale: v }), t`放大畫細節，再縮回原尺寸`),
      toggle(t`用模型放大 2 倍`, S.upmodel, v => redraw({ upmodel: v }), t`細線比較乾淨，預設用這個`), S.upmodel && select(t`放大模型`, S.upmodel_name, o.upmodel_name || [], v => set({ upmodel_name: v })),
      toggle(t`用 RTX 放大`, S.rtx, v => redraw({ rtx: v }), t`可以自己選倍率。和模型放大一起開會更大`), S.rtx && [slider(t`RTX 倍率`, S.rtx_scale, [1, 4, .05], v => set({ rtx_scale: v })), toggle(t`去雜訊`, S.rtx_denoise, v => set({ rtx_denoise: v }), t`細線會變淡`), toggle(t`去模糊`, S.rtx_deblur, v => set({ rtx_deblur: v }), t`線條旁邊可能出現白邊`)]),
    card(t`模型檔案`, t`只列出 Anima 能用的檔案。畫面壞掉時再檢查這裡。`,
      h('div', { class: 'field' }, h('span', {}, t`模型`), h('button', { type: 'button', class: 'pick', onclick: chooseModel }, h('span', {}, model(S.model)?.label || S.model))),
      h('div', { class: 'two' }, select(t`文字編碼器`, S.clip, o.clip || [], v => set({ clip: v })), select(t`編碼器類型`, S.clip_type, o.clip_type || [], v => set({ clip_type: v })), select('VAE', S.vae, o.vae || [], v => set({ vae: v }))),
      toggle(t`ComfyKitchen 加速`, S.attention, v => set({ attention: v })),
      h('div', { class: 'row wrap' }, h('button', { type: 'button', onclick: () => remember(Object.fromEntries(NOTE.map(k => [k, S[k]]))) }, noted ? t`更新這個模型記住的設定` : t`記住這個模型的步數、CFG 和檔案`), noted && h('button', { type: 'button', onclick: () => remember(null) }, t`忘記`))),
    card(t`存檔`, t`圖片裡會記錄當時的設定，可以直接拖進 ComfyUI。在圖庫帶入一張圖時，只帶「生成」頁的內容，這一頁不會被改。`,
      toggle(t`自動存到圖庫`, S.autosave, v => set({ autosave: v }), t`關掉的話，生成後自己按「存到圖庫」`),
      h('div', { class: 'two' }, select(t`格式`, S.format, o.format || [], v => set({ format: v })),
        h('label', { class: 'field' }, h('span', {}, t`檔名格式`), h('input', { type: 'text', value: S.prefix, onchange: e => set({ prefix: e.target.value.trim() || D.defaults.prefix }) }), h('small', {}, t`在 ComfyUI 的 output 裡面`))),
      slider(t`壓縮`, S.compression, [0, 100, 1], v => set({ compression: Math.round(v) }), t`0 畫質最好、檔案最大`), toggle(t`存的時候連中間圖一起存`, S.keep_steps, v => set({ keep_steps: v }))),
    card(t`LoRA 進階`, '', h('div', { class: 'two' }, select(t`類型`, S.lora_type, o.lora_type || [], v => set({ lora_type: v }), t`圖片模型用 Basic`)), toggle(t`LoRA 檔案快取`, S.lora_cache, v => set({ lora_cache: v }), t`同一個檔案只讀一次`)),
    card(t`其他`, t`版本 ${D.version}`,
      toggle(t`打字時列出標籤`, wanted(), want, t`在提示詞的框裡打中文或英文，會列出相符的標籤`),
      h('div', { class: 'row wrap' }, refreshButton(t`重新讀取模型和 LoRA`),
        h('button', { type: 'button', onclick: async () => {
          if (!await ask(t`還原預設值`, t`模型、步數、精修、LoRA 等設定會變回預設（${[model(D.start.model)?.label || D.start.model, ...D.start.loras.map(r => r.name)].join(t`＋`)}）。你寫的提示詞會留著，只補上缺少的畫質詞。LoRA 選單和常用設定不會動。`, t`還原`)) return;
          const old = structuredClone(S);
          apply({ ...D.start, ...startWords(), builder: old.builder }); emit('redraw'); toast(t`已還原`, { label: t`復原`, run: () => { apply(old); emit('redraw'); } });
        } }, t`還原預設值`)))));
}
