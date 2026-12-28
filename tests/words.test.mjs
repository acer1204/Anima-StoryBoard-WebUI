// node --test tests
import test from 'node:test';
import assert from 'node:assert/strict';
import { parts, pieces, cut, glue, inner, open, wordsIn, has, add, remove, swap } from '../static/js/words-text.js';

const list = text => parts(text).map(p => text.slice(p.start, p.end));
const drop = (text, i) => cut(text, parts(text)[i]);

test('a text is cut into its words', () => {
  assert.deepEqual(list('1girl, smile,  long hair ,\nnight'), ['1girl', 'smile', 'long hair', 'night']);
  assert.deepEqual(list('(a, b:1.2), maomao \\(kusuriya no hitorigoto\\), c'), ['(a, b:1.2)', 'maomao \\(kusuriya no hitorigoto\\)', 'c']);
  assert.deepEqual(list('(smile, night'), ['(smile', 'night']);
  assert.deepEqual(list('<lora:16.5flat, 1V:1>, blush.\npov'), ['<lora:16.5flat, 1V:1>', 'blush', 'pov']);
  assert.deepEqual(list('holding hands. Holo pulls the viewer along. Dr. Stone, x'), ['holding hands', 'Holo pulls the viewer along. Dr. Stone', 'x']);
  assert.deepEqual(list(' , ,\n'), []);
  assert.equal(parts('a\nb')[1].line, true);
});
test('taking one out leaves the rest as it was', () => {
  assert.equal(drop('a, b, c', 1), 'a, c');
  assert.equal(drop('a, b, c', 2), 'a, b');
  assert.equal(drop('a, b, ', 0), 'b, ');
  assert.equal(drop('a,\nb,\nc', 1), 'a,\nc');
  assert.equal(drop('smile, blush.\npov', 1), 'smile, \npov');
  assert.equal(drop('holding hands. Holo pulls the viewer along, x', 0), 'Holo pulls the viewer along, x');
  for (const text of ['a, (b:1.2), c', '1girl. She walks through a park, x', 'x\n\ny, z.']) {
    let t = text;
    for (let n = parts(text).length; n; n -= 1) { t = drop(t, 0); assert.equal(parts(t).length, n - 1, JSON.stringify([text, t])); }
  }
});
test('words of the shelves are found, added and removed', () => {
  assert.ok(has(wordsIn('x, blush.\nholding hands. Holo pulls her'), 'blush') && has(wordsIn('holding hands. Holo pulls her'), 'holding hands'));
  assert.equal(remove('a, (smile:1.2), b', 'smile'), 'a, b');
  assert.equal(remove('a, blush.\npov', 'blush'), 'a, \npov');
  assert.equal(remove('open smile, smiley, smile', 'smile'), 'open smile, smiley');
  assert.equal(remove('a, x \\(y\\), b', 'x \\(y\\)'), 'a, b');
  assert.equal(swap('a, shirt, b', 'shirt', 'white shirt'), 'a, white shirt, b');
  assert.equal(add('a', 'b'), 'a, b, ');
  const sentence = 'She looks up at the stars in the night sky.';
  assert.ok(has(wordsIn(add('a', sentence)), sentence));
  assert.equal(remove(add('a', sentence), sentence), 'a, ');
});
test('the prompt of a picture', () => {
  const p = pieces('<lora:flat:1>,\n(freckles:1.4), ((night)), (a, b:1.2), @[x y|z]1girl BREAK smile, Smile, {c}');
  assert.deepEqual(p.loras, ['flat']);
  assert.deepEqual(p.words.map(w => [w.text, w.weight]), [['freckles', '1.4'], ['night', undefined], ['a', '1.2'], ['b', '1.2'], ['@x y', undefined], ['@z', undefined], ['1girl', undefined], ['smile', undefined], ['c', undefined]]);
});
test('small helpers', () => {
  assert.equal(inner('((smile:1.2))'), 'smile');
  assert.equal(inner('x \\(y\\)'), 'x \\(y\\)');
  assert.ok(open('(a, ') && !open('(a), ') && !open('a \\('));
  assert.equal(glue('a, ', 'b'), 'a, b');
  assert.equal(glue('a', 'b'), 'a, b');
  assert.equal(glue('a,\n', 'b'), 'a,\nb');
  assert.equal(glue('', 'b'), 'b');
});
