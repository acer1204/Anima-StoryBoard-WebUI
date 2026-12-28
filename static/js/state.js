// The page's data: settings (kept in this browser) and what the server knows.
import { t, fromServer } from './i18n.js';

export const S = {};
export const D = { options: {}, models: [], loras: [], menu: { groups: [], items: [] }, sets: [], presets: [], notes: {}, defaults: {}, start: {} };   // defaults: the author's values, start: what the page begins with
export const live = { jobs: new Map(), online: false, last: null, preview: null, recent: [] };

const KEY = 'darkarts.settings';
const SHARP = 'darkarts.sharp';      // the way of enlarging was changed once to the one of v1.09.02
const STARTED = 'darkarts.start';      // this browser has been given the page's own defaults once
const listeners = new Map();
export const on = (name, fn) => { if (!listeners.has(name)) listeners.set(name, new Set()); listeners.get(name).add(fn); return () => listeners.get(name).delete(fn); };
export const emit = (name, value) => [...listeners.get(name) || []].forEach(fn => fn(value));

export async function api(path, { method = 'GET', body, raw } = {}) {
  let response;
  try {
    response = await fetch(path, { method, cache: 'no-store', headers: body !== undefined ? { 'Content-Type': 'application/json' } : {},
      body: raw ?? (body !== undefined ? JSON.stringify(body) : undefined) });
  } catch { throw new Error(t`連不到 Anima StoryBoard 的程式，請確認黑色視窗還開著。`); }
  const text = await response.text();
  let data;
  try { data = JSON.parse(text); } catch { data = {}; }
  if (!response.ok) throw new Error(fromServer(data.error) || t`伺服器回應 ${response.status}`);
  return data;
}

let timer;
let dirty = false;      // nothing is written before the first change, so a slow start can never wipe old settings
export function save() {
  dirty = true;
  clearTimeout(timer);
  timer = setTimeout(flush, 200);
  emit('settings');
}
export function flush() { clearTimeout(timer); if (!dirty) return; dirty = false; try { localStorage.setItem(KEY, JSON.stringify(S)); } catch { /* private window */ } }
export const set = changes => { Object.assign(S, changes); save(); };

export function apply(settings, first = false) {
  const known = Object.fromEntries(Object.entries(settings).filter(([k]) => k in D.defaults));
  const autosave = S.autosave ?? D.defaults.autosave;     // how pictures are kept is the user's habit, not part of a picture
  for (const key of Object.keys(S)) delete S[key];
  Object.assign(S, structuredClone(D.defaults), structuredClone(known), first ? {} : { autosave });
  if (!first) noteSet(null);
  S.builder = { ...structuredClone(D.defaults.builder), ...S.builder };
  find();
  save();
}

// What a picture brings along: only what the page 生成 shows. Everything on the page 設定 is the user's own and stays.
const OF_PICTURE = ['model', 'prompt', 'negative', 'loras', 'aspect', 'swap', 'image', 'image_size', 'i2i', 'i2i_strength', 'from_image', 'pass1', 'builder', 'seed'];
const UNKNOWN = ['model', 'aspect', 'swap', 'i2i_strength'];      // another program's picture only has words and perhaps a seed
const DRAWING = ['steps', 'cfg', 'sampler', 'scheduler', 'resolution', 'pass2', 'pass3', 'refine', 'refine_scale', 'upmodel', 'rtx', 'clip', 'vae'];
export function applyPicture(job, seed_mode) {
  const s = job.settings;
  const text = job.origin === 'text';
  const taken = Object.fromEntries(OF_PICTURE.filter(k => k in s && !(text && UNKNOWN.includes(k))).map(k => [k, s[k]]));
  if (text && !Number(s.seed)) { delete taken.seed; seed_mode = 'random'; }
  apply({ ...S, ...taken, seed_mode, builder: { ...s.builder, fresh: false } });
  return { other: !text && DRAWING.some(k => k in s && s[k] !== S[k]) };       // other: the same seed will not give quite the same picture
}

// A file that was moved to another folder is found again by its name.
const tail = name => name.split(/[\\/]/).pop().toLowerCase();
const moved = (name, files) => files.includes(name) ? name : files.find(f => tail(f) === tail(name)) || name;
function find() {
  const files = D.loras.map(l => l.name);
  for (const row of S.loras) row.lora = moved(row.lora, files);
  for (const key of ['model', 'clip', 'vae', 'upmodel_name']) S[key] = moved(S[key], D.options[key] || []);
}

export async function load(first) {
  const data = await api('/api/init');
  const { jobs, recent, online, ...lists } = data;
  Object.assign(D, lists);
  if (!first) {      // later on, jobs and pictures come over the websocket only: this answer may be older
    late();
    find();
    return;
  }
  live.online = online;
  live.jobs = new Map(jobs.map(j => [j.id, j]));
  live.recent = recent;
  live.last = recent[0] || null;
  const old = stored();
  if (old.clip_type === 'krea2') for (const k of ['model', 'clip', 'clip_type', 'vae', 'steps', 'cfg', 'sampler', 'scheduler']) delete old[k];   // up to v1.01.00 Krea 2 could be chosen
  const fresh = !Object.keys(old).length;
  apply(fresh ? D.start : old, true);
  dirty = false;
  if (fresh && !D.models.length) blind(D.start);
  late();
  let given = true;
  try { given = !!localStorage.getItem(STARTED); localStorage.setItem(STARTED, '1'); } catch { /* private window */ }
  const back = !fresh && !given ? takeLook() : undefined;
  sharpen(fresh);
  return back;
}
// The first visit may be before ComfyUI can say what is installed. The start values are noted then, also for the next visit,
// and are checked as soon as the lists are there. What the user has changed or taken out meanwhile stays as it is.
const BLIND = 'darkarts.unchecked';
let noted = null;
function blind(value) {
  if (value !== undefined) { noted = value && structuredClone(value); try { value ? localStorage.setItem(BLIND, JSON.stringify(value)) : localStorage.removeItem(BLIND); } catch { /* private window */ } }
  if (!noted) try { noted = JSON.parse(localStorage.getItem(BLIND)); } catch { /* private window */ }
  return noted;
}
const OF_MODEL = ['clip', 'clip_type', 'vae', 'steps', 'cfg', 'sampler', 'scheduler'];
function late() {
  const old = D.models.length ? blind() : null;
  if (!old) return;
  const begun = dirty || Object.keys(stored()).length > 0;
  const same = (key, a = S[key], b = old[key]) => typeof a === 'string' && ['model', 'clip', 'vae', 'upmodel_name'].includes(key) ? tail(a) === tail(b) : JSON.stringify(a) === JSON.stringify(b);
  const names = rows => rows.map(r => [tail(r.lora), r.weight]);
  const known = r => D.loras.some(l => tail(l.name) === tail(r.lora));
  const model = same('model');
  const changes = Object.fromEntries(Object.keys(D.start).filter(k => k !== 'loras' && k !== 'model' && k in old && same(k) && (model || !OF_MODEL.includes(k))).map(k => [k, D.start[k]]));
  if (model) changes.model = D.start.model;
  changes.loras = same('loras', names(S.loras), names(old.loras)) ? D.start.loras : S.loras.filter(r => known(r) || !old.loras.some(o => tail(o.lora) === tail(r.lora)));
  Object.assign(S, structuredClone(changes));
  blind(null);
  if (begun) save();
}
// Settings from before v1.09.02 enlarge with RTX, as that was the start value. They get the new one once; later choices stay.
function sharpen(fresh) {
  try { if (localStorage.getItem(SHARP)) return; } catch { return; }
  if (!D.start.upmodel) return;      // ComfyUI may only be away for now
  try { localStorage.setItem(SHARP, '1'); } catch { return; }
  if (fresh || !S.rtx || S.upmodel || S.rtx_scale !== 2) return;
  Object.assign(S, enlarge(), { rtx_denoise: false, rtx_deblur: false });
  save();
}
const tags = text => text.split(',').map(t => t.trim()).filter(Boolean);
const missingTags = (text, wanted) => { const have = new Set(tags(text).map(t => t.toLowerCase())); return tags(wanted).filter(t => !have.has(t.toLowerCase())); };
// The words of the start settings are added to the user's own text; nothing of it is lost and nothing is added twice.
export function startWords() {
  const { prompt, negative } = D.start;
  return { prompt: S.prompt.trim() ? [...missingTags(S.prompt, prompt), S.prompt].join(', ') : prompt,
    negative: S.negative.trim() ? [S.negative.trim().replace(/,+$/, ''), ...missingTags(S.negative, negative)].join(', ') : negative };
}
// Model, LoRA and words of the start settings for what is on the page now. Returns the way back, or nothing if it was like that already.
function takeLook() {
  const before = structuredClone(S);
  for (const k of ['model', 'clip', 'clip_type', 'vae', 'steps', 'cfg', 'sampler', 'scheduler']) S[k] = D.start[k];
  S.loras.push(...structuredClone(D.start.loras).filter(r => !S.loras.some(have => have.lora === r.lora)));
  Object.assign(S, startWords());
  if (JSON.stringify(S) === JSON.stringify(before)) return;
  save();
  return () => { apply(before, true); emit('redraw'); };
}
function stored() { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; } }
// Another tab changed the settings: show the same here, so the older tab cannot overwrite the newer one.
window.addEventListener('storage', e => {
  if (e.key !== KEY || !e.newValue || !D.defaults.model) return;
  clearTimeout(timer);
  apply(stored(), true);
  clearTimeout(timer);
  dirty = false;
  emit('redraw');
});

export const model = name => D.models.find(m => m.name === name);
export const lora = name => D.loras.find(l => l.name === name) || D.loras.find(l => tail(l.name) === tail(name));

// ---- picture size: the same calculation as the workflow's node (32-pixel steps)
export const RATIOS = { '1:1 - Square': [1, 1], '2:3 - Classic': [2, 3], '3:4 - Photo': [3, 4], '5:8 - Tall': [5, 8], '9:16 - Social': [9, 16], '9:21 - Cinema': [9, 21], CUSTOM: [16, 9] };
const NAMED = { '144p': .0352, '240p': .0977, '360p': .22, '480p': .391, '540p': .494, '576p': .396, '720p': .879, '900p': 1.373, '1024p': 1, '1080p': 1.978, '1152p': 2.25, '1440p': 3.516, '2160p': 7.91, '2K': 3.906, '4K': 7.91 };
const even = v => { const f = Math.floor(v); return v - f === .5 ? f + f % 2 : Math.round(v); };
export function size(s = S) {
  let [w, h] = RATIOS[s.aspect] || [1, 1];
  if (s.from_image && s.image) { if (!s.image_size) return null; [w, h] = s.image_size; } else if (s.swap) [w, h] = [h, w];
  const pixels = (NAMED[s.resolution] ?? parseFloat(s.resolution)) * 1048576;
  const one = v => Math.max(32, even(v / 32) * 32);
  return [one(Math.sqrt(pixels * w / h)), one(Math.sqrt(pixels * h / w))];
}
export function finalSize(s = S) {
  const base = size(s);
  const factor = (s.upmodel ? 2 : 1) * (s.rtx ? s.rtx_scale : 1);
  return base && base.map(v => Math.round(v * factor));
}

// How a picture is made bigger at the end: with the picture model, or with RTX where that file is missing.
const RTX = { rtx: true, rtx_denoise: false, rtx_deblur: false };
const enlarge = () => D.start?.upmodel ? { upmodel: true, rtx: false } : { upmodel: false, ...RTX };
export const QUALITY = [
  { id: 'draft', get name() { return t`草稿`; }, get hint() { return t`最快，先看構圖`; }, set: { pass1: true, pass2: false, pass3: false, upmodel: false, rtx: false } },
  { id: 'normal', get name() { return t`標準`; }, get hint() { return t`平常用這個`; }, get set() { return { pass1: true, pass2: true, pass3: false, ...enlarge() }; } },
  { id: 'fine', get name() { return t`精細`; }, get hint() { return t`多精修一次`; }, get set() { return { pass1: true, pass2: true, pass3: true, ...enlarge() }; } },
  { id: 'huge', get name() { return t`超大`; }, get hint() { return t`精細再放大 2 倍`; }, set: { pass1: true, pass2: true, pass3: true, upmodel: true, ...RTX } },
];
export const quality = () => QUALITY.find(q => Object.entries(q.set).every(([k, v]) => k === 'pass1' || S[k] === v))?.id || 'custom';

export const picked = () => Object.values(S.builder.state).filter(i => i.enabled).length;

// ---- LoRA list of the current picture
export function addLora(item) {
  if (S.loras.some(r => r.lora === item.lora)) return false;
  S.loras.push({ lora: item.lora, name: item.name, on: true, weight: item.weight ?? 1, trigger: item.trigger ?? '', use_trigger: true, passes: [...(item.passes || [true, true, true])] });
  save();
  return true;
}
// ---- the user's menus: LoRAs and prompt that are used together
const SET = 'darkarts.set';     // what the menu in use has added, so that it can be taken out again
const noteSet = value => { try { value ? localStorage.setItem(SET, JSON.stringify(value)) : localStorage.removeItem(SET); } catch { /* private window */ } };
export function usedSet() {
  let used = null;
  try { used = JSON.parse(localStorage.getItem(SET)); } catch { /* private window */ }
  return used && (used.rows.some(r => S.loras.some(l => l.lora === r.lora)) || (used.text && S.prompt.includes(used.text))) ? used : null;
}
export function dropSet() {
  const used = usedSet();
  if (used) {
    for (const { lora: name, old } of used.rows) S.loras = old ? S.loras.map(l => l.lora === name ? old : l) : S.loras.filter(l => l.lora !== name);
    if (used.text && S.prompt.includes(used.text)) {
      const [before, ...after] = S.prompt.split(used.text);
      const rest = after.join(used.text).replace(/^[\s,]+/, '');
      S.prompt = before.trim() ? before.replace(/[\s,]+$/, '') + ', ' + rest : rest;
    }
  }
  noteSet(null);
  save();
}
// Takes out the menu used before and puts this one in; what the user added stays.
export function useSet(set) {
  const before = structuredClone(S);
  const last = usedSet();
  dropSet();
  const rows = [];
  const missing = [];
  for (const item of set.loras) {
    const file = lora(item.lora);
    if (!file) { missing.push(item.name); continue; }
    const row = { ...structuredClone(item), lora: file.name, on: true, use_trigger: true };
    const at = S.loras.findIndex(l => l.lora === file.name);
    rows.push({ lora: file.name, old: at < 0 ? null : S.loras[at] });
    if (at < 0) S.loras.push(row); else S.loras[at] = row;
  }
  let text = S.prompt.includes(set.prompt) ? '' : set.prompt;
  if (text && !/[()[\]{}\n]/.test(text)) text = missingTags(S.prompt, text).join(', ');     // no word twice
  if (text) S.prompt = (S.prompt.trim() ? S.prompt.replace(/[\s,]+$/, '') + ', ' : '') + text + ', ';
  noteSet({ id: set.id, rows, text });
  save();
  return { missing, undo: () => { apply(before, true); noteSet(last); emit('redraw'); } };
}
// Takes out every LoRA; gives back what puts them in again, next to any added since.
export function clearLoras() {
  const old = S.loras;
  const used = usedSet();
  S.loras = [];
  noteSet(null);
  save();
  return () => {
    S.loras = [...old, ...S.loras.filter(r => !old.some(o => o.lora === r.lora))];
    if (used && !usedSet()) noteSet(used);
    save();
  };
}
export const dropLora = name => { S.loras = S.loras.filter(r => r.lora !== name); save(); };
export const fromFile = l => ({ lora: l.name, name: l.title, weight: 1, trigger: l.words[0] || '', passes: [true, true, true] });

// ---- a model brings the settings that were remembered for it
export function useModel(name) {
  const keys = ['model', 'clip', 'clip_type', 'vae', 'steps', 'cfg', 'sampler', 'scheduler'];
  const before = structuredClone(Object.fromEntries(keys.map(k => [k, S[k]])));
  const changes = { model: name };
  let text = t`已換成 ${model(name)?.label || name}`;
  if (D.notes[name]) {
    Object.assign(changes, D.notes[name]);
    text += t`，並套用這個模型記住的設定（${changes.steps} 步、CFG ${changes.cfg}）`;
  } else if (name === D.defaults.model || D.notes[before.model]) {   // the other model's own values do not stay behind
    for (const k of keys.slice(1)) changes[k] = D.defaults[k];
    text += t`，步數和 CFG 用作者預設（${changes.steps} 步、CFG ${changes.cfg}）`;
  }
  set(changes);
  return { text, undo: () => { set(before); emit('redraw'); } };
}
