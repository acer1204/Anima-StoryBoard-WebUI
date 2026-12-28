import { h, $, toast } from './ui.js';
import { D, live, load, on, emit, flush } from './state.js';
import * as generate from './generate.js';
import * as picker from './picker.js';
import * as lora from './lora.js';
import * as gallery from './gallery.js';
import * as reference from './reference.js';
import * as settings from './settings.js';
import './complete.js';

const PAGES = { generate: ['生成', generate], words: ['選詞', picker], lora: ['LoRA', lora], gallery: ['圖庫', gallery], reference: ['參考', reference], settings: ['設定', settings] };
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
  $('tabs').replaceChildren(...Object.entries(PAGES).map(([id, [title]]) => h('a', { href: '#' + id, 'aria-current': id === name ? 'page' : undefined }, title)));
  $('page').replaceChildren(PAGES[name][1].page(fn => cleanups.push(fn)));
  const now = area();
  const top = same && old?.dataset.view === now?.dataset.view ? place : [0, 0];     // another tab of the page starts at the top
  if (now) now.scrollTop = top[0];
  window.scrollTo(0, top[1]);
}

function status() {
  $('status').textContent = live.online ? '' : 'ComfyUI 沒有連上';
  $('notice').hidden = !D.problem;
  $('notice').textContent = D.problem || '';
}

const busy = () => document.activeElement?.matches('textarea,input') || document.querySelector('dialog');
let owed = false;       // a redraw that would have disturbed the user is made up for later
const redraw = () => { if (busy()) owed = true; else { owed = false; emit('redraw'); } };
const news = () => { if (!['gallery', 'words', 'reference'].includes(current)) redraw(); };     // these show nothing of the lists, and would lose their place
addEventListener('focusout', () => setTimeout(() => { if (owed) redraw(); }, 150));
async function reload(then = redraw) { try { await load(false); status(); then(); } catch { /* the next connection tries again */ } }
let dead = false;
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
      } else if (m.job.status === 'error') toast(`沒有成功：${m.job.error}`);
    }
    status();
    emit('jobs');
  };
  ws.onclose = () => { dead = true; live.online = false; status(); $('status').textContent = '程式沒有連上'; emit('jobs'); setTimeout(connect, 3000); };
}

window.addEventListener('hashchange', draw);
window.addEventListener('pagehide', flush);
window.addEventListener('keydown', e => { if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && current === 'generate' && !document.querySelector('dialog')) document.querySelector('.panel')?.requestSubmit(); });
on('redraw', draw);
load(true).then(undo => { draw(); status(); connect(); if (undo) toast('已換成新的預設：模型、LoRA 和畫質詞', { label: '復原', run: undo }); }).catch(error => { $('page').replaceChildren(h('p', { class: 'empty' }, error.message)); });
