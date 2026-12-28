// The page in Chinese or English. The Chinese text in the code is the key, `en.js` has the English for it.
// In the English texts {1} is the first value, {1|picture|pictures} the word that fits this number.
import EN from './en.js';

const KEY = 'darkarts.lang';
const HAN = /[\u4e00-\u9fff]/;
let now = begin();
document.documentElement.lang = now === 'en' ? 'en' : 'zh-Hant';

function begin() {
  const own = (globalThis.navigator?.languages || []).some(l => /^zh/i.test(l)) ? 'zh' : 'en';
  try {
    const kept = localStorage.getItem(KEY);
    if (kept === 'zh' || kept === 'en') return kept;
    const known = localStorage.getItem('darkarts.settings') || localStorage.getItem('darkarts.start');      // used before there was English: nothing changes by itself
    localStorage.setItem(KEY, known ? 'zh' : own);
    return known ? 'zh' : own;
  } catch { return own; }        // private window
}
export const lang = () => now;
export function speak(value) {
  now = value;
  try { localStorage.setItem(KEY, value); } catch { /* private window */ }
  document.documentElement.lang = value === 'en' ? 'en' : 'zh-Hant';
}

const fit = (text, values) => text.replace(/\{(\d)(?:\|([^|}]*)\|([^}]*))?\}/g, (_, n, one, many) => one === undefined ? values[n - 1] : Number(values[n - 1]) === 1 ? one : many);

// t`已存 ${n} 張`
export function t(parts, ...values) {
  const english = now === 'en' && EN.page[parts.join('{}')];
  return english ? fit(english, values) : parts.map((p, i) => p + (i < values.length ? values[i] : '')).join('');
}

// Sentences of the server. It always sends Chinese: one message goes to every open page.
let patterns;
export function fromServer(text) {
  if (now !== 'en' || !text) return text;
  if (EN.server[text]) return EN.server[text];
  patterns ||= Object.keys(EN.server).filter(k => k.includes('{}')).sort((a, b) => b.length - a.length)
    .map(k => [new RegExp(`^${k.split('{}').map(p => p.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('([\\s\\S]*?)')}$`), EN.server[k]]);
  for (const [pattern, english] of patterns) {
    const found = pattern.exec(text);
    if (found) return fit(english, found.slice(1).map(fromServer));
  }
  return HAN.test(text) ? text : text.replace(/[，、]/g, ', ').replaceAll('；', '; ').replaceAll('：', ': ');
}

// Categories, and the Chinese name of a tag: in English the tag itself says it.
export const title = name => now === 'en' && EN.names[name] || name;
export const chinese = name => now === 'en' ? '' : name;
