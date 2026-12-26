// Things that are set once and rarely touched.
import { h, toast, fail, ask, askText, slider, select, toggle } from './ui.js';
import { S, D, api, set, apply, emit, load, model, startWords } from './state.js';
import { chooseModel } from './generate.js';

const NOTE = ['steps', 'cfg', 'sampler', 'scheduler', 'clip', 'clip_type', 'vae'];
const card = (title, hint, ...body) => h('section', { class: 'group' }, h('h2', {}, title), hint && h('p', { class: 'muted' }, hint), body);
const redraw = changes => { set(changes); emit('redraw'); };

function presets() {
  const put = async change => { try { D.presets = await api('/api/presets', { method: 'POST', body: change }); emit('redraw'); } catch (error) { fail(error); } };
  return card('常用設定', '把現在的全部設定（模型、LoRA、比例、提示詞…）存起來，以後點一下就換回來。',
    D.presets.map(p => h('div', { class: 'row line' }, h('span', { class: 'grow' }, p.name),
      h('button', { type: 'button', onclick: () => { const old = structuredClone(S); apply(p.settings); emit('redraw'); toast(`已套用「${p.name}」`, { label: '復原', run: () => { apply(old); emit('redraw'); } }); } }, '套用'),
      h('button', { type: 'button', onclick: async () => { if (await ask('覆蓋設定', `要用現在的設定蓋掉「${p.name}」嗎？`, '覆蓋')) put({ do: 'save', name: p.name, settings: S }); } }, '覆蓋'),
      h('button', { type: 'button', class: 'danger', onclick: async () => { if (await ask('刪除設定', `要刪除「${p.name}」嗎？`, '刪除')) put({ do: 'remove', name: p.name }); } }, '刪除'))),
    h('button', { type: 'button', onclick: async () => { const name = await askText('存成常用設定', '名稱'); if (name && (!D.presets.some(p => p.name === name) || await ask('覆蓋設定', `已經有「${name}」了，要用現在的設定蓋掉嗎？`, '覆蓋'))) put({ do: 'save', name, settings: S }); } }, '存下現在的設定'));
}

export function page() {
  const o = D.options;
  const noted = D.notes[S.model];
  const remember = async values => {
    try { D.notes = await api('/api/model-notes', { method: 'PUT', body: { model: S.model, values } }); toast(values ? '記住了，下次選這個模型會自動套用' : '已忘記'); emit('redraw'); } catch (error) { fail(error); }
  };
  return h('div', { class: 'sheet' }, h('div', { class: 'settings' },
    presets(),
    card('畫圖', '',
      slider('步數', S.steps, [1, 80, 1], v => set({ steps: Math.round(v) }), '越多越細，也越慢'),
      slider('CFG', S.cfg, [0, 12, .1], v => set({ cfg: v }), '多聽提示詞的話。太高顏色會過重'),
      h('div', { class: 'two' }, select('取樣器', S.sampler, o.sampler || [], v => set({ sampler: v })), select('排程', S.scheduler, o.scheduler || [], v => set({ scheduler: v })),
        select('解析度', S.resolution, o.resolution || [], v => set({ resolution: v }), '第一次畫圖的大小'), select('比例', S.aspect, (o.aspect || []).map(a => [a, a === 'CUSTOM' ? '16:9（原本的 CUSTOM）' : a]), v => set({ aspect: v }))),
      toggle('寬高對調', S.swap, v => set({ swap: v })), toggle('比例跟著參考圖', S.from_image, v => set({ from_image: v }))),
    card('精修與放大', '「生成」頁的品質按鈕會一起改這幾項。',
      toggle('第 1 次：畫圖', S.pass1, v => redraw({ pass1: v }), '關掉就只處理參考圖'), toggle('第 2 次：精修', S.pass2, v => set({ pass2: v })), toggle('第 3 次：再次精修', S.pass3, v => set({ pass3: v })),
      slider('精修強度', S.refine, [.05, 1, .05], v => set({ refine: v }), '越大改越多'), slider('精修時放大', S.refine_scale, [1, 2, .05], v => set({ refine_scale: v }), '放大畫細節，再縮回原尺寸'),
      toggle('用模型放大 2 倍', S.upmodel, v => redraw({ upmodel: v })), S.upmodel && select('放大模型', S.upmodel_name, o.upmodel_name || [], v => set({ upmodel_name: v })),
      toggle('用 RTX 放大', S.rtx, v => redraw({ rtx: v })), S.rtx && [slider('RTX 倍率', S.rtx_scale, [1, 4, .05], v => set({ rtx_scale: v })), toggle('去雜訊', S.rtx_denoise, v => set({ rtx_denoise: v })), toggle('去模糊', S.rtx_deblur, v => set({ rtx_deblur: v }))]),
    card('模型檔案', '只列出 Anima 能用的檔案。畫面壞掉時再檢查這裡。',
      h('div', { class: 'field' }, h('span', {}, '模型'), h('button', { type: 'button', class: 'pick', onclick: chooseModel }, h('span', {}, model(S.model)?.label || S.model))),
      h('div', { class: 'two' }, select('文字編碼器', S.clip, o.clip || [], v => set({ clip: v })), select('編碼器類型', S.clip_type, o.clip_type || [], v => set({ clip_type: v })), select('VAE', S.vae, o.vae || [], v => set({ vae: v }))),
      toggle('ComfyKitchen 加速', S.attention, v => set({ attention: v })),
      h('div', { class: 'row wrap' }, h('button', { type: 'button', onclick: () => remember(Object.fromEntries(NOTE.map(k => [k, S[k]]))) }, noted ? '更新這個模型記住的設定' : '記住這個模型的步數、CFG 和檔案'), noted && h('button', { type: 'button', onclick: () => remember(null) }, '忘記'))),
    card('存檔', '圖片裡會包含完整設定，可以匯入圖庫，也可以直接拖進 ComfyUI。',
      toggle('自動存到圖庫', S.autosave, v => set({ autosave: v }), '關掉的話，生成後自己按「存到圖庫」'),
      h('div', { class: 'two' }, select('格式', S.format, o.format || [], v => set({ format: v })),
        h('label', { class: 'field' }, h('span', {}, '檔名格式'), h('input', { type: 'text', value: S.prefix, onchange: e => set({ prefix: e.target.value.trim() || D.defaults.prefix }) }), h('small', {}, '在 ComfyUI 的 output 裡面'))),
      slider('壓縮', S.compression, [0, 100, 1], v => set({ compression: Math.round(v) }), '0 畫質最好、檔案最大'), toggle('存的時候連中間圖一起存', S.keep_steps, v => set({ keep_steps: v }))),
    card('LoRA 進階', '', h('div', { class: 'two' }, select('類型', S.lora_type, o.lora_type || [], v => set({ lora_type: v }), '圖片模型用 Basic')), toggle('LoRA 檔案快取', S.lora_cache, v => set({ lora_cache: v }), '同一個檔案只讀一次')),
    card('其他', `版本 ${D.version}`,
      h('div', { class: 'row wrap' }, h('button', { type: 'button', onclick: async e => { const b = e.currentTarget; b.disabled = true; try { const n = await api('/api/refresh', { method: 'POST', body: {} }); await load(false); emit('redraw'); toast(`找到 ${n.models} 個模型、${n.loras} 個 LoRA`); } catch (error) { fail(error); b.disabled = false; } } }, '重新讀取模型和 LoRA'),
        h('button', { type: 'button', onclick: async () => {
          if (!await ask('還原預設值', `模型、步數、精修、LoRA 等設定會變回預設（${[model(D.start.model)?.label || D.start.model, ...D.start.loras.map(r => r.name)].join('＋')}）。你寫的提示詞會留著，只補上缺少的畫質詞。LoRA 選單和常用設定不會動。`, '還原')) return;
          const old = structuredClone(S);
          apply({ ...D.start, ...startWords(), builder: old.builder }); emit('redraw'); toast('已還原', { label: '復原', run: () => { apply(old); emit('redraw'); } });
        } }, '還原預設值')))));
}
