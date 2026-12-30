import { t, lang, speak, fromServer } from './i18n.js';
import { h, $, toast } from './ui.js';
import { D, live, load, on, emit, flush } from './state.js';
import * as generate from './generate.js';
import * as picker from './picker.js';
import * as lora from './lora.js';
import * as gallery from './gallery.js';
import * as reference from './reference.js';
import * as settings from './settings.js';
import './complete.js';

const PAGES = { generate: [() => t`生成`, generate], words: [() => t`選詞`, picker], lora: [() => 'LoRA', lora], gallery: [() => t`圖庫`, gallery], reference: [() => t`參考`, reference], settings: [() => t`設定`, settings] };
let cleanups = [];
let current = '';

function draw() {
  const name = PAGES[location.hash.slice(1)] ? location.hash.slice(1) : 'generate';
  const same = name === current;
  const area = () => $('page').querySelector('.scroll, .sheet');      // the part of the page that scrolls
  const old = area();
  const place = [old?.scrollTop || 0, window.scrollY];
  cleanups.forEach(fn => fn());
  cleanups = [];
  current = name;
  $('tabs').replaceChildren(...Object.entries(PAGES).map(([id, [title]]) => h('a', { href: '#' + id, 'aria-current': id === name ? 'page' : undefined }, title())));
  $('tabs').setAttribute('aria-label', t`頁面`);
  $('page').replaceChildren(PAGES[name][1].page(fn => cleanups.push(fn)));
  const now = area();
  const top = same && old?.dataset.view === now?.dataset.view ? place : [0, 0];     // another tab of the page starts at the top
  if (now) now.scrollTop = top[0];
  window.scrollTo(0, top[1]);
}

let dead = false;       // the program itself does not answer
function status() {
  $('status').textContent = live.online ? '' : dead ? t`程式沒有連上` : t`ComfyUI 沒有連上`;
  $('notice').hidden = !D.problem;
  $('notice').textContent = fromServer(D.problem) || '';
}

const typing = () => document.activeElement?.matches('textarea,input');
const busy = () => typing() || document.querySelector('dialog');
let owed = false;       // a redraw that would have disturbed the user is made up for later
const redraw = () => { if (busy()) owed = true; else { owed = false; emit('redraw'); } };
const news = () => { if (!['gallery', 'words', 'reference'].includes(current)) redraw(); };     // these show nothing of the lists, and would lose their place
addEventListener('focusout', () => setTimeout(() => { if (owed) redraw(); }, 150));
on('refreshed', () => { if (typing() && !document.querySelector('dialog')) redraw(); else emit('redraw'); });      // an open window shows the new list at once
async function reload(then = redraw) { try { await load(false); status(); then(); } catch { /* the next connection tries again */ } }
function connect() {
  const ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`);
  ws.binaryType = 'blob';
  ws.onmessage = async event => {
    if (typeof event.data !== 'string') {
      const old = live.preview;
      live.preview = URL.createObjectURL(event.data);
      emit('jobs');
      if (old) setTimeout(() => URL.revokeObjectURL(old), 1000);
      return;
    }
    const m = JSON.parse(event.data);
    if (m.type === 'hello') {
      live.online = m.online;
      live.jobs = new Map(m.jobs.map(j => [j.id, j]));
      live.recent = m.recent;
      live.last = m.recent[0] || null;
      emit('recent');
      if (dead) reload();
      dead = false;
    } else if (m.type === 'online') live.online = m.online;
    else if (m.type === 'reload') reload(news);
    else if (m.type === 'lists') { const { type, ...lists } = m; Object.assign(D, lists); news(); }
    else if (m.type === 'changed') gallery.changed(m.job);
    else if (m.type === 'gone') gallery.gone(m.id);
    else if (m.type === 'cleared') gallery.cleared(m);
    else if (m.type === 'job') {
      if (m.job.status === 'running' && live.jobs.get(m.job.id)?.status !== 'running') live.preview = null;
      live.jobs.set(m.job.id, m.job);
    } else if (m.type === 'finished') {
      live.jobs.delete(m.job.id);
      if (m.job.status === 'done') {
        live.recent = [m.job, ...live.recent.filter(r => r.id !== m.job.id)].slice(0, 30);
        live.last = m.job;
        emit('done', m.job);
      } else if (m.job.status === 'error') toast(t`沒有成功：${fromServer(m.job.error)}`);
    }
    status();
    emit('jobs');
  };
  ws.onclose = () => { dead = true; live.online = false; status(); emit('jobs'); setTimeout(connect, 3000); };
}

const other = $('lang');        // names the language it changes to
const name = () => { other.textContent = lang() === 'zh' ? 'English' : '\u4e2d\u6587'; other.lang = lang() === 'zh' ? 'en' : 'zh-Hant'; };
other.addEventListener('click', () => { speak(lang() === 'zh' ? 'en' : 'zh'); name(); emit('lang'); emit('redraw'); status(); });
name();

window.addEventListener('hashchange', draw);
window.addEventListener('pagehide', flush);
window.addEventListener('keydown', e => { if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && current === 'generate' && !document.querySelector('dialog')) document.querySelector('.panel')?.requestSubmit(); });
on('redraw', draw);
load(true).then(undo => { draw(); status(); connect(); if (undo) toast(t`已換成新的預設：模型、LoRA 和畫質詞`, { label: t`復原`, run: undo }); }).catch(error => { $('page').replaceChildren(h('p', { class: 'empty' }, error.message)); });
