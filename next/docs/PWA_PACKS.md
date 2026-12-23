# Expansion packs: the API as built (XP-packs, 2026-10-25)

Read with `docs/briefs/XP-packs.md` (the contract), `docs/EXPANSION_RECONCILIATION.md` (wins on conflict) and `docs/PWA.md` (caches, budget). This file is what was built and where it differs from the brief. Pointer from `docs/PWA.md`.

## What a pack is

Two packs, `x1` (The Wider Valley) and `x2` (The Mere Country). **Every file a pack owns carries its prefix** and is left out of the precache and the `modulepreload` block:

| Pack files | Rule |
|---|---|
| code and data | `src/data/<id>/**` except `live.js`; `src/data/maps/<id>_*.js` |
| art | `assets/{tiles,sprites,ui,backdrops}/<id>_*` and `<id>.png` (the tile sheet, `assets/tiles/x1.png`) |
| manifest | `assets/<id>_manifest.json` (generated) |
| audio | not in the pack lists: music is lazy and runtime-cached; SFX ride the audio manifest's `packs.<audioPack>` (`x1`; X2 reuses `ep2`) through `audio.loadPack` |

`src/data/<id>/live.js` (`X1_LIVE`, `X1_REGIONS`, `x1On(region)`, the same for x2) is the one exception: part of the initial bundle, flipped last by X1-integrate / X2-integrate. `x1On(region)` = `X1_LIVE` and the region not set to `false` and `packReady('x1')`. A region name nobody lists counts as on.

## `src/game/packs.js`

```js
PACKS                      // the table of the brief, verbatim; the ONLY place a pack name is known to code
ensurePack(id, opts)       // idempotent, never rejects, never blocks: Promise<{ id, ok, failed, skipped, ms }>
packReady(id)              // sync
onPackReady(id, fn)        // fn(id) once ready (at once if already); returns an unsubscribe
packWanted(id, flags)      // PACKS[id].wanted(flags)
packsToAwait(flags)        // ids that are enabled, not ready and wanted by these flags (the call sites await exactly these)
awaitPacks(ids, ms=1500)   // Promise: ensurePack for each, but gives up at ms; resolves [] at once when nothing is enabled
packForMap(mapId)          // { id, prefixed, touched } | null
startPackWatch(engine, params)   // main.js: warm after the title when a save wants a pack, and when a running game first does
mergeTileFragment(db, frag)      // pure; never overwrites an id the database has
bindPacks(engine), forcePack(id), packState(id), resetPacks(), setPackDefaults(o)   // engine hookup, QA and tests
```

`ensurePack` steps: dynamic `import(entry)` then `register()` (the pack's `index.js`); in parallel `assets/pack_files.json`; `assets.loadPackManifest(PACKS[id].assets)`; merge `<id>_tiles` into the live tile database (`assets.json('tiles')`, in place); `audio.loadPack(audioPack)` fire-and-forget; ready; then idle warm of every file in `pack_files.json[id]` (a plain `fetch`, which the service worker's runtime route caches; it waits for the worker to control the page, at most 30 s). On a first visit `startPackWatch` also arms `refetchUsed()` (issue #63): when the worker first takes control, every same-origin game file in the page's resource timing entries that no cache holds (the title art and music, early sounds and backdrops, `pack_files.json`, the Episode 3 maps that ep4 imports directly) is fetched again through it, three at a time at low priority, so an offline reload has them. A page controlled from the start never runs it. **Failure is quiet**: `{ ok: false, failed: [...] }`, one toast per session ("Some new places could not load. They will try again."), one automatic retry after 5 s, another on the next call. A data module that `index.js` skipped as "missing" but `pack_files.json` lists counts as failed (a network error looks like a 404 in a browser). `enabled()` false (both switches today) resolves `{ ok: true, skipped: true }` with no import and no fetch. `opts` (tests, QA): `engine, importer, packFiles, table, enabled, warm:false, retryMs, quiet, swWait:false`. `?pack=x1,x2` on the page URL forces packs on while their switch is off (content stays gated by `x1On()`).

## The entry module `src/data/<id>/index.js`

`register()` (async, idempotent) imports `flags, enemies, items, loot, encounters, shops, npcs, quests, text, story` **in that order** (`flags` first so quests can name them), each as `./<name>.js`, behind a guard: a module that does not exist is skipped (listed in the result's `skipped`), a module that exists and throws **rejects** (so a broken module fails the pack and is retried, not hidden). Each module exports `register()` (named, or default function). Resolves `{ id, loaded: [...], skipped: [...] }`. Sets `X1_READY`; `X1_MAPS_LISTED` mirrors the value exported by the pack's `encounters.js` (that module's own `register()` does the non-enumerable `defineProperty` on `ZONES`; the integrate agent flips the flag there). Node tools and tests import `src/data/<id>/index.js` and call `register()` themselves.

Seams (everything else was already exported): `registerStory({ scenes, lines, conditions })` in `src/game/story.js` (returns collided ids; an existing id is never overwritten; `storyCollisions()` reports them; `sceneAllowed` reads the pack conditions), `prependTalk(npcId, entries)` in `src/data/npcs.js` (prepends, once per entry object, returns the count added). `FLAG_IDS` and `ALL_SIDE_QUESTS` are plain arrays: push. `ENEMIES`, `ITEMS`, `ENCOUNTERS`, `ZONES`, `ZONE_LOOT`, `SHOPS`, `NPCS`, `FLAGS`, `BANTER`, `BANNERS`, `BOOKS`, `BARKS`, `BESTIARY` were already exported objects. The battle-data helpers (`enemy`, `enc`, `eq`, `weapon`) are X1-battle's.

## Call sites (smallest diffs)

| Where | What |
|---|---|
| `src/main.js` | `startPackWatch(engine, params)` after `engine.push(first)`; never awaited; installs nothing while every pack is off |
| `src/scenes/loadGame.js` `load()` (Continue) | inside the fade callback: `packsToAwait(g.flags)`; if any, `awaitPacks(ids)` (at most 1.5 s) then enter the field; otherwise the old synchronous path |
| `src/scenes/title.js` `startEpisode2` / `startEpisode3` (`newGameEp2` / `newGameEp3`) | the same pattern |
| `src/world/maps.js` `loadMap` | the field guard (below) |
| Episode 1 credits handoff | **not edited** (`field.js` is not owned here). `startPackWatch` already warms `x2` as soon as `ep1_complete` is set (scene change or 3 s tick), long before the credits finish; a later agent who wants a hard call adds `ensurePack('x2')` at `rollCredits` |

**Field guard** (`loadMap`): a map id starting with a pack prefix, or listed in a pack's `touches`, first waits for its pack (at most 1.5 s, behind the fade the field already draws; only when the pack is enabled and not ready). A prefixed map whose pack did not arrive resolves `null` (the door never existed); a touched map loads unpatched. When a pack becomes ready, every touched map already in the module cache is marked stale and the next `loadMap` of it re-imports the module as `...<id>.js?v=n` (the service worker ignores the query); `peekMap` keeps returning the module being played until then. A map module may therefore evaluate `x1On()` at its top level.

## Assets (fragments, never shared files)

- `assets.loadPackManifest(path)` (new, in `src/core/assets.js`) loads `assets/<id>_manifest.json` **without** touching the main manifest, its lazy groups or `manifestReady` (the engine's `loadManifest(path)` replaces all three, so the brief's fallback "a lazy group in the main manifest" was **not needed**). Every entry loads; a retry loads only what failed.
- **Atlas resolution.** An atlas whose id is `<pack>_<base>` with base in `npcs, enemies_battle, enemies_field, bosses_battle, portraits, heads` is merged **into the base atlas in place** (frames, anims, meta; the two images are stacked on one canvas, base on top so its coordinates never move; the base wins a frame-name clash), in either arrival order, and again if the base is reloaded. `actors.js`, the battle scene, the portraits and the heads therefore find a pack id without any change. An id nobody has still falls back as before (`resolveSprite` falls back to the hero and logs one `console.warn`; that function is `field` code, not changed).
- `qa/core/sync-manifest.mjs --pack <id>` writes `assets/<id>_manifest.json` from the prefixed files only; without `--pack` prefixed files are ignored. Tile fragment id is `<id>_tiles` (`assets/tiles/<id>_tiles.json`, same shape as `tiles.json`); tile sheet image id is the stem (`x1`).

## PWA

`tools/pwa/build_pwa.py` reads `PACKS` (through node; mirror `tools/pwa/packs.json`, rewritten on every build), excludes pack files from the precache and the preload block, writes `assets/pack_files.json`, and puts `PACK_PATTERN` into `sw.js`. The service worker routes matching paths through its existing stale-while-revalidate **runtime** handler into `lq-next-runtime-v1`; activation deletes only old `lq-next-shell-*` caches, so a shell-only release never evicts a pack. A stale pack file refreshes in the background (at most every 10 minutes) and shows on the next visit. `--check` also reports a stale `pack_files.json`. `--sizes` prints each pack's wire size.

**The wave-close checklist** (orchestrator): `node qa/core/sync-manifest.mjs --pack x1` (and `x2`), then `python tools/pwa/build_pwa.py`, then `node qa/run.mjs pwa core`. A stale `pack_files.json` is a warning day to day and a failure under `LQ_RELEASE=1`.

## Budget

`qa/pwa/budget_ratchet.json` (asserted by `qa/pwa/precache.test.mjs`): initial download at most 6.33 MB after XP-packs, 6.38 after X1-integrate, 6.45 after X2-integrate; cap 6.5 and tap prompt 2.5 unchanged; tap prompt at most 2.32 and never growing; pack caps x1 1.0 MB, x2 0.8 MB (wire; `qa/pwa/packs.test.mjs`). The agent named in `stages` raises `initialMB` to its stage value in its own step.

## What each later agent must export or name

- Data modules: `src/data/<id>/<name>.js` for `name` in the order above, each exporting `register()` (idempotent; mutate the shared objects; push onto `FLAG_IDS`; use `registerStory` and `prependTalk`).
- Gates in existing maps, NPC talk entries and scene conditions: `x1On(region)` / `x2On()` from `src/data/<id>/live.js`.
- Art: only prefixed files; run `sync-manifest --pack <id>`. Atlases to be found by existing code must be named `<id>_npcs`, `<id>_enemies_field`, `<id>_enemies_battle`, `<id>_bosses_battle`, `<id>_portraits`, `<id>_heads`. Tile fragment `<id>_tiles.json` plus sheet `<id>.png`.
- Maps: `src/data/maps/<id>_*.js`; edits to `touches` maps behind `x1On()` / `x2On()`.
- X1-integrate / X2-integrate: flip the `*_LIVE` switch last, set the ratchet to your stage, run the wave-close checklist, and run `python qa/pwa/pwa.py --only packoffline` (needs the build to be current).

## Tests

`qa/core/pack_ensure.test.mjs`, `pack_register.test.mjs`, `pack_assets.test.mjs`, `pack_maps.test.mjs`, `pack_maps_fail.test.mjs`; `qa/pwa/packs.test.mjs`, `precache.test.mjs`; headless offline: `python qa/pwa/pwa.py --only packoffline` (visit with `?pack=x1,x2`, runtime cache holds every pack file, offline reload brings both packs up).

## X1-integrate additions (2026-10-26)

- **A failed import is not retried by the browser.** Chromium caches a failed dynamic `import()` for the life of the page (checked: the second import of the same URL does not hit the network), so `ensurePack`'s retry could never succeed after a network failure. `attempt()` now fetches the pack's own code (`src/data/<id>/*.js` from `assets/pack_files.json`) with `fetch` before importing the entry; a failure there leaves the module map clean and the retry (after 5 s, and on the next call) is real. `loadMap` counts failed imports per map and imports with a new `?v=` the next time, and does not cache a missing pack map as null. Tests: `qa/saves/x1_saves.py` (the entry refused once; the pack comes up on the retry), `qa/core/pack_maps_fail.test.mjs`.
- The x1 switch is on (`src/data/x1/live.js`), the ratchet is at the `after-X1-integrate` stage (6.38 MB), the tap prompt has 306 bytes of headroom (`node qa/integrate/x1_budget.mjs` prints the numbers).

## The cave pack (2026-10-27)

`cave` (prefix `cave_`, entry `src/data/cave/index.js`, cap 0.8 MB) holds the Deep Stacks: generator, prefabs, data and later its sprites. It has no audio pack and touches no map at boot; `CAVE_LIVE` in `src/data/cave/live.js` gates it. Registered by the orchestrator so the precache never lists cave code.

## The ep3 pack (2026-11-02, E3-integrate)

`ep3` (prefix `ep3/`, entry `src/data/maps/ep3/index.js`, no asset manifest, audio pack `ep3`, cap 0.2 MB) holds Episode 3's
ten maps and its edits to `nameless_hollow` and `nh_inn`. Its switch is `EP3_LIVE` in `src/game/episodes.js` (no `live.js`).
`hard: true`: the field waits for it (8 s, like a prefixed map) before loading any map it touches, because those maps cannot be
played unpatched; `packsForMap(id)` lists every pack a map belongs to (nameless_hollow has x2 and ep3) and `world/maps.js`
guards on all of them. Wanted from `ep2_started`, so the chained east gate is drawn all through Episode 2. Its `register()`
also imports `src/world/ep3/` (lazy, never precached) so the field code is runtime-cached with the maps.

## Moving paintings (2026-11-03, media-video)

`tools/pwa/build_pwa.py` `LAZY_PREFIXES` gains `assets/clips/` (the five WebM clips and `clips.json`) and `src/ui/clips/`
(the player, imported by `ui/keyart.js` with `import()` the first time a painting with a clip is drawn). Both are left out
of the precache and the modulepreload block and matched by `PACK_PATTERN`, so the service worker runtime-caches them on
first use (stale-while-revalidate into `lq-next-runtime-v1`). The clip is fetched whole with `fetch` (no Range request).
Nothing moved before the tap prompt (net core JS +372 gzip bytes, the hook in `keyart.js`, `battle.js` and `prologue.js`).
See docs/MEDIA_BUILD.md 5.


## The ep4 pack (2026-11-03, E4-pack)

`ep4` (prefix `ep4_`, entry `src/data/ep4/index.js`, asset fragment `assets/ep4_manifest.json`, audio pack `ep4`, cap 1.0 MB)
holds all of Episode 4 (`docs/EPISODE4_PLAN.md` 13): every file under `src/data/ep4/`, `src/data/maps/ep4_*.js` (the ten maps
and `ep4_patches.js`), `assets/{tiles,sprites,ui,backdrops}/ep4_*` and `assets/tiles/ep4.png`. Its switch is `EP4_LIVE` in
`src/game/episodes.js` (no `live.js`, so nothing of the pack is precached). `hard: true`, `touches: ['emberpeak', 'pk_inn']`:
the field waits for both ep3 and ep4 before loading either map (`packsForMap`). Wanted from `ep3_complete` or `ep4_started`.
While `EP4_LIVE` is false nothing is fetched, except with `?pack=ep4` or `?ep=4` (the title hook forces it on; the pack adds
its row only once its `EP4_MAPS_LISTED` is true).

- **`register(engine)`.** `ensurePack` now passes the engine to every entry's `register` (the other packs ignore it). The ep4
  entry calls each module's `register(engine, modules())` in the order `flags, enemies, items, skills, loot, encounters, shops,
  ai, npcs, quests, text, story, ledger, audio, world, maps, hooks, start` (`title` is loaded on first use by `hooks.js`);
  a missing module is skipped and reported, as in x1.
- **Audio.** `src/data/ep4/audio.js` exports the fragment `{ music, sfx, ambience, jingles, pack }` in the
  `assets/audio/manifest.json` entry shape; the entry merges it into `engine.audio.manifest` (never overwriting an id, `pack`
  as `manifest.packs.ep4`) before `ensurePack` calls `audio.loadPack('ep4')`. The main audio manifest is never edited.
  `build_pwa.py` `LAZY_PREFIXES` gains `assets/audio/sfx/ep4_` and `assets/audio/ambience/ep4_` (runtime-cached, not
  precached); `qa/pwa/precache.test.mjs` resolves sfx ids named under `src/data/ep4/` against the fragment.
- **Maps and the order trap.** `src/data/ep4/maps.js` awaits the ep3 pack's `register()` first, then registers the ten
  maps by a guarded list and patches the registered `emberpeak` / `pk_inn` (`peekMap`, then `registerMap`) with
  `ep4_patches.js` `withEastRoad` / `withEp4Wake` (identity until that file exists). `qa/core/ep4_maps_order.test.mjs`.
- **Hooks** (`src/data/ep4/hooks.js`): `CREDITS_HANDOFF[4]` (from text.js `CREDITS_EP4`), `CREDITS_HANDOFF[3].endCard`
  = `END_CARD_EP3_LIVE` while live, `QUEST_EXT`, `globalThis.LQ_EP4` (`title`, `offer`, `start`), `LQ_DEBUG.newGameEp4`.
- **Core seams** (plan 13.2): the table entry; `EP4_LIVE`; one title line; `creditsPending` reads each handoff's `flag`;
  `QUEST_EXT` in `mainQuestFor`; Heat `heatQuench` / `heatWord` / `heatSfx`; `export const SCRIPTS`, `POLICY_EXT` (asked
  first by `competentPolicy`), `export const BACKDROPS`. Paid for by comment trims in `ai.js` and `title.js`: the pre-tap load
  went from 2,446,541 to 2,446,134 wire bytes (seams +426, trims -833, gzipped).

## The ep5 pack (2026-11-08, E5-pack)

`ep5` (prefix `ep5_`, entry `src/data/ep5/index.js`, asset fragment `assets/ep5_manifest.json`, audio pack `ep5`, cap 1.0 MB)
holds all of Episode 5 (`docs/EPISODE5_PLAN.md` 13): every file under `src/data/ep5/`, `src/data/maps/ep5_*.js` (the eleven
maps and `ep5_patches.js`), `assets/{tiles,sprites,ui,backdrops}/ep5_*`, `assets/tiles/ep5.png`, and the sounds
`assets/audio/{sfx,ambience}/ep5_*` (`build_pwa.py` `LAZY_PREFIXES`). Its switch is `EP5_LIVE` in `src/game/episodes.js` (no
`live.js`). `hard: true`, `touches: ['ep4_vw_inn', 'ep4_valewyn']`: the field waits for both ep4 and ep5 before loading either
map. Wanted from `ep4_complete` or `ep5_started`. While `EP5_LIVE` is false nothing is fetched, except with `?pack=ep5` or
`?ep=5` (the title hook forces it on; the pack adds its row only once its `EP5_MAPS_LISTED` is true).

- **The chain ep3, ep4, ep5.** The ep5 entry awaits `ensurePack('ep4', { engine })` before any ep5 module is evaluated
  (Episode 5 uses Valewyn's NPCs and patches Episode 4's maps). Only registration is ordered: the title hook and the field start
  both packs' fetches at once, and the entry starts its own code (`prefetchCode()`, every module of ORDER at once; a 404 is a
  module not written yet and is skipped without an `import()`) and map files (`maps.js` `prefetch()`) before it waits.
  Measured on the phone profile (844x390 at 3x, CPU 4x slower, 10 Mbps and 40 ms; `qa/ui/ep5_saves_headless.py`, three runs,
  2026-11-08, the ep5 pack still a skeleton): ep5 adds 0.1 to 0.5 s to the ep4 pack's own load, which is 7.6 to 10.4 s cold
  and 2.9 to 4.1 s warm. Plan 3.3's targets (under 8 s cold, under 3 s warm) are missed by the ep4 pack itself.
- **`register(engine)`.** ORDER `flags, enemies, items, skills, loot, encounters, sky, shops, ai, npcs, quests, text, story,
  ledger, audio, world, pages, maps, hooks, start, scene`, each module's `register(engine, modules())` in turn; `title` is loaded
  on first use by `hooks.js`. A missing module is skipped and reported. Modules are imported one at a time in that order, each
  after the one before it has registered (as in ep4); only `maps.js` is imported early, for its `prefetch()`.
- **Audio.** `src/data/ep5/audio.js` exports the fragment in the `assets/audio/manifest.json` entry shape; the entry merges it
  (never overwriting an id, `pack` as `manifest.packs.ep5`) on every path that brings the pack up. The quick start calls
  `readyPacks(engine)` (both packs through `ensurePack`, then both entries' `register(engine)`) before the fade in, so a
  quick-start party has every Episode 4 and 5 sound. `qa/pwa/precache.test.mjs` resolves sfx ids named under `src/data/ep5/`
  against the ep5 fragment, then the ep4 one.
- **Maps and the order trap.** `src/data/ep5/maps.js` awaits the ep4 maps registry's `register()` first, then registers the
  eleven maps by a guarded list and patches the registered `ep4_vw_inn` / `ep4_valewyn` with `ep5_patches.js` `withEp5Wake` /
  `withShipBerth` (identity until that file exists). `qa/core/ep5_maps_order.test.mjs`.
- **Hooks** (`src/data/ep5/hooks.js`): `CREDITS_HANDOFF[5]` (from text.js `CREDITS_EP5`), `CREDITS_HANDOFF[4].endCard` =
  `END_CARD_EP4_LIVE` while live, `QUEST_EXT` (Episode 5 first), `globalThis.LQ_EP5` (`title`, `offer`, `start`,
  `pickRunSlot`), `LQ_DEBUG.newGameEp5` (async).
- **Core seams** (plan 13.2): the table entry; `EP5_LIVE`; one title line (with `newestWith`, now exported from
  `episodes.js`); `RULE_EXT` in `src/battle/rules.js`; the landing regex `ep[45]_` in `packFallback.js`.
  `RULE_EXT` holds `{ start(ctx), afterAction(ctx, units) }`: `start` runs once in `begin()` after `AI.onStart`,
  `afterAction` at the end of every `endTurn` (skipped turns included) with the unit, or a combo's array of units. A foe with
  `exposed` set takes every type of a hit as a weakness for that hit (its shield cracks, the damage takes `WEAK_MULT`); an
  absorbed or fully immune hit is unchanged, and the bestiary learns only what a plain hit teaches. Ascendant needs no call point:
  `addMod(u, stat, mult, turns, 'sky')` adds it and `u.mods = u.mods.filter((m) => m.source !== 'sky')` clears it by source.
  Empty, every Episode 1 to 4 battle is bit-identical (`qa/core/ep5_rule_ext.test.mjs`; `simulate.mjs --check` output identical
  before and after). Paid for by comment trims in `src/game/cave.js` and `src/game/episodes.js`: the pre-tap load went from
  2,445,728 to 2,445,451 wire bytes (seams +235, trims -512, gzipped).

## The ep6 pack (2026-11-09, E6-pack)

`ep6` (prefix `ep6_`, entry `src/data/ep6/index.js`, asset fragment `assets/ep6_manifest.json`, audio pack `ep6`, cap 1.0 MB)
holds all of Episode 6 (`docs/EPISODE6_PLAN.md` 13): every file under `src/data/ep6/`, `src/data/maps/ep6_*.js` (the eleven
maps and `ep6_patches.js`), `assets/{tiles,sprites,ui,backdrops}/ep6_*`, `assets/tiles/ep6.png`, and the sounds
`assets/audio/{sfx,ambience}/ep6_*` (`build_pwa.py` `LAZY_PREFIXES`). Its switch is `EP6_LIVE` in `src/game/episodes.js` (no
`live.js`), **false** until E6-integrate. `hard: true`, `touches: ['ep5_sh_inn', 'ep5_saffron']`: the field waits for both ep5
and ep6 before loading either map. Wanted from `ep5_complete` or `ep6_started` (an Episode 4 save never wants it). While
`EP6_LIVE` is false nothing is fetched, except with `?pack=ep6` or `?ep=6` (the title hook forces it on; the pack adds its row
only once its `EP6_MAPS_LISTED` is true).

- **The chain ep3, ep4, ep5, ep6.** The ep6 entry awaits `ensurePack('ep5', { engine })` (which awaits ep4, which awaits ep3)
  before any ep6 module is evaluated. Only registration is ordered: the title hook starts the ep5 and ep6 fetches at once, the
  field starts every pack of `packsForMap` at once, and the entry starts its own code (`prefetchCode()`) and map files
  (`maps.js` `prefetch()`) before it waits. Measured on the phone profile (844x390 at 3x, CPU 4x slower, 10 Mbps and 40 ms;
  `qa/ui/ep6_saves_headless.py`, 2026-11-09, two runs, with two other build agents loading the CPU and the pack a skeleton
  whose not-yet-written modules answer 404): entry to the inn with ep4, ep5 and ep6 ready **11.1 to 11.9 s cold, 4.7 to 5.1 s
  warm**; the ep4 pack alone takes 8.4 s cold and 2.8 to 2.9 s warm, and the ep5 chain measured beside it the same hour
  10.7 s cold and 3.7 s warm. Plan 3.3's targets (under 8 s cold, under 3 s warm) are missed by the ep4 pack itself; ep6 adds
  about 0.5 to 1.2 s cold and 1 s warm, part of it the 32 prefetch 404s that go away as the modules and maps land.
- **`register(engine)`.** ORDER `flags, enemies, items, skills, loot, encounters, gale, shops, ai, npcs, quests, text, story,
  ledger, audio, world, pages, maps, hooks, start, scene`; `title` is loaded on first use by `hooks.js`. A missing module is
  skipped and reported; a broken one is not swallowed. Idempotent.
- **Audio.** `src/data/ep6/audio.js` (E6-audio) is merged into `engine.audio.manifest` (never overwriting an id, `pack` as
  `manifest.packs.ep6`) on every path that brings the pack up. The quick start calls `readyPacks(engine)` (the ep5 hooks'
  `readyPacks`, so ep4 and ep5 through `ensurePack` and their `register(engine)`, then ep6 the same way) before the fade in.
  `qa/pwa/precache.test.mjs` resolves sfx ids named under `src/data/ep6/` against the ep6 fragment, then the ep5 and ep4 ones
  (listed as waiting until `audio.js` exists).
- **Maps and the order trap.** `src/data/ep6/maps.js` awaits the ep5 maps registry's `register()` first, then registers the
  eleven maps by a guarded list and patches the registered `ep5_sh_inn` / `ep5_saffron` with `ep6_patches.js` `withEp6Wake` /
  `withSkyBerth` (identity until that file exists). `qa/core/ep6_maps_order.test.mjs`.
- **Hooks** (`src/data/ep6/hooks.js`): `CREDITS_HANDOFF[6]` (from text.js `CREDITS_EP6`), `CREDITS_HANDOFF[5].endCard` =
  `END_CARD_EP5_LIVE` while live (unchanged while off), `QUEST_EXT` (Episode 6 first), `globalThis.LQ_EP6` (`title`, `offer`,
  `start`, `pickRunSlot`), `LQ_DEBUG.newGameEp6` (async), and the cold-entry re-landing on the patched maps (`relandPatched`).
- **Core seams** (plan 13.2): the table entry; `EP6_LIVE`; one title line beside Episode 5's; the landing regex `ep[456]_` in
  `packFallback.js`. Paid for by comment trims in `src/game/packs.js` (the header, the cave note and four long doc comments
  whose content is in this file): the pre-tap load went from 2,443,506 to 2,442,935 wire bytes (seams about +100, trims about
  -670, gzipped); the initial download from 6,663,018 to 6,662,447.

## The ep7 pack (2026-11-12, E7-pack)

`ep7` (prefix `ep7_`, entry `src/data/ep7/index.js`, asset fragment `assets/ep7_manifest.json`, audio pack `ep7`, cap 1.0 MB)
holds all of Episode 7 (`docs/EPISODE7_PLAN.md` 13): every file under `src/data/ep7/`, `src/data/maps/ep7_*.js` (the eleven
maps and `ep7_patches.js`), `assets/{tiles,sprites,ui,backdrops}/ep7_*`, `assets/tiles/ep7.png`, and the sounds
`assets/audio/{sfx,ambience}/ep7_*` (`build_pwa.py` `LAZY_PREFIXES`). Its switch is `EP7_LIVE` in `src/game/episodes.js` (no
`live.js`), **false** until E7-integrate. `hard: true`, `touches: ['ep6_zl_inn', 'ep6_zl_charts', 'ep6_zephyr']`: the field
waits for both ep6 and ep7 before loading any of the three. Wanted from `ep6_complete` or `ep7_started` (an Episode 5 save
never wants it). While `EP7_LIVE` is false nothing is fetched, except with `?pack=ep7` or `?ep=7` (the title hook forces it on;
the pack adds its row only once its `EP7_MAPS_LISTED` is true).

- **The chain ep3, ep4, ep5, ep6, ep7.** The ep7 entry awaits the ep6 pack (`ensurePack('ep6', { engine })`, then the ep6
  entry's `register(engine)`) before any ep7 module is evaluated. Only registration is ordered: `ensurePack('ep7')` starts every
  hard pack above it at once (#96), the title hook starts the ep6 and ep7 fetches at once, and the entry starts its own code (`prefetchCode()`)
  and map files (`maps.js` `prefetch()`) before it waits. Measured on the phone profile (844x390 at 3x, CPU 4x slower, 10 Mbps
  and 40 ms; `qa/ui/ep7_saves_headless.py`, 2026-11-12, two runs, two other build agents loading the CPU, the pack a skeleton
  whose 61 not-yet-written modules and maps answer 404): entry to `ep6_zl_inn` with ep4 to ep7 ready **10.2 s cold, 2.1 to
  2.4 s warm**. The same profile and hour without ep7 (ep4 to ep6 only, to the same inn): 9.3 to 9.4 s cold, 2.1 to 2.3 s warm.
  So ep7 adds about 0.8 s cold and 0.1 s warm; the ep4 pack alone takes 7.2 to 7.9 s cold. Plan 3.3's cold target (8 s) is
  missed by the chain below ep7; the fix is PLAYTEST_REVIEW_8 item 8 (fetch every pack at once on a resume, in the hot file
  `src/game/packs.js`), which waits for Scott's or Stephen's word.
- **Art beside the code: measured, not kept (E7-packs, 2026-11-15).** `attempt()` loads a pack's art
  (`assets.loadPackManifest`) only after its `register()`, which for ep5 to ep7 waits on the pack below. Starting each manifest at
  the top of `attempt()`, beside the code, was measured on the same phone profile (`qa/ui/ep7_saves_headless.py` `part_timing()`,
  EP7 live, every module and map written, nothing else run beside it by this session, three runs each, entry to `ep6_zl_inn` with ep4 to ep7 ready,
  cold / warm in s): **before 11.48 to 11.72 / 2.89 to 3.08; art at the top 12.17 to 12.57 / 2.67 to 3.03** (Fact). It is slower
  cold: the ep5 to ep7 art (about 1.4 MB) shares the 10 Mbps line with the ep4 pack's own load, which is the critical path (ep4
  ready at 8.2 to 8.3 s before, 9.4 to 9.6 s after). A second form, each pack's art starting once the hard pack below is ready
  (`onPackReady`), measured **11.60 to 11.62 / 2.62 to 3.04**: no gain. Neither shipped; `attempt()` is unchanged. The cold entry
  is held by the ep4 pack's register (import and register one module at a time) on the shared line, not by the art.
  `qa/core/pack_ensure.test.mjs` (E7-packs) pins what any such change must keep: a failed manifest or `register()` fails the pack
  and retries, tiles merge in table order, a clash keeps the first id and is logged.
- **`register(engine)`.** ORDER `flags, enemies, items, skills, loot, encounters, rime, shops, ai, npcs, quests, text, story,
  ledger, audio, world, pages, maps, hooks, start, scene`; `title` is loaded on first use by `hooks.js`. A missing module is
  skipped and reported; a broken one is not swallowed. Idempotent.
- **Audio.** `src/data/ep7/audio.js` (E7-audio) is merged into `engine.audio.manifest` (never overwriting an id, `pack` as
  `manifest.packs.ep7`) on every path that brings the pack up. The quick start calls `readyPacks(engine)` (the ep6 hooks'
  `readyPacks`, so ep4 to ep6 with their fragments, `zephyr` for Act I included, then ep7 the same way) before the fade in.
  `qa/pwa/precache.test.mjs` resolves sfx ids named under `src/data/ep7/` against the ep7 fragment, then the ep6, ep5 and ep4
  ones (listed as waiting until `audio.js` exists).
- **Maps and the order trap.** `src/data/ep7/maps.js` awaits the ep6 maps registry's `register()` first, then registers the
  eleven maps by a guarded list and patches the registered `ep6_zl_inn` / `ep6_zl_charts` / `ep6_zephyr` with `ep7_patches.js`
  `withEp7Wake` / `withEp7Charts` / `withNorthBerth` (identity until that file or export exists). `qa/core/ep7_maps_order.test.mjs`.
  It also patches one Episode 2 map, `court_f2` (`CORE_PATCHES`, `withCourtPortrait`, E7-packs 2026-11-15): the Keeper's frame
  reads `ep7_court_portrait` once `nox_named` is set, applied over the core module. `court_f2` is deliberately **not** in the
  pack's `touches`: the field and `loadMap` wait for every enabled hard pack that touches a map, wanted or not, so an Episode 2
  player would wait at the Court for the whole ep3 to ep7 chain (up to 8 s on a phone). Only a cold Continue of a save standing in
  `court_f2` after `nox_named`, before the pack is up, sees the Episode 2 frame until the next entry. `qa/maps/ep7_court_portrait.test.mjs`.
- **Hooks** (`src/data/ep7/hooks.js`): `CREDITS_HANDOFF[7]` (from text.js `CREDITS_EP7`; wakes in `ep7_ph_watch` at
  `watch_cot`), `CREDITS_HANDOFF[6].endCard` = `END_CARD_EP6_LIVE` while live (unchanged while off; the Episode 6 wake never
  moves), `QUEST_EXT` (Episode 7 first), `globalThis.LQ_EP7` (`title`, `offer`, `start`, `pickRunSlot`), `LQ_DEBUG.newGameEp7`
  (async), and the cold-entry re-landing on the three patched maps (`relandPatched`, only while live).
- **Core seams** (plan 13.2): the table entry; `EP7_LIVE`; one title line after Episode 6's (both fetches at once; `LQ_EP7.title`
  once ep7 has registered, which is after ep6); the landing regex `ep[4567]_` in `packFallback.js`. Paid for by four doc-comment trims in
  `src/game/packs.js` (`storedAll`, `awaitPacks`, `warm`, `refetchUsed`): the pre-tap load went from 2,451,177 to 2,450,964
  wire bytes (seams +101, trims -314, gzipped); the initial download from 6,670,715 to 6,670,503.

## The ep8 pack (2026-11-15, E8-pack)

`ep8` (prefix `ep8_`, entry `src/data/ep8/index.js`, asset fragment `assets/ep8_manifest.json`, audio pack `ep8`, cap 1.0 MB)
holds all of Episode 8 (`docs/EPISODE8_PLAN.md` 13): every file under `src/data/ep8/`, `src/data/maps/ep8_*.js` (the eleven
maps and `ep8_patches.js`), `assets/{tiles,sprites,ui,backdrops}/ep8_*`, `assets/tiles/ep8.png`, and the sounds
`assets/audio/{sfx,ambience}/ep8_*` (`build_pwa.py` `LAZY_PREFIXES`). Its switch is `EP8_LIVE` in `src/game/episodes.js`,
**false** until E8-integrate. `hard: true`, `touches: ['ep7_ph_watch', 'ep7_stillheart']`: the field waits for both ep7 and ep8
before loading either. Wanted from `ep7_complete` or `ep8_started` (an Episode 6 save never wants it). While `EP8_LIVE` is false
nothing is fetched, except with `?pack=ep8` or `?ep=8` (the title hook forces it on; the pack adds its row only once its
`EP8_MAPS_LISTED` is true). No core map is touched: the credits wake at `hero_home` is a `goto`, and `ep8_bell_night` is a
copy of `bell_tower` with its own id.

- **The chain ep3 to ep8.** The ep8 entry awaits the ep7 pack (`ensureEp7`: `ensurePack('ep7', { engine })`, then the ep7
  entry's `register(engine)`) before any ep8 module is evaluated; `ensurePack('ep8')` starts every hard pack above it at once
  (#96), and the entry starts its own code (`prefetchCode()`) and map files (`maps.js` `prefetch()`) before it waits.
- **`register(engine)`.** ORDER `flags, enemies, items, skills, loot, encounters, erasure, shops, ai, npcs, quests, text,
  credits, story, ledger, audio, world, pages, maps, hooks, start, scene`; `title` is loaded on first use by `hooks.js`. A
  missing module is skipped and reported; a broken one is not swallowed. Idempotent.
- **Audio.** `src/data/ep8/audio.js` (E8-audio) is merged into the engine's manifest (never overwriting an id, `pack` as
  `manifest.packs.ep8`) on every path that brings the pack up. The quick start calls `readyPacks(engine)` (the ep7 hooks'
  `readyPacks`, so ep4 to ep7 with their fragments: `sky_wind` for the Stair, `palehaven` for Act I) before the fade in.
  `qa/pwa/precache.test.mjs` resolves sfx ids named under `src/data/ep8/` against the ep8 fragment, then the ep7 to ep4 ones.
- **Maps and the order trap.** `src/data/ep8/maps.js` starts every map import at once, awaits the ep7 maps registry's
  `register()`, then registers the eleven maps by a guarded list and patches the registered `ep7_ph_watch` / `ep7_stillheart`
  with `ep8_patches.js` `withEp8Wake` / `withStairDoor` (identity until that file or export exists). Both orders are tested:
  `qa/core/ep8_maps_order.test.mjs` (ep8 first) and `ep8_maps_order_b.test.mjs` (ep7 first).
- **Hooks** (`src/data/ep8/hooks.js`): `CREDITS_HANDOFF[8]` (from `credits.js` `CREDITS_EP8`; wakes at `hero_home` `bed`,
  music `the_last_word`, counter `credits8_rolled`, `END_CARD_EP8` from text.js or the plan's stand-in), `CREDITS_HANDOFF[7].endCard`
  = `END_CARD_EP7_LIVE` while live (unchanged while off), `QUEST_EXT` (Episode 8 first), `globalThis.LQ_EP8` (`title`, `offer`,
  `start`, `pickRunSlot`), `LQ_DEBUG.newGameEp8` (async), the cold-entry re-landing on the two patched maps (only while live).
- **Core seams** (plan 13.2): the table entry; `EP8_LIVE`; one title line after Episode 7's; the landing regex `ep[45678]_`;
  and in `src/battle/rules.js` commands(), one call point before it returns: `for (const h of [RULE_EXT, ...RULE_EXT]) if
  (h.commands) h.commands(state, u, out, ctx);` (a rule pushed on `RULE_EXT` with a `commands` member, or the plan's literal
  `RULE_EXT.commands`; it may edit the rows in place). With no hook every Episode 1 to 7 fight builds exactly the rows it built
  before (`qa/core/ep8_commands.test.mjs` against `ep8_commands_fixture.json`, written without the line). Paid for by
  doc-comment trims in `src/game/episodes.js`: the pre-tap load went from 2,450,963 to 2,450,860 wire bytes and the initial
  download from 6,670,501 to 6,670,398 (seams +155, trims -470, the cold-load change below +212, gzipped).
- **The cold load (Scott approved the fix in `packs.js`, 2026-11-15).** Traced on the phone profile (`qa/ui/ep8_saves_headless.py
  --trace`, entry to `ep7_ph_watch`, ep4 to ep7): nothing of any pack's code starts before `assets/pack_files.json` arrives, at
  about 2.7 s (it queues behind the entry's audio on the test server's six HTTP/1.1 connections; a high fetch priority did not
  move it). From then on the ep4 to ep7 code, about 530 requests, shares the line: ep4's 119 finish at 9.0 s, interleaved with
  ep5 to ep7's, and ep4 registers one module at a time behind them (ready at 8.1 to 8.9 s). So the ep4 pack waits on its own
  code's place in the queue, not on its art (which starts only after register) or on pack_files.json alone. The change in
  `attempt()`: the code prefetch of a hard pack with more than one unready hard pack below it goes at `priority: 'low'` (ep3 and
  ep4 go `high`), and once a pack's code is fetched (or found in the worker's cache) and a worker controls the page, every module
  gets a `<link rel="modulepreload">`, so the browser parses them all at once and each `import()` only evaluates. Without a
  controlling worker nothing is preloaded (a failed modulepreload would poison the module map, the trap the up-front fetch
  avoids). Measured, three runs each, interleaved, same machine state (two other build agents running), cold / warm in s:
  **before 11.17 to 12.26 / 3.04 to 3.34; after 8.98 to 10.25 / 2.44 to 3.15** (Fact; the after arm then reran as shipped:
  9.61 to 10.04 / 2.53 to 2.80). The high priority on `pack_files.json` alone measured no gain and was not kept. The
  ep8 chain (ep8 forced on, its 62 not-yet-written modules and maps answering 404) to the same Watch, as shipped: 9.08 to 11.07 /
  2.59 to 3.05. Plan 3.3's 8 s cold target is still missed; what is left is the request count on the test server's HTTP/1.1
  line (GitHub Pages serves HTTP/2) and pack_files.json's 2.7 s.
- **Saves.** `qa/saves/ep8_saves.test.mjs` (plan 10.9: the quick start's own slot, all slots full, the Episode 7 credits wake,
  an Episode 6 save never wanting the pack, the ended save at `hero_home` `bed` writing only its slot, Fine Print's carry), with
  the cases that need the story, maps and books pending for E8-integrate; `qa/saves/ep8_pack_fallback.test.mjs`;
  `qa/ui/ep8_saves_headless.py` (an Episode 7 credits save in a browser, and the timing).

## The cold load to the Episode 8 entry (2026-11-16, Load8)

Measured with `qa/ui/ep8_saves_headless.py --skip-saves --chain ep8` (phone profile, CPU 4x, 10 Mbps and 40 ms, GPU on; the
Keeper's Watch with ep4 to ep8 ready; EP8_LIVE on). Two servers: **standard** is `qa/pwa/pwa.py`'s server as the script uses
it (HTTP/1.1, six connections, `Cache-Control: no-cache` and no validator on gzipped text, so every second request of a file
downloads it again); **Pages-like** is the same server answering `Cache-Control: max-age=600` as GitHub Pages does (checked on
the live site 2026-11-16: `max-age=600`, an ETag and Last-Modified), so a module fetched once is read from the HTTP cache by
its `import()`. Pages also serves HTTP/2, which neither server does (not measured).

- **What the trace showed (Fact).** The test presses past the tap prompt and opens the save at once, as a quick player does.
  At that moment about 100 audio downloads from the boot are still queued (the core sfx, the `media` pack, the title music
  twice: the decode fetch and the streaming element), and `main.js` adds the ep2 and ep3 sfx packs (about 1 MB) on the field
  scene. All were fetched at the default (high) priority, so `pack_files.json` and every pack's code waited about 2.6 s
  behind them. With the audio at low priority the ep5 to ep8 code (low, as E8-pack set it) still queued behind the audio,
  and the Episode 3 tile sheet (`assets/tiles/ep3.png`, an image, low priority) held the ep3 pack, and so the whole chain,
  until about 6.8 s. The service worker's precache runs in the same window but does not show in the page's timings.
- **Kept:**
  1. `src/core/audio.js` `fetchRaw`: every audio download at `priority: 'low'`, and, while no worker controls the page, at most
     two at once (a small queue) until `uncap()`. Music still starts at once through its streaming element.
  2. `src/game/packs.js`: when the last loading hard pack comes up, `engine.audio.uncap()` lifts that limit.
  3. `src/game/packs.js` `attempt()`: the `<link rel="modulepreload">` for a pack's code is added after its code fetch even
     when no worker controls the page (first visit), so the modules are parsed in parallel instead of one `import()` at a
     time. The fetch still comes first; a failed preload after it can poison the module map exactly as the `import()` it
     replaces could, no more.
  4. `src/data/ep5..ep8/index.js` `prefetchCode()`: `cache: 'force-cache'`. It only reads the status (the 404 set), and
     packs.js has just fetched the same files, so it no longer downloads them a second time on a server that sends no-cache.
  Cost before the tap prompt: about +370 gzipped bytes (audio.js +288, packs.js +82, each file gzip -6); `precache.test.mjs`
  still passes the 2.34 MiB ratchet. `sw.js` moved from version 4f118761dd7d to 8fd05abb1820 (core files changed); the
  precache list itself is unchanged (348 entries).
- **Measured, not kept:** images at high fetch priority (`assets.js` `loadImage`): it freed the ep3 sheet before the queue
  limit existed, but with the limit it measured no gain (leaving it out was as fast or faster), so the core was left
  unchanged. Lowering the worker's precache fetches to low priority (`sw.js`): no change. Fetching each hard pack's code only
  after the pack below it (strict chain order, all high): slower (10.9 to 11.4 s), the lower packs' `import()` requests and
  art then queued behind the higher packs' code. All code at high priority with the old ep3/ep4 split removed: slower
  (11.0 to 11.9 s) for the same reason.
- **Result, interleaved with HEAD in the same sessions (cold / warm in s, median and range):**

| server | HEAD 6d39b8d | Load8 |
|---|---|---|
| standard (14 / 6 runs) | 9.65 (9.30 to 10.02) / 2.86 (2.55 to 3.12) | 8.42 (7.49 to 9.01) / 2.73 (2.57 to 2.86) |
| Pages-like (20 / 6 runs) | 9.36 (9.14 to 9.68) / 2.59 (2.24 to 2.73) | 6.17 (5.88 to 6.53) / 2.81 (2.67 to 2.88) |

  Plan 3.3's 8 s cold target is met on the Pages-like server and missed on the standard one, where each module is still
  downloaded twice (its fetch, then its `import()` or preload): about 440 requests on six connections. The Pages-like warm
  entry is about 0.2 s slower (still under 3 s): the test reloads as soon as the code is cached, while audio the limit held
  back is still arriving through the worker. Getting the standard server under 8 s needs fewer requests per pack (one bundle
  per pack, a build step the project does not have) or a timing server that caches as Pages does.

## Pack code archives: tried, not kept (2026-12-23, scott/pack-bundle)

Load8 left the standard server at 8.42 s against the 8 s target and named the cause as about 440 module requests on six
HTTP/1.1 connections. This step tried one archive per pack, built by `tools/pwa/build_pwa.py`, to cut those requests without a
bundler and without changing how a module is written. It did not beat HEAD by a margin this PC could show, so only these notes
were committed.

**What was tried.** `build_pwa.py` wrote `assets/packcode/<id>.json` per pack (every `.js` file of the pack, text for text;
ep4 to ep8 133 to 174 KB gzipped each, about 10% under the same modules gzipped one by one), neither precached nor listed in
`pack_files.json`. `sw.js` got a generated fetch handler ahead of the hand-written route: for a pack module no cache holds, it
tried the HTTP cache (`only-if-cached`), then fetched the pack's archive once and answered every module of that pack from it,
storing each module as it was asked for. No archive, a module the archive lacked, or a `?debug=1` page fell back to the old
route. The page (`packs.js`, the pack entries) was unchanged, so nothing moved before the tap prompt (+0 bytes); `sw.js` grew
from 6,143 to 7,119 bytes gzipped. Node tests for written, used and fallback, and a headless check (archives used: no pack
module reached the server, each chain archive fetched once; archives 404: modules fetched one by one; an archive lacking one
module: only that module fetched) all passed; `offline_reload.py` and `--first-visit` passed with it.

**Why it cannot reach the cold entry (Fact, measured with the timing traces of `qa/ui/ep8_saves_headless.py`, which now print when the worker took control).** On the cold entry of a fresh profile no worker controls the page at the
reset (`main.js` registers it 2.5 s after boot; it takes control once its precache is installed, 3 to 9 s into the entry on this
PC). Every pack's code is requested by the page in the first 0.3 s, before that, so an archive the worker serves cannot replace
those downloads; the page cannot turn archive text into modules without a worker (Inference, not tested: blob URLs would break relative imports and module
identity). The archive only reaches a page a worker already controls: the returning player whose packs were never fetched.

**Request counts (Fact).** Server hits for pack modules per run (cold, warm and returning entry together), HEAD to the archive
build: standard about 1,520 to 760, Pages-like about 1,060 to 585. A returning entry alone: about 510 module requests to none,
plus six archive requests.

**Timing (Fact, but on a loaded PC).** `qa/ui/ep8_saves_headless.py`'s entry and profile (phone, CPU 4x, 10 Mbps, 40 ms, GPU on;
the Keeper's Watch with ep4 to ep8; ep8 forced), HEAD 88fd99e against the branch, interleaved in the same session (base and
branch alternating first), both servers. Another full test gate and other agents held the CPU at 100% the whole afternoon:
HEAD's cold entry read 10.4 to 50.9 s here against Load8's 7.5 to 9.0 s, so single samples swing by more than any effect.
Median (range) in s; "paired" is the median of branch minus base within a run, and how many runs the branch was faster.

| server, entry (runs) | HEAD 88fd99e | archives (final version) | paired |
|---|---|---|---|
| standard, cold (4) | 12.04 (10.56 to 15.76) | 13.15 (10.55 to 16.71) | +2.24, 1/4 |
| standard, warm (4) | 5.78 (5.46 to 6.97) | 6.32 (5.82 to 6.56) | +0.36, 2/4 |
| standard, returning (4) | 7.59 (7.33 to 9.74) | 9.49 (6.48 to 11.48) | +2.00, 1/4 |
| Pages-like, cold (4) | 8.61 (7.70 to 9.11) | 9.28 (7.23 to 11.10) | +0.67, 1/4 |
| Pages-like, warm (4) | 8.89 (6.40 to 10.06) | 6.02 (5.33 to 7.73) | -1.97, 4/4 |
| Pages-like, returning (4) | 7.59 (6.01 to 10.70) | 9.38 (8.57 to 12.80) | +1.62, 1/4 |

The run stopped at four pairs (the browser driver was closed under the load, and the PC was then reserved for the coordinator's
gate). Two earlier versions measured in the same way disagree with it and with each other: the first (the whole archive stored at
once, 8 pairs) was faster in 4 to 5 of 8 runs on most rows and slower on the Pages-like warm entry; the second (7 pairs, at
the heaviest load, HEAD up to 80 s) was faster in 30 of the 39 pairs it recorded. No version was faster across the rows. Not proven either way:
whether the archive helps the returning entry on a quiet PC (the check that settles it: `python next/qa/pwa/pack_timing.py
--runs 8` from the archive build on an idle PC; see below).

**Where the archive build is.** Branch `scott/pack-archives-exp`, commit 546becf, not for merge. It holds the `build_pwa.py`
archive build, the generated `sw.js`, `qa/pwa/pack_timing.py` and the archive tests; the archives themselves are not committed
(run `build_pwa.py` there to write them).

**Which number players see.**
- Live GitHub Pages answers `Cache-Control: max-age=600` with an ETag and Last-Modified, and negotiates HTTP/2 (Fact, checked
  2026-12-23: response headers of `src/data/ep8/index.js`, ALPN `h2`).
- So a module the page fetches is read from the HTTP cache by its `import()` (the Pages-like server's behaviour), and its
  requests share one multiplexed connection, not six (Inference, from the headers above; not measured on Pages).
- The standard server's double download (`no-cache` and no validator on gzipped text) does not happen to players (Inference,
  from the headers above). Its 8.42 s is a test-server number; Load8's Pages-like 6.17 s is the closer one.
- HTTP/2 should make the request count matter less than on either local HTTP/1.1 server, so players are likely at or under the
  Pages-like number (Inference; not measured: no local HTTP/2 server). The check that settles it: time the cold entry against the
  live site (read only, a fresh profile, the same profile and save) and compare with the Pages-like server in the same session.
- What still costs the cold entry on any server (Fact, from the traces above and Load8): the chain registers one pack at a time
  and each pack's art starts only after its register, so each step from ep4 to ep8 costs about 0.7 to 1.3 s whatever the code
  transport; and on a first visit the worker's precache (348 files) shares the line with the entry. Those, not the module count,
  are the next places to look.

## The worldmap pack (2026-11-11, issue #97, WORLD_MAP_PLAN wave 2)

`worldmap` (prefix `worldmap_`, entry `src/data/worldmap/index.js`, asset fragment `assets/worldmap_manifest.json`, no audio
pack, cap 0.3 MB; about 0.04 MB on the wire) holds the world map: `src/data/worldmap/` (`data.js` the places, regions and the
flag reading, `layout.js` generated, `scene.js` the map screen, `field.js` the map stones, `index.js`),
`assets/ui/worldmap_map.png` (the painting: colour, ink and paper layers and a sprite strip), `assets/tiles/worldmap.png` and
`assets/tiles/worldmap_tiles.json` (the stone object, merged into the tile db like every fragment). The art is built by
`tools/art/worldmap/build_worldmap.py`. Not hard, `touches: []`: no map module is patched; the stones join a map's entities at
run time (the field's `glass.reset` seam, as Episode 4 attaches). Always enabled (its row in `packs.js` is the switch, so no
`live.js`); wanted from `ep1_complete`, exactly when the field menu shows its Map row.

- **Nothing is written to a save.** What the map shows is derived on every read from flags every save already has, so old saves
  of every episode open the right map and `SAVE_VERSION` does not move.
- **Core seams:** the table row in `packs.js` (+37 B gzipped) and the Map row in `src/scenes/menu.js` (+165 B gzipped after
  moving the header's touch-layout prose to `docs/UI.md`, which paid about 210 B of it). The pre-tap load went from 2,448,126
  to 2,448,328 wire bytes (+202).
- **Offline:** `qa/pwa/offline_reload.py` brings the pack up with ep6 on the returning visit and requires `ensurePack('worldmap')`
  to resolve from the cache after the cut (whenever the target's `pack_files.json` lists it); `pwa.py --only packoffline`
  covers it with every other pack.

### Travel (2026-11-11, issue #103, WORLD_MAP_PLAN wave 3)

`src/data/worldmap/travel.js`, in the same pack (nothing new at startup: no core file changed, `sw.js` kept its version).
Confirm on a town in the map's list travels there; the rules are Scott's defaults of 2026-11-11.

- **Destinations** (`destinations`): visited towns only (`data.js` `TOWN_MAP`, the map each town's stones stand on), never a
  road or a dungeon floor. A town only heard of stays disabled; the town the party stands on says "You are already here."
- **Arrival** (`arrivalOf`, `data.js` `STONES[*].at`): the open cell beside the town's gate stone (a dock or ferry stone when
  the trip's last leg is by sea or air), facing away from it, with two open cells behind it: the field lines the followers up
  before the stones join the map, so their trail must not cross a stone. Thornfold (`x1_downs`) has its own stone now.
- **Route** (`routeOf`): along `WAYS` (the roads, the sea lane by Yara's ship, the Airstair), or one straight leg by the
  Kestrel once Episode 6 opened it (`aeris_came` or `library_reached`). 2 to 3 s by length; Reduce motion: a cut and a
  0.6 s hold. Free, no battles.
- **Packs** (`packsFor`, `readyPacks`): the arrival map's prefixed pack, any pack that patches it and that the save wants,
  `tier` for a Fine Print save (its shop rows), and every hard pack above those (the #96 chain). They start when the trip
  starts; opening the map warms every open town's packs at idle and resting 300 ms on a row starts that town's (never while
  the browser is offline). A pack that fails (not cached, network down) or is still loading at 8 s cancels the trip: the
  party stays and the info box says "That road is not ready yet. Try again with a connection." (plan 5.2 item 5).
- **Guard rails** (`blockOf`): no travel during a scene or the cold open, while the field loads or warps, in a dungeon from
  the menu row (the map is view only there; stones stand only in towns), in a Deep Stacks run, or aboard the ship
  mid-crossing (`ep5_ship`: the story's own crossing, plan 2.3 item 5). There is no Kestrel deck map in Episodes 1 to 6;
  Episode 7's deck gets a stone, or an `ABOARD` entry if it is a crossing.
- **Arrival** (`arrive`): one fade, the map screen and the menu popped, then the field's own `loadMap` as a landmark: music,
  the banner, the safe point and the autosave (to `game.autosaveSlot`, never another run's slot) are those of any map
  change. No flag or quest is written.
- **Tests:** `qa/worldmap/travel.test.mjs` (node); `qa/realplay/worldmap.py` (real keys and touch: Valewyn to Willowmere
  and back, the offline refusal; desktop, phone, portrait).

## Fetch every hard pack at once (2026-11-11, issue #96, world map wave 1)

`ensurePack(id)` of a hard pack first calls `ensurePack` for every hard pack listed above it in `PACKS` (ep6 starts ep5, ep4
and ep3), so one call fetches the whole chain at once; the entries still register in order (each awaits the one before, as
above). The table order of the hard packs is therefore the chain order (`qa/core/pack_ensure.test.mjs`). Packs that load at
once share one in-flight `assets/pack_files.json` fetch (it is fetched fresh once that settles). The #57 cache skip, the
side-pack hold, the retries and #63's refetch are unchanged. Pre-tap load +188 gzipped bytes (2,448,126 to 2,448,314).

Measured (`qa/ui/ep6_saves_headless.py` timing, GPU on, phone profile, three runs each, cold / warm in s):
CPU x4 before 9.47 to 9.73 / 2.07 to 2.23, after 9.25 to 9.67 / 2.11 to 2.36; CPU x1 before 8.48 to 8.94 / 1.12 to 1.17,
after 8.56 to 8.64 / 1.15 to 1.59. All four packs' code now starts within 70 ms (before: ep5, ep6, ep3, ep4 over 1.8 s), but
the entry is not faster: it is held by the shared 10 Mbps line. The entry starts about 3.4 MB of audio (one 2.36 MB mp3, 17
sfx) at the same moment, `pack_files.json` (1.9 KB) arrives about 2.7 s after the entry behind it, and the ep4 pack's own
load (about 7.2 s cold, import and register one module at a time) is the critical path.
