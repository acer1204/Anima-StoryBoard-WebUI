// Words in a prompt text: is one there, put it in, take it out, change it for another. Everything else in the text stays as the user wrote it.
const plain = word => word.replaceAll('\\', '').replaceAll('_', ' ').replace(/\s+/g, ' ').trim().replace(/(\w\w)\.$/, '$1').toLowerCase();
const LORA = /<(?:lora|lyco|hypernet):([^:>\n]*)[^>\n]*>/gi;

// All words of a text, without brackets and weights.
export function wordsIn(text) {
  const words = text.replaceAll('\\(', '\u0001').replaceAll('\\)', '\u0002').split(/[,，、\n()[\]{}|]|(?<=[a-z]{3}\.)\s+(?=[A-Z])/);
  return new Set(words.map(p => plain(p.replace(/(\S)\s*:\s*[\d.]+\s*$/, '$1').replaceAll('\u0001', '(').replaceAll('\u0002', ')'))).filter(Boolean));
}
export const form = plain;
export const has = (known, word) => known.has(plain(word));

const find = word => {
  const body = word.replace(/\.$/, '').replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/[ _]+/g, '[ _]+');
  return new RegExp(`(?<=(?:^|[,，、\\n([{|]|[A-Za-z]{3}\\.\\s)\\s*)(?<![\\\\])${body}(?=\\.?\\s*(?::\\s*[\\d.]+\\s*)?(?:$|[,，、\\n)\\]}|])|\\.\\s)`, 'i');
};

export function add(text, word) {
  const before = text.replace(/[\s,，]+$/, '');
  return (before ? before + ', ' : '') + word + ', ';
}

// Takes out what stands between two places, with the comma that belonged to it.
export function cut(text, { start, end }) {
  let before = text.slice(0, start);
  let after = text.slice(end);
  const comma = /^(?:\.?[ \t]*[,，、]|\.(?=\s|$))[ \t]*/.exec(after);
  if (comma) after = after.slice(comma[0].length);
  else if (/^\s*(?:$|\n|[)\]}])/.test(after)) before = before.replace(/[ \t]*[,，、][ \t]*$/, '');
  else after = after.trimStart();         // the next sentence
  if (/(^|\n)[ \t]*$/.test(before) && /^[ \t]*\n/.test(after)) after = after.replace(/^[ \t]*\n/, '');      // no empty line stays behind
  return before + after;
}

export function remove(text, word) {
  const pattern = find(word);
  for (let m = pattern.exec(text); m; m = pattern.exec(text)) {
    let start = m.index, end = start + m[0].length;
    for (;;) {        // (word), (word:1.2), ((word)): the brackets were only for this word
      const open = /[([{]\s*$/.exec(text.slice(0, start));
      const close = /^\.?\s*(?::\s*[\d.]+\s*)?[)\]}]/.exec(text.slice(end));
      if (!open || !close || text[open.index - 1] === '\\') break;
      start = open.index;
      end += close[0].length;
    }
    text = cut(text, { start, end });
  }
  return text;
}

export const swap = (text, from, to) => text.replace(find(from), () => to);

// ---- the text cut into its words
const PAIR = { ')': '(', ']': '[', '}': '{' };
function brackets(text) {           // where each bracket that is really closed ends
  const pairs = new Map(), waiting = [];
  for (let i = 0; i < text.length; i += 1) {
    if (text[i] === '\\') i += 1;
    else if ('([{'.includes(text[i])) waiting.push(i);
    else if (PAIR[text[i]]) {
      const at = waiting.findLastIndex(w => text[w] === PAIR[text[i]]);
      if (at >= 0) { pairs.set(waiting[at], i); waiting.length = at; }
    }
  }
  return { pairs, open: waiting.length > 0 };
}
export const open = text => brackets(text).open;

// The places of the words: between commas, but a bracket stays whole, and a sentence begins a new one. `line`: it stands on a new line.
export function parts(text) {
  const { pairs } = brackets(text);
  const out = [];
  let from = 0, line = false;
  const push = to => {
    let start = from, end = to;
    while (start < end && /\s/.test(text[start])) start += 1;
    while (end > start && /\s/.test(text[end - 1])) end -= 1;
    if (/\w\w\.$/.test(text.slice(start, end)) && text.slice(start, end).split(/\s+/).length < 6) end -= 1;       // "blush." is the word blush
    if (end > start && text.slice(start, end) !== '.') { out.push({ start, end, line }); line = false; }
  };
  for (let i = 0; i < text.length; i += 1) {
    if (text[i] === '\\') i += 1;
    else if (pairs.has(i)) i = pairs.get(i);
    else if (text[i] === '<') { const m = /^<(?:lora|lyco|hypernet):[^>\n]*>/i.exec(text.slice(i, i + 300)); if (m) i += m[0].length - 1; }
    else if (/[,，、\n]/.test(text[i])) { push(i); from = i + 1; if (text[i] === '\n') line = true; }
    else if (text[i] === '.' && /[a-z]{3}$/.test(text.slice(Math.max(0, i - 3), i)) && /^\s+[A-Z][^,，、\n.]*/.test(text.slice(i + 1)) && /^\s+[^,，、\n.]*/.exec(text.slice(i + 1))[0].trim().split(/\s+/).length > 3) { push(i + 1); from = i + 1; }
  }
  push(text.length);
  return out;
}

const shell = text => {         // (word:1.2) gives the word and its weight
  const { pairs } = brackets(text);
  if (pairs.get(0) !== text.length - 1) return null;
  const m = /^([\s\S]*?)(?::\s*(\d*\.?\d+)\s*)?$/.exec(text.slice(1, -1));
  return { text: m[1].trim(), weight: text[0] === '(' ? m[2] : undefined };
};
// The word itself, without the brackets around it.
export function inner(text) {
  for (let s = shell(text); s?.text; s = shell(text)) text = s.text;
  return text;
}

// Everything that somebody else's prompt is made of: single words with their weight, and the LoRAs named in it.
export function pieces(text) {
  const loras = [], seen = new Set(), words = [];
  text = text.replace(LORA, (_, name) => { if (name.trim()) loras.push(name.trim()); return ', '; })
    .replace(/@\[([^\]\n]*)\]/g, (_, all) => all.split('|').map(a => '@' + a.trim()).join(', ') + ', ')
    .replace(/(^|[\s,])(?:BREAK|AND)(?=$|[\s,])/g, '$1,');
  const walk = (t, weight) => {
    for (const p of parts(t)) {
      const word = t.slice(p.start, p.end);
      const s = shell(word);
      if (s?.text) walk(s.text, s.weight || weight);
      else if (/[^\s()[\]{}|:.]/.test(word) && !seen.has(plain(word))) { seen.add(plain(word)); words.push({ text: word, weight }); }
    }
  };
  walk(text);
  return { words, loras: [...new Set(loras)] };
}

// Text and what is written behind it.
export function glue(base, more) {
  if (!base.trim()) return more;
  if (/\n[ \t]*$/.test(base)) return base + more.trimStart();
  return base.trimEnd() + (/[,，、]\s*$/.test(base) ? ' ' : ', ') + more.trimStart();
}
