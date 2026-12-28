// Every text on the page goes through t`…` and has its English in en.js; nothing in en.js is left over.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';

const kept = new Map([['darkarts.lang', 'en']]);
globalThis.localStorage = { getItem: k => kept.get(k) ?? null, setItem: (k, v) => kept.set(k, v), removeItem: k => kept.delete(k) };
globalThis.document = { documentElement: {} };
const { t, title, chinese, fromServer, speak } = await import('../static/js/i18n.js');
const { default: EN } = await import('../static/js/en.js');
const WIDE = /[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]/;

// Reads the code from i on, up to the } that closes a ${ when it is `inside` one: which texts are marked with t, which are not.
const used = new Set(), bare = [];
function code(src, i, inside) {
  for (let depth = 0; i < src.length; i += 1) {
    if (src[i] === '`') i = text(src, i + 1, src[i - 1] === 't' && !/[\w$]/.test(src[i - 2]));
    else if (src[i] === "'") {
      const end = i + 1 + /^(?:[^'\\\n]|\\.)*/.exec(src.slice(i + 1))[0].length;
      if (WIDE.test(src.slice(i, end))) bare.push(src.slice(i, end));
      i = end;
    } else if (inside && src[i] === '{') depth += 1;
    else if (inside && src[i] === '}') { if (!depth) return i; depth -= 1; }
  }
  return i;
}
function text(src, i, marked) {
  let out = '';
  for (; src[i] !== '`'; i += 1) if (src.startsWith('${', i)) { i = code(src, i + 2, true); out += '{}'; } else { if (src[i] === '\\') i += 1; out += src[i]; }
  if (marked) used.add(out); else if (WIDE.test(out) && !/^\{\} [萬千]$/.test(out)) bare.push(out);
  return i;
}
for (const file of readdirSync('static/js').filter(f => !['en.js', 'i18n.js', 'words-text.js'].includes(f)))
  code(readFileSync(`static/js/${file}`, 'utf8').replace(/^\s*\/\/.*$|\s\/\/ .*$/gm, ''), 0);

test('every text of the page has its English', () => {
  assert.deepEqual(bare, []);
  assert.deepEqual([...used].filter(k => !EN.page[k]), []);
  assert.deepEqual(Object.keys(EN.page).filter(k => !used.has(k)), []);
});
test('the English texts use the values that are there and hold no Chinese', () => {
  for (const [k, text] of [...Object.entries(EN.page), ...Object.entries(EN.server), ...Object.entries(EN.names)]) {
    const there = k.split('{}').length - 1;
    const wanted = new Set([...text.matchAll(/\{(\d)/g)].map(m => Number(m[1])));
    assert.deepEqual([...wanted].sort(), Array.from({ length: there }, (_, i) => i + 1), k);
    assert.ok(!WIDE.test(text), text);
  }
});
test('values, plurals and sentences of the server', () => {
  assert.equal(t`已匯入 ${3} 張`, 'Imported 3');
  assert.equal(t`勾了 ${1} 個 LoRA`, '1 LoRA selected');
  assert.equal(t`勾了 ${2} 個 LoRA`, '2 LoRAs selected');
  assert.equal(fromServer('找不到取樣器「（空白）」。請到「設定」重新選一個。'), 'The sampler “(empty)” could not be found. Please choose another one on the Settings page.');
  assert.equal(fromServer('「火影 $& 的強度」要在 -5 到 5 之間。'), '“火影 $& strength” must be between -5 and 5.');
  assert.equal(fromServer('連得到：ComfyUI 0.49.0，NVIDIA GeForce RTX 3090。需要的節點包都有。'), 'Connected: ComfyUI 0.49.0, NVIDIA GeForce RTX 3090. All needed node packs are there.');
  assert.equal(fromServer('ComfyUI 不接受這次的設定：KSampler：Value not in list；VAELoader：missing'), 'ComfyUI did not accept these settings: KSampler: Value not in list; VAELoader: missing');
  assert.equal(fromServer('一句沒有翻譯的話'), '一句沒有翻譯的話');
  assert.deepEqual([title('頭髮'), title('我的分類'), chinese('微笑'), fromServer('')], ['Hair', '我的分類', '', '']);
  speak('zh');
  assert.deepEqual([t`已匯入 ${3} 張`, title('頭髮'), chinese('微笑'), fromServer('排隊中'), kept.get('darkarts.lang')], ['已匯入 3 張', '頭髮', '微笑', '排隊中', 'zh']);
});
test('who used the page before keeps Chinese; a new browser gets its own language', async () => {
  const own = Object.getOwnPropertyDescriptor(globalThis, 'navigator');
  let n = 0;
  const first = async (languages, before) => {
    kept.clear();
    if (before) kept.set('darkarts.settings', '{}');
    Object.defineProperty(globalThis, 'navigator', { configurable: true, value: { languages } });
    return (await import(`../static/js/i18n.js?${n += 1}`)).lang();
  };
  assert.deepEqual([await first(['en-US']), await first(['en-US', 'zh-TW']), await first(['en-US'], true), kept.get('darkarts.lang')], ['en', 'zh', 'zh', 'zh']);
  if (own) Object.defineProperty(globalThis, 'navigator', own);
});
