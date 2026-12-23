// A direction held through a door or stairs never walks the party straight into another one (realplay hunt, 2026-12-23).
// Seen by real keys: on the keep's F2 a held Up took the stairs to F3, landed one cell below F3's stairs down, and the same
// held Up walked into them: F2, F3, F2, F3 until the key came up. The REAL FieldScene methods (playerInput, tryLeaderStep,
// onLeaderArrived, useDoor, warpTo) on a headless field with a scripted input layer; the fade and the map load are stubs
// that land the party where the door says. qa/realplay/stacks.py and the keep walk play the same thing in the browser.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { TileMap } from '../../src/world/tilemap.js';
import * as EV from '../../src/world/events.js';
import { FieldScene } from '../../src/scenes/field.js';
import { createGame, addMember } from '../../src/game/state.js';

const NEXT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const TILES = JSON.parse(fs.readFileSync(path.join(NEXT, 'assets', 'tiles', 'tiles.json'), 'utf8'));
const ctx = new Proxy({}, { get: (t, k) => (k in t ? t[k] : () => {}), set: (t, k, v) => { t[k] = v; return true; } });

// Two rooms on one map, like the keep's two floors: a stair up at (2, 1) lands at (7, 5) facing down, one cell below the
// stair back down at (7, 4), which lands at (2, 2), one cell below the first. A fog door at (9, 1) loops to (9, 3): fog
// loops are meant to (the east road's fog), so a held direction still walks into it.
const ROWS = [
  '#############',
  '#..#.......##',
  '#..#.......##',
  '#..#.......##',
  '#..#.......##',
  '#..#.......##',
  '#..#.......##',
  '#############',
];
const MOD = {
  id: 'door_hold_test', name: 'Door hold test', area: 'dungeon', music: null, ambience: null, tileset: 'town',
  lighting: { tint: 'none', dark: 0 }, under: 'stone_floor',
  legend: { '#': 'wall_stone_top_m', '.': 'stone_floor' },
  ground: ROWS,
  overlays: [], decor: [], exits: [],
  events: [
    { id: 'up_stair', type: 'door', kind: 'stairs', x: 2, y: 1, to: ['door_hold_test', 7, 5, 'down'] },
    { id: 'down_stair', type: 'door', kind: 'stairs', x: 7, y: 4, to: ['door_hold_test', 2, 2, 'down'] },
    { id: 'fog_door', type: 'door', kind: 'fog', x: 9, y: 1, to: ['door_hold_test', 9, 3, 'up'] },
    // a long corridor: the stair at (1, 1) lands at (5, 6) facing up, four free cells below the door at (5, 1)
    { id: 'corridor_stair', type: 'door', kind: 'stairs', x: 1, y: 1, to: ['door_hold_test', 5, 6, 'up'] },
    { id: 'far_door', type: 'door', kind: 'stairs', x: 5, y: 1, to: ['door_hold_test', 10, 6, 'right'] },
  ],
  start: { x: 2, y: 4, dir: 'up' },
};

function makeInput() {
  const held = new Set(), pressedNow = new Set();
  let order = 0;
  const ord = {};
  return {
    lastDevice: 'keyboard',
    hold(a) { if (!held.has(a)) { held.add(a); pressedNow.add(a); ord[a] = ++order; } },
    release(a) { held.delete(a); },
    endFrame() { pressedNow.clear(); },
    pressed: (a) => pressedNow.has(a),
    held: (a) => held.has(a),
    heldDir() { let best = null, o = -1; for (const d of ['up', 'down', 'left', 'right']) if (held.has(d) && ord[d] > o) { best = d; o = ord[d]; } return best; },
    repeat: () => false,
  };
}

function makeField() {
  const input = makeInput();
  const engine = {
    assets: { json: () => TILES, has: () => false, atlas: () => null, img: () => ({ width: 1, height: 1 }), setImage() {} },
    renderer: { createLayer: (w, h) => ({ w, h, ctx }), shake() {}, W: 384, H: 216, ctx, drawLayer() {}, withAlpha: (a, fn) => fn() },
    audio: { sfx() {} }, input, settings: {}, stack: [], cave: null,
    after: (n, fn) => fn(), waitFrames: async () => {}, hasScene: () => false,
    fadeTo: async (fn) => { await fn(); },
  };
  const game = createGame('Arden'); addMember(game, 'mira');
  const f = Object.create(FieldScene.prototype);
  Object.assign(f, {
    engine, name: 'field', game, actors: [], entities: new Map(), byTile: new Map(), enterTriggers: [], inputLocked: 0, frame: 0, time: 0,
    sessionGone: new Set(), dungeonGone: new Map(), reentryGone: new Map(), warned: new Set(), pendingWarp: null, dead: false, loading: false,
    stepCount: 0, pendingBarks: [], fxTriggers: [], fxDone: new Set(), sliding: [], menuAsked: false, mapId: MOD.id, warps: [],
  });
  engine.scene = f;
  f.hasFlag = (k) => !!game.flags[k];
  f.map = new TileMap(engine, MOD, { hasFlag: f.hasFlag });
  f.particles = { puff() {}, sparkle() {}, sway() {} };
  f.fog = { onLeaderArrived() {}, landing: () => null };
  f.afterFog = () => {};
  f.abilities = { usePressed() {}, cycle() {}, handleTouch() {}, update() {}, float: null };
  f.cutscene = { running: null, api: {} };
  f.camera = { x: 0, y: 0, W: 384, H: 216, visible: () => true, toScreen: (x, y) => [x, y], snapTo() {}, update() {} };
  f.lighting = { dark: 0, tintName: 'none', tint: null, setTint() {}, draw() {} };
  f.bark = () => {};
  f.runScene = () => {};
  f.touchEnemy = () => {};
  f.openMenu = () => {};
  f.interact = () => {};
  // the map load: land the party where the door says (the real one rebuilds the map, the party and the entities the same way)
  f.loadMap = async (mapId, x, y, dir) => { f.warps.push([x, y]); f.rebuildParty(x, y, dir); };
  f.rebuildParty(MOD.start.x, MOD.start.y, MOD.start.dir);
  EV.buildEntities(f);
  return f;
}

/** One logic frame (FieldScene.update's order for what matters here), then the warp's promise chain gets to run. */
async function frame(f) {
  f.frame++;
  const L = f.leader;
  const canControl = !f.inputLocked && !f.pendingWarp;
  let arrived = false;
  for (const a of f.actors) { const got = a.update(); if (got && a === L) arrived = true; }
  if (arrived) f.onLeaderArrived();
  f.playerInput(canControl, arrived);
  f.engine.input.endFrame();
  for (let i = 0; i < 6; i++) await Promise.resolve();
}
async function hold(f, dir, n) { f.engine.input.hold(dir); for (let i = 0; i < n; i++) await frame(f); f.engine.input.release(dir); await frame(f); }
const at = (f) => [f.leader.tx, f.leader.ty];

test('a held Up takes the stairs once and stops below the stair back: no bounce between the floors', async () => {
  const f = makeField();
  await hold(f, 'up', 240);
  assert.deepEqual(f.warps, [[7, 5]], 'one trip up, none back down');
  assert.deepEqual(at(f), [7, 5], 'the party waits where it landed');
  assert.equal(f.leader.dir, 'up', 'and faces the stair it did not take');
});

test('let go and press Up again: the stair back is taken on purpose', async () => {
  const f = makeField();
  await hold(f, 'up', 120);
  assert.deepEqual(f.warps, [[7, 5]]);
  await hold(f, 'up', 60);
  assert.deepEqual(f.warps, [[7, 5], [2, 2]], 'the fresh press went through the stair back');
});

test('a held direction still walks on after a door where no door is ahead, and turning walks too', async () => {
  const f = makeField();
  await hold(f, 'up', 120);
  f.engine.input.hold('up');
  f.engine.input.hold('right');   // the newer direction wins, still holding Up
  for (let i = 0; i < 60; i++) await frame(f);
  f.engine.input.release('right'); f.engine.input.release('up');
  await frame(f);
  assert.equal(f.leader.ty, 5, 'walked along the row');
  assert.ok(f.leader.tx > 7, `walked right from the landing: ${at(f)}`);
});

test('fog doors loop on purpose: a held Up walks back into the fog', async () => {
  const f = makeField();
  f.rebuildParty(9, 5, 'up');
  await hold(f, 'up', 200);
  assert.ok(f.warps.length >= 2, `the fog took the party more than once: ${JSON.stringify(f.warps)}`);
});

test('only the door right behind the landing is refused: a held direction walks a corridor into the next door', async () => {
  const f = makeField();
  f.rebuildParty(1, 6, 'up');
  await hold(f, 'up', 300);
  assert.deepEqual(f.warps.slice(0, 2), [[5, 6], [10, 6]], `the held Up took the far door after four steps: ${JSON.stringify(f.warps)}`);
});
