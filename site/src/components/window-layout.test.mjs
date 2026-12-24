// @ts-nocheck
// run: node src/components/window-layout.test.mjs
import assert from 'node:assert/strict';
import test from 'node:test';
import { insert, leaves, move, place, remove, setRatio, zoneAt } from './window-layout.ts';

const two = { dir: 'row', ratio: 0.5, a: 'a', b: 'b' };

test('insert puts a pane on the side asked for', () => {
  assert.deepEqual(leaves(insert(two, 'b', 'left', 'c')), ['a', 'c', 'b']);
  assert.equal(insert(two, 'b', 'bottom', 'c').b.dir, 'col');
  assert.equal(insert(null, '', 'right', 'c'), 'c');
});
test('remove gives the space to the neighbour', () => {
  assert.equal(remove(two, 'a'), 'b');
  assert.equal(remove('a', 'a'), null);
});
test('move keeps every pane exactly once', () => {
  const three = insert(two, 'b', 'bottom', 'c');
  for (const id of ['a', 'b', 'c'])
    for (const to of ['a', 'b', 'c'])
      for (const side of ['left', 'right', 'top', 'bottom', 'center'])
        assert.deepEqual(leaves(move(three, id, to, side)).sort(), ['a', 'b', 'c']);
  assert.deepEqual(leaves(move(three, 'a', 'c', 'center')), ['c', 'b', 'a']);
});
test('panes fill the window with no overlap', () => {
  const tree = setRatio(insert(two, 'b', 'bottom', 'c'), 'b', 0.3);
  for (const stacked of [false, true]) {
    const area = Object.values(place(tree, stacked).panes).reduce((n, r) => n + r.w * r.h, 0);
    assert.ok(Math.abs(area - 1) < 1e-9);
  }
});
test('ratios stop before a pane disappears', () => {
  assert.equal(setRatio(two, '', 2).ratio, 0.85);
  assert.equal(setRatio(two, '', -1).ratio, 0.15);
});
test('drop zones', () => {
  const r = { x: 0.5, y: 0, w: 0.5, h: 1 };
  assert.equal(zoneAt(r, 0.75, 0.5), 'center');
  assert.equal(zoneAt(r, 0.52, 0.5), 'left');
  assert.equal(zoneAt(r, 0.75, 0.95), 'bottom');
  assert.equal(zoneAt(r, 0.52, 0.6, true), 'bottom');
});
