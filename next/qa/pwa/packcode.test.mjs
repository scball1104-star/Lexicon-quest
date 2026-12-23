// Pack code archives (docs/PWA_PACKS.md "Pack code archives"): tools/pwa/build_pwa.py writes assets/packcode/<id>.json (every module
// of the pack, text for text) and a fetch handler into sw.js that answers a pack module no cache holds from that one archive. Here:
// the archives are written and current, they are neither precached nor listed nor preloaded, PACK_CODE follows the pack table, and
// the generated handler (run against fakes) uses the archive once per pack, stores every module, and falls back to the old route
// (one request per module) when the archive is absent, lacks the module, or the page is a debug run.
// The real browser check is qa/pwa/packcode_check.py (run by hand).
import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { NEXT, read, exists, readJson, parseSw } from './_lib.mjs';

const { PACKS } = await import(pathToFileURL(path.join(NEXT, 'src', 'game', 'packs.js')).href);
const lists = readJson('assets/pack_files.json');
const sw = parseSw();
const codeOf = (id) => (lists[id] || []).filter((f) => f.endsWith('.js')).sort();
const archiveOf = (id) => `assets/packcode/${id}.json`;

test('archives: one per pack with code, every module of the pack text for text (current with the files)', () => {
  const stale = [];
  for (const id of Object.keys(PACKS)) {
    const code = codeOf(id);
    if (!code.length) continue;
    if (!exists(archiveOf(id))) { stale.push(`${archiveOf(id)} is missing`); continue; }
    const a = readJson(archiveOf(id));
    assert.equal(a.id, id);
    assert.match(a.hash, /^[0-9a-f]{12}$/);
    const names = Object.keys(a.files);
    if (JSON.stringify(names) !== JSON.stringify(code)) stale.push(`${archiveOf(id)} lists other modules than pack_files.json`);
    for (const rel of names) if (!exists(rel) || read(rel) !== a.files[rel]) stale.push(`${archiveOf(id)}: ${rel} differs from the file`);
  }
  for (const f of fs.readdirSync(path.join(NEXT, 'assets', 'packcode'))) assert.ok(PACKS[f.replace(/\.json$/, '')], `archive of no pack: ${f}`);
  if (stale.length && process.env.LQ_RELEASE === '1') assert.fail(`${stale.join('\n')}\nRelease gate: run python next/tools/pwa/build_pwa.py.`);
  // day to day a stale archive is a warning (the release-gate convention): a worker that never cached the module serves the old text
  if (stale.length) console.log(`# WARNING (fails with LQ_RELEASE=1): ${stale.slice(0, 5).join('; ')} (run python tools/pwa/build_pwa.py)`);
});

test('archives are read by the worker only: not precached, not a pack file, not preloaded', () => {
  const html = read('index.html');
  for (const id of Object.keys(PACKS)) {
    assert.ok(!sw.entries.includes(archiveOf(id)), `${archiveOf(id)} is not precached`);
    assert.ok(!(lists[id] || []).includes(archiveOf(id)), `${archiveOf(id)} is not in pack_files.json`);
  }
  assert.ok(!html.includes('assets/packcode/'), 'no archive is preloaded');
});

test('sw.js: PACK_CODE names every pack code folder (from the table only), and the handler runs ahead of the route', () => {
  const m = /^const PACK_CODE = (\[.*\]);$/m.exec(sw.text);
  assert.ok(m, 'generated PACK_CODE');
  const dirs = JSON.parse(m[1]);
  const want = Object.entries(PACKS).flatMap(([id, d]) => [[`src/data/${id}/`, id], [`src/data/maps/${d.prefix}`, id]]);
  assert.deepEqual([...dirs].sort(), [...want].sort());
  for (let i = 1; i < dirs.length; i++) assert.ok(dirs[i - 1][0].length >= dirs[i][0].length, 'longest folder first');
  for (const id of Object.keys(PACKS)) for (const f of codeOf(id)) assert.ok(dirs.some(([d, p]) => p === id && f.startsWith(d)), `${f} is under a PACK_CODE folder of ${id}`);
  const ours = sw.text.indexOf('event.stopImmediatePropagation()');
  assert.ok(ours > 0 && ours < sw.text.indexOf('// build_pwa:end'), 'the archive handler is generated');
  assert.ok(ours < sw.text.indexOf("self.addEventListener('fetch', (event) => {\n  const req = event.request;\n  if (req.method !== 'GET') return;"), 'and registered before the hand-written route');
});

// ---------------------------------------------------------------- the generated handler, against fakes
let gen;   // build once: every test below reads the same generated worker
function generated(t) {
  if (gen !== undefined) { if (!gen) t.diagnostic('build_pwa.py could not run; generated worker not checked'); return gen; }
  const out = path.join(os.tmpdir(), `lq-sw-code-${process.pid}.js`);
  const r = spawnSync('python', [path.join(NEXT, 'tools', 'pwa', 'build_pwa.py'), '--out', out], { encoding: 'utf8', timeout: 60000 });
  if (r.error || r.status !== 0) { gen = null; t.diagnostic('build_pwa.py could not run; generated worker not checked'); return null; }
  gen = fs.readFileSync(out, 'utf8');
  fs.unlinkSync(out);
  return gen;
}

const ORIGIN = 'https://lq.test';
const BASE = new URL(`${ORIGIN}/next/`);

/** The generated code between PACK_CODE and the update handler, wired to fakes. archive: object, 404, or 'throw'. */
function rig(text, { archive, httpCached = new Set(), debug = false } = {}) {
  const start = text.indexOf('const PACK_CODE = ');
  const code = text.slice(start, text.indexOf("self.addEventListener('message'"));
  const store = new Map();
  const calls = { archive: 0, http: 0, route: 0, refresh: [] };
  const cache = {
    match: async (k) => (store.has(k) ? store.get(k).clone() : undefined),
    put: async (k, res) => { store.set(typeof k === 'string' ? k : k.url, res); },
  };
  const fetchFake = async (req) => {
    const url = typeof req === 'string' ? req : req.url;
    if (typeof req !== 'string' && req.cache === 'only-if-cached') {
      calls.http++;
      if (httpCached.has(url)) return new Response(`// http cache: ${url}`, { status: 200 });
      throw new TypeError('not cached');
    }
    if (url.endsWith('.json') && url.includes('/assets/packcode/')) {
      calls.archive++;
      if (archive === 'throw') throw new TypeError('offline');
      if (archive === 404 || !archive) return new Response('no', { status: 404 });
      return new Response(JSON.stringify(archive), { status: 200 });
    }
    throw new Error(`unexpected fetch ${url}`);
  };
  let listener = null;
  const self = { location: new URL(`${ORIGIN}/next/sw.js`), addEventListener: (k, f) => { if (k === 'fetch') listener = f; } };
  const env = {
    self, BASE, fetch: fetchFake, caches: { open: async () => cache }, Request, Response,
    SHELL_URLS: new Set([`${ORIGIN}/next/src/data/x1/live.js`]), RUNTIME_CACHE: 'lq-next-runtime-v1', refreshed: new Map(),
    isDebugRequest: async () => debug,
    refresh: async (c, key, href) => { calls.refresh.push(href); },
    handle: async (event) => { calls.route++; return new Response(`// route: ${event.request.url}`, { status: 200 }); },
    setTimeout: (f, ms) => 0,
  };
  new Function(...Object.keys(env), code)(...Object.values(env));
  assert.equal(typeof listener, 'function', 'the generated code adds a fetch listener');
  async function ask(rel, init = {}) {
    const pending = [];
    const ev = {
      request: { method: init.method || 'GET', mode: init.mode || 'cors', url: new URL(rel, BASE).href },
      claimed: false, stopped: false, answer: null,
      respondWith(p) { this.claimed = true; this.answer = p; },
      stopImmediatePropagation() { this.stopped = true; },
      waitUntil(p) { pending.push(p); },
    };
    listener(ev);
    if (!ev.claimed) return { claimed: false, stopped: ev.stopped };
    const res = await ev.answer;
    await Promise.all(pending);
    return { claimed: true, stopped: ev.stopped, text: await res.text(), type: res.headers.get('content-type') };
  }
  return { ask, calls, store, refreshed: env.refreshed };
}

const ARCH = { id: 'ep8', hash: '000000000000', files: { 'src/data/ep8/a.js': 'export const A = 1;\n', 'src/data/ep8/field/b.js': 'export const B = 2;\n', 'src/data/maps/ep8_c.js': 'export default {};\n' } };

test('archive used: a miss is answered from the archive, fetched once for the pack; each module is stored as it is asked for', async (t) => {
  const text = generated(t);
  if (!text) return;
  const r = rig(text, { archive: ARCH });
  const [a, b] = await Promise.all([r.ask('src/data/ep8/a.js'), r.ask('src/data/maps/ep8_c.js')]);
  assert.deepEqual([a.claimed, a.stopped, a.text], [true, true, ARCH.files['src/data/ep8/a.js']]);
  assert.match(a.type, /javascript/);
  assert.equal(b.text, ARCH.files['src/data/maps/ep8_c.js']);
  assert.equal(r.calls.archive, 1, 'one archive fetch for the whole pack');
  assert.equal(r.calls.route, 0, 'no module went to the network');
  const key = (rel) => new URL(rel, BASE).href;
  for (const rel of ['src/data/ep8/a.js', 'src/data/maps/ep8_c.js']) {
    assert.ok(r.store.has(key(rel)), `${rel} stored in the runtime cache`);
    assert.ok(r.refreshed.has(key(rel)), `${rel} marked fresh (its import() does not revalidate it)`);
  }
  assert.ok(!r.store.has(key('src/data/ep8/field/b.js')), 'a module not asked for yet is not written (no burst of puts)');
  const c = await r.ask('src/data/ep8/field/b.js?v=2');           // from the archive text this worker life holds
  assert.equal(c.text, ARCH.files['src/data/ep8/field/b.js']);
  assert.ok(r.store.has(key('src/data/ep8/field/b.js')));
  const again = await r.ask('src/data/ep8/a.js?v=3');             // stored: the runtime cache answers, and revalidates as the route does
  assert.equal(again.text, ARCH.files['src/data/ep8/a.js']);
  assert.deepEqual(r.calls.refresh, [key('src/data/ep8/a.js?v=3')]);
  assert.deepEqual([r.calls.archive, r.calls.route], [1, 0]);
});

test('a module the runtime cache already holds is never replaced by the archive text', async (t) => {
  const text = generated(t);
  if (!text) return;
  const r = rig(text, { archive: ARCH });
  r.store.set(new URL('src/data/ep8/a.js', BASE).href, new Response('// cached copy', { status: 200 }));
  assert.equal((await r.ask('src/data/maps/ep8_c.js')).text, ARCH.files['src/data/maps/ep8_c.js']);
  assert.equal((await r.ask('src/data/ep8/a.js')).text, '// cached copy');
  assert.equal(r.calls.archive, 1);
});

test('fallback: no archive (404 or offline), a module the archive lacks, or a debug page take the route', async (t) => {
  const text = generated(t);
  if (!text) return;
  for (const archive of [404, 'throw']) {
    const r = rig(text, { archive });
    const a = await r.ask('src/data/ep8/a.js');
    const b = await r.ask('src/data/ep8/field/b.js');
    assert.ok(a.text.startsWith('// route:') && b.text.startsWith('// route:'), `archive ${archive}: one request per module`);
    assert.equal(r.calls.archive, 1, `archive ${archive}: the failure is remembered, not refetched per module`);
    assert.equal(r.store.size, 0);
  }
  const r = rig(text, { archive: ARCH });
  assert.ok((await r.ask('src/data/ep8/new_module.js')).text.startsWith('// route:'), 'a module newer than the archive');
  const d = rig(text, { archive: ARCH, debug: true });
  assert.ok((await d.ask('src/data/ep8/a.js')).text.startsWith('// route:'), 'debug');
  assert.equal(d.calls.archive, 0, 'a debug page never reads an archive');
});

test('the HTTP cache comes first: a module the page fetched before the worker took control is not downloaded again', async (t) => {
  const text = generated(t);
  if (!text) return;
  const href = new URL('src/data/ep8/a.js', BASE).href;
  const r = rig(text, { archive: ARCH, httpCached: new Set([href]) });
  const a = await r.ask('src/data/ep8/a.js');
  assert.equal(a.text, `// http cache: ${href}`);
  assert.equal(r.calls.archive, 0);
  assert.ok(r.store.has(href), 'and stored in the runtime cache');
});

test('not claimed: shell files, other folders, pack art, non-GET and navigations go to the route untouched', async (t) => {
  const text = generated(t);
  if (!text) return;
  const r = rig(text, { archive: ARCH });
  for (const rel of ['src/data/x1/live.js', 'src/core/engine.js', 'src/world/ep3/x.js', 'assets/tiles/ep8.png', 'assets/ep8_manifest.json', 'src/data/ep8x/a.js']) {
    assert.deepEqual(await r.ask(rel), { claimed: false, stopped: false }, rel);
  }
  assert.deepEqual(await r.ask('src/data/ep8/a.js', { method: 'POST' }), { claimed: false, stopped: false });
  assert.deepEqual(await r.ask('src/data/ep8/a.js', { mode: 'navigate' }), { claimed: false, stopped: false });
  assert.equal(r.calls.archive, 0);
});
