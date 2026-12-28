// node --test tests
import test from 'node:test';
import assert from 'node:assert/strict';
globalThis.window = { addEventListener() {} };
globalThis.localStorage = { getItem: () => null, setItem() {}, removeItem() {} };
const { S, D, apply, applyPicture } = await import('../static/js/state.js');

const base = { model: 'a', prompt: '', negative: '', loras: [], aspect: '3:4', swap: false, image: '', image_size: null, i2i: false, i2i_strength: .4, from_image: false,
  pass1: true, pass2: true, pass3: false, seed_mode: 'random', seed: '0', builder: { state: {}, fresh: true }, steps: 40, cfg: 3.5, sampler: 'x', scheduler: 'y', resolution: '1',
  refine: .3, refine_scale: 1.3, upmodel: false, rtx: true, rtx_deblur: false, clip: 'c', vae: 'v', upmodel_name: 'u', format: 'webp', prefix: 'p', compression: 15, autosave: false, keep_steps: false };
const PAGE = ['steps', 'cfg', 'sampler', 'scheduler', 'resolution', 'pass2', 'pass3', 'refine', 'refine_scale', 'upmodel', 'upmodel_name', 'rtx', 'rtx_deblur', 'clip', 'vae', 'format', 'prefix', 'compression', 'autosave', 'keep_steps'];
const mine = { ...base, model: 'mine', prompt: 'old', loras: [{ lora: 'l1' }], steps: 25, cfg: 5, resolution: '2', pass3: true, upmodel: true, rtx: false, format: 'png', prefix: 'q', compression: 3, autosave: true, image: 'r', i2i: true };
const start = () => { D.defaults = base; D.loras = []; D.options = {}; apply(mine, true); };
const page = () => Object.fromEntries(PAGE.map(k => [k, S[k]]));

test('a picture brings what the page 生成 shows and leaves the page 設定 alone', () => {
  start();
  const before = page();
  const answer = applyPicture({ origin: '', settings: { ...base, model: 'b', prompt: 'new', loras: [{ lora: 'l2' }], aspect: '1:1', rtx_deblur: true, seed: '7' } }, 'fixed');
  assert.deepEqual(page(), before);
  assert.deepEqual([S.model, S.prompt, S.loras[0].lora, S.aspect, S.seed, S.seed_mode, S.image, S.i2i], ['b', 'new', 'l2', '1:1', '7', 'fixed', '', false]);
  assert.equal(answer.other, true);
  assert.equal(applyPicture({ origin: 'all', settings: { ...structuredClone(S) } }, 'fixed').other, false);
});
test('a picture of another program only brings its words and seed', () => {
  start();
  const before = page();
  applyPicture({ origin: 'text', settings: { ...base, prompt: 'new', steps: 12 } }, 'fixed');
  assert.deepEqual(page(), before);
  assert.deepEqual([S.model, S.prompt, S.loras.length, S.seed_mode, S.i2i], ['mine', 'new', 0, 'random', false]);
});
