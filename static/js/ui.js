// Small helpers: building elements, dialogs, messages.
import { t } from './i18n.js';

const PATHS = {
  plus: 'M12 5v14M5 12h14', close: 'M6 6l12 12M18 6L6 18', down: 'M6 9l6 6 6-6', dice: 'M5 5h14v14H5zM9 9h.01M15 15h.01M12 12h.01M15 9h.01M9 15h.01',
  lock: 'M6 11h12v9H6zM8.500 11V8a3.500 3.500 0 017 0v3', image: 'M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4M15.500 9h.01', edit: 'M4 20l1-4L16 5l3 3L8 19z',
  save: 'M12 4v11M8 11l4 4 4-4M5 20h14', trash: 'M5 7h14M9 7V4h6v3M7 7l1 13h8l1-13', again: 'M5 12a7 7 0 107-7H7M10 2L7 5l3 3',
  spark: 'M12 3l2 6 6 2-6 2-2 6-2-6-6-2 6-2z', mark: 'M7 4h10v16l-5-4-5 4z', turn: 'M4 8h12l-3-3M20 16H8l3 3', search: 'M11 5a6 6 0 100 12 6 6 0 000-12zM20 20l-4.500-4.500',
};

export function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('class', 'icon');
  svg.setAttribute('aria-hidden', 'true');
  const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  path.setAttribute('d', PATHS[name]);
  svg.append(path);
  return svg;
}

export function h(tag, props, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith('on')) el.addEventListener(key.slice(2), value);
    else if (key === 'class') el.className = value;
    else if (key === 'data') Object.assign(el.dataset, value);
    else if (key in el && key !== 'list' && key !== 'form') el[key] = value;
    else el.setAttribute(key, value === true ? '' : value);
  }
  el.append(...real(children));
  return el;
}
const real = children => children.flat(3).filter(c => c !== null && c !== undefined && c !== false && c !== '');
export const fill = (el, ...children) => el.replaceChildren(...real(children));

export const $ = id => document.getElementById(id);

// Messages live inside the open dialog: only there are they on top and clickable.
function place(parent) {
  const box = $('toasts');
  if (box.parentNode !== parent) parent.append(box);
  if (!box.showPopover || !box.children.length) return;
  if (box.matches(':popover-open')) box.hidePopover();
  box.showPopover();
}

export function toast(text, action) {
  const el = h('div', { class: 'toast' }, h('span', {}, text));
  if (action) el.append(h('button', { type: 'button', class: 'link', onclick: () => { action.run(); el.remove(); } }, action.label));
  const box = $('toasts');
  box.append(el);
  place([...document.querySelectorAll('dialog[open]')].at(-1) || document.body);
  setTimeout(() => { el.remove(); if (!box.children.length && box.matches(':popover-open')) box.hidePopover(); }, action ? 9000 : 5000);
}

export const fail = error => toast(error.message || String(error));

export function dialog(title, content, { wide, onclose } = {}) {
  const box = h('dialog', { class: wide ? 'wide' : '' });
  let open = true;
  const finish = () => { if (!open) return; open = false; if (box.contains($('toasts'))) place(document.body); box.remove(); onclose?.(); };   // the close event can come late
  const close = () => { box.close(); finish(); };
  box.append(h('div', { class: 'dialog-head' }, h('h2', {}, title),
    h('button', { type: 'button', class: 'icon-button', 'aria-label': t`關閉`, onclick: close }, icon('close'))),
  h('div', { class: 'dialog-body' }, content));
  let down = false;
  box.addEventListener('mousedown', e => { down = e.target === box; });
  box.addEventListener('click', e => { if (e.target === box && down) close(); });
  box.addEventListener('close', finish);
  document.body.append(box);
  box.showModal();
  return { box, close };
}

export function ask(title, text, yes) {
  return new Promise(resolve => {
    let answer = false;
    const d = dialog(title, [h('p', {}, text), h('div', { class: 'row end' },
      h('button', { type: 'button', onclick: () => d.close() }, t`取消`),
      h('button', { type: 'button', class: 'primary', onclick: () => { answer = true; d.close(); } }, yes))], { onclose: () => resolve(answer) });
  });
}

export function askText(title, label, value = '') {
  return new Promise(resolve => {
    let answer = null;
    const input = h('input', { type: 'text', value, maxLength: 60 });
    const d = dialog(title, h('form', { onsubmit: e => { e.preventDefault(); answer = input.value.trim() || null; d.close(); } },
      h('label', { class: 'field' }, h('span', {}, label), input),
      h('div', { class: 'row end' }, h('button', { type: 'button', onclick: () => d.close() }, t`取消`), h('button', { class: 'primary' }, t`確定`))),
    { onclose: () => resolve(answer) });
    input.select();
  });
}

export const toggle = (label, checked, change, hint) => h('label', { class: 'toggle' },
  h('input', { type: 'checkbox', checked, onchange: e => change(e.target.checked) }), h('i', {}), h('span', {}, label, hint && h('small', {}, hint)));

export const select = (label, value, options, change, hint) => {
  const list = options.map(o => Array.isArray(o) ? o : [o, o]);
  if (!list.some(o => o[0] === value)) list.unshift([value, t`${value}（找不到）`]);
  return h('label', { class: 'field' }, h('span', {}, label),
    h('select', { onchange: e => change(e.target.value) }, list.map(([v, name]) => h('option', { value: v, selected: v === value }, name))), hint && h('small', {}, hint));
};

export function slider(label, value, [min, max, step], change, hint) {
  const show = v => String(Math.round(v * 100) / 100);
  const range = h('input', { type: 'range', min, max, step, 'aria-label': label, oninput: () => { box.value = range.value; change(Number(range.value)); } });
  const box = h('input', { type: 'number', step: 'any', class: 'num', 'aria-label': t`${label}數值`, value: show(value), onchange: () => {
    const v = Number(box.value);
    if (box.value === '' || !Number.isFinite(v)) { box.value = range.value; return; }
    range.value = v; change(v);
  } });
  range.value = value;
  return h('div', { class: 'slider' }, h('span', {}, label), range, box, hint && h('small', {}, hint));
}
