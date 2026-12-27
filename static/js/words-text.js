// Words in a prompt text: is one there, put it in, take it out, change it for another. Everything else in the text stays as the user wrote it.
const plain = word => word.replaceAll('\\', '').replaceAll('_', ' ').replace(/\s+/g, ' ').trim().toLowerCase();

// All words of a text, without brackets and weights.
export function wordsIn(text) {
  const parts = text.replaceAll('\\(', '\u0001').replaceAll('\\)', '\u0002').split(/[,，、\n()[\]{}|]/);
  return new Set(parts.map(p => plain(p.replace(/(\S)\s*:\s*[\d.]+\s*$/, '$1').replaceAll('\u0001', '(').replaceAll('\u0002', ')'))).filter(Boolean));
}
export const has = (known, word) => known.has(plain(word));

const find = word => {
  const body = word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/[ _]+/g, '[ _]+');
  return new RegExp(`(?<=(?:^|[,，、\\n([{|])\\s*)(?<![\\\\])${body}(?=\\s*(?::\\s*[\\d.]+\\s*)?(?:$|[,，、\\n)\\]}|]))`, 'i');
};

export function add(text, word) {
  const before = text.replace(/[\s,，]+$/, '');
  return (before ? before + ', ' : '') + word + ', ';
}

export function remove(text, word) {
  const pattern = find(word);
  for (let m = pattern.exec(text); m; m = pattern.exec(text)) {
    let start = m.index, end = start + m[0].length;
    for (;;) {        // (word), (word:1.2), ((word)): the brackets were only for this word
      const open = /[([{]\s*$/.exec(text.slice(0, start));
      const close = /^\s*(?::\s*[\d.]+\s*)?[)\]}]/.exec(text.slice(end));
      if (!open || !close || text[open.index - 1] === '\\') break;
      start = open.index;
      end += close[0].length;
    }
    const after = text.slice(end);
    const comma = /^[ \t]*[,，][ \t]*/.exec(after);
    text = comma ? text.slice(0, start) + after.slice(comma[0].length) : text.slice(0, start).replace(/[ \t]*[,，][ \t]*$/, '') + after;
  }
  return text;
}

export const swap = (text, from, to) => text.replace(find(from), () => to);
