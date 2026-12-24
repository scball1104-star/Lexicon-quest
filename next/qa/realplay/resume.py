"""A mid-episode save made from the menu, the page closed, and the game reopened from the PLAIN address a player has (no
?pack= forcing): the title's Continue, the record, the field on the episode's map, its pack loaded on demand, then a real step.

The start point is set up: Episode N's quick start (its pack forced only for this) standing on its start map, an older record
of another run in Record 1. Every action after that is a real key (desktop) or finger (phone): the menu, Save, Record 2, the
reload, Continue, Record 2, a step. Checks: Save wrote Record 2 only (never the autosave, never Record 1); after the reload the
title offers Continue; the record loads onto the same map and cell with the episode's flags; the pack is ready, the map drawn
(no fallback field, no pack-failed toast), the party takes a step; no console or engine error.

    python next/qa/realplay/resume.py                  desktop keys, then phone touch
    python next/qa/realplay/resume.py --device phone --only 8

run.py takes this module (SEQUENCES).
"""
import argparse
import pathlib
import sys
import traceback

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from driver import Play, Stuck  # noqa: E402
from ep4field import leader, step  # noqa: E402
from menus import free, menu_cmd, open_menu, settle  # noqa: E402

PLACE = """async ([ep, other]) => {
  const name = ep === 3 ? 'newGameEp3' : 'newGameEp' + ep;
  const t0 = Date.now();
  while (!(LQ_DEBUG.commands && LQ_DEBUG.commands().includes(name))) {
    if (Date.now() - t0 > 120000) throw new Error(name + ' never registered');
    await new Promise((ok) => setTimeout(ok, 50));
  }
  if (other) localStorage.setItem('lq-next-slot-1', other);
  await LQ_DEBUG[name]('Arden', { slot: 0, scene: 'none' });
  const g = LQ_ENGINE.game;
  const { BARKS } = await import('./src/data/text.js'); for (const k of Object.keys(BARKS)) g.counters['bark:' + k] = 1;
  LQ_DEBUG.settings({ textSpeed: 4, autoBattle: true, battleSpeed: 2, equipPrompts: false, rotateHintSeen: true });
  LQ_ENGINE.reset('field');
  return { map: g.map, pos: g.pos, slot: g.slot };
}"""
OTHER = """(() => JSON.stringify({ v: 1, savedAt: '2026-01-01T00:00:00.000Z', meta: { name: 'Other', level: 3, map: 'willowmere', playtime: 60 },
  data: null }))()"""
SLOT = "(n) => localStorage.getItem('lq-next-slot-' + n)"
FIELD_AT = ("(() => { const f = LQ_ENGINE.scene; if (!f || f.name !== 'field' || !f.leader || !f.map) return null;"
            " return { map: f.mapId, x: f.leader.tx, y: f.leader.ty, loading: !!f.loading, fallback: !!(f.map && f.map.fallback) }; })()")
PACK = {3: 'ep3', 5: 'ep5', 6: 'ep6', 7: 'ep7', 8: 'ep8'}
QUERY = {3: '&pack=ep3', 5: '&pack=ep4,ep5', 6: '&pack=ep5,ep6', 7: '&pack=ep6,ep7', 8: '&pack=ep7,ep8'}


def save_to_record_2(p):
    open_menu(p)
    p.check(menu_cmd(p, 'save'), 'the cursor reaches Save')
    p.act('confirm')
    p.until("LQ_DEBUG.scene() === 'loadGame' && !LQ_ENGINE.scene.busy", 'Save opens', 8)
    for _ in range(6):
        st = p.ss()
        if st['slots'][st['index']]['slot'] == 2:
            break
        p.act('down')
    p.shot('resume-save')
    p.act('confirm')
    p.until("LQ_DEBUG.scene() === 'menu' && LQ_ENGINE.scene.mode === 'commands'", 'the save writes and returns', 10)
    p.act('cancel')
    p.until("LQ_DEBUG.scene() === 'field'", 'the menu closes', 6)


def continue_record_2(p):
    p.until("LQ_DEBUG.scene() === 'title' && !LQ_ENGINE.transition && !!LQ_ENGINE.scene.menu", 'the title after the reload', 20)
    p.frames(20)
    items = p.js("LQ_ENGINE.scene.menu.items.map(i => i.id)")
    p.check('continue' in items, 'Continue is on the title', items)
    from title import walk
    p.check(walk(p, 'continue'), 'the cursor reaches Continue', items)
    p.act('confirm')
    p.until("LQ_DEBUG.scene() === 'loadGame' && !LQ_ENGINE.scene.busy", 'Load opens', 8)
    for _ in range(6):
        st = p.ss()
        if st['slots'][st['index']]['slot'] == 2:
            break
        p.act('down')
    p.shot('resume-load')
    p.act('confirm')


def episode(ep):
    def run(p):
        p.boot(QUERY[ep])
        other = p.js(OTHER)
        at = p.js(PLACE, [ep, other])
        p.until("LQ_DEBUG.scene() === 'field' && !LQ_ENGINE.transition && !!LQ_ENGINE.scene.map && !LQ_ENGINE.scene.loading", f'the Episode {ep} field', 40)
        p.frames(20)
        settle(p, 60)
        here = p.js(FIELD_AT)
        flags = p.js("Object.keys(LQ_ENGINE.game.flags).filter(k => LQ_ENGINE.game.flags[k]).sort()")
        auto0 = p.js(SLOT, 0)
        save_to_record_2(p)
        p.check(p.js(SLOT, 2) is not None, 'Record 2 holds the save')
        p.check(p.js(SLOT, 1) == other, 'Record 1 (another run) is untouched')
        p.check(p.js(SLOT, 0) == auto0, 'the autosave slot is untouched by a menu save')
        # the app closed and opened again from the plain address
        p.boot('', keep=True)
        continue_record_2(p)
        p.until(f"(() => {{ const a = {FIELD_AT}; return !!a && !a.loading && !LQ_ENGINE.transition; }})()", f'the Episode {ep} record loads into the field', 60)
        p.frames(20)
        settle(p, 60)
        back = p.js(FIELD_AT)
        p.shot(f'resume-ep{ep}')
        p.check(back['map'] == here['map'] and (back['x'], back['y']) == (here['x'], here['y']), 'the record comes back on its map and cell', (here, back))
        p.check(not back['fallback'], 'the map is the real one, not a fallback', back)
        p.check(p.js(f"LQ_PACKS.packReady('{PACK[ep]}')"), f'the {PACK[ep]} pack loaded on demand')
        p.check(p.js("Object.keys(LQ_ENGINE.game.flags).filter(k => LQ_ENGINE.game.flags[k]).sort()") == flags, 'the flags come back as saved')
        auto = p.js("LQ_ENGINE.game.autosaveSlot")
        p.check(auto in (0, 2), 'the loaded run autosaves to its own autosave or to Record 2, never to another run', auto)
        # a real step on the loaded map
        l0 = leader(p)
        moved = False
        for d in ('down', 'up', 'left', 'right'):
            try:
                step(p, d)
            except Exception:  # noqa: BLE001  (blocked that way)
                p.frames(4)
            l1 = leader(p)
            if l1 and (l1['x'], l1['y']) != (l0['x'], l0['y']):
                moved = True
                break
        p.check(moved, 'the party walks after the load', (l0, leader(p)))
    return run


SEQUENCES = [(f'resume ep{n}', episode(n)) for n in (3, 5, 6, 7, 8)]
TOUCH_ONLY = []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--device', default='desktop,phone')
    ap.add_argument('--only', default='')
    args = ap.parse_args()
    bad = 0
    for dev in args.device.split(','):
        p = Play(dev)
        try:
            for name, fn in SEQUENCES + (TOUCH_ONLY if p.touch else []):
                if args.only and args.only not in name:
                    continue
                n0 = len(p.checks)
                p.errors.clear()
                status = 'ok'
                try:
                    fn(p)
                except Stuck as e:
                    status = f'STUCK {e}'
                except Exception:  # noqa: BLE001
                    status = 'ERROR ' + traceback.format_exc()[-800:]
                fails = [c for c in p.checks[n0:] if not c['ok']]
                errs = p.errors + p.engine_errors()
                calls = p.guard_calls()
                if status == 'ok' and (fails or errs or calls):
                    status = 'FAIL'
                bad += status != 'ok'
                print(f'{status[:400]:<6} {dev} {name} {len(p.checks) - n0} checks', flush=True)
                for c in fails:
                    print('   ', c['label'], c['detail'][:200])
                for e in (errs + calls)[:6]:
                    print('   ', str(e)[:300])
        finally:
            p.close()
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
