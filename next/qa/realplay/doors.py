"""Doors and stairs with the direction still held: the party takes one, lands, and waits for a fresh press.

Found by this hunt (2026-12-23): on the keep's F2 a held Up took the stairs to F3, landed one cell below F3's stairs down,
and the same held Up walked straight into them, F2, F3, F2, F3, until the key came up. The library trapdoor did it once
(the hall's stair back up is one cell above the landing). qa/world/door_hold.test.mjs pins the rule headless.
"""
import sys

from driver import KEY_FOR
from ep4field import PLACE as EP4_PLACE, leader, settle_all
from menus import settle

WATCH = """() => {
  window.__maps = [LQ_ENGINE.game.map];
  if (window.__watch) cancelAnimationFrame(window.__watch);
  const tick = () => { const m = LQ_ENGINE.game && LQ_ENGINE.game.map; if (m && m !== window.__maps[window.__maps.length - 1]) window.__maps.push(m); window.__watch = requestAnimationFrame(tick); };
  tick();
  return LQ_ENGINE.frame;
}"""
FIELD_QUIET = ("(() => { const f = LQ_ENGINE.scene; return LQ_DEBUG.scene() === 'field' && !LQ_ENGINE.transition && !f.loading && !f.pendingWarp"
               " && !f.inputLocked && !f.leader.moving; })()")


def _dpad_point(p, d):
    box = p.control_box('dpad')
    dx, dy = {'up': (0, -1), 'down': (0, 1), 'left': (-1, 0), 'right': (1, 0)}[d]
    return box['x'] + box['width'] / 2 + dx * box['width'] * 0.33, box['y'] + box['height'] / 2 + dy * box['width'] * 0.33


def held_for(p, d, frames):
    """Hold d with this device's own control for this many game frames (counted by the engine, not the clock), then let go."""
    start = p.js(WATCH)
    if p.touch:
        x, y = _dpad_point(p, d)
        p._touch('touchStart', x, y)
    else:
        p.page.keyboard.down(KEY_FOR[d])
    try:
        p.page.wait_for_function(f'LQ_ENGINE.frame >= {start + frames}', timeout=120000, polling=50)
    finally:
        if p.touch:
            p._touch('touchEnd')
        else:
            p.page.keyboard.up(KEY_FOR[d])
    p.until(FIELD_QUIET, 'the field settles', 20)
    p.frames(4)
    return p.js('window.__maps.slice()')


def keep_stairs(p):
    """The keep, F2 up to F3 with Up held for four seconds of game time: one trip, the party waits below F3's stairs down.
    Let go and press Up again: down to F2 on purpose."""
    p.js(EP4_PLACE, ['ep4_keep_f2', 20, 16, 'up', ['barrister_defeated', 'keep_f2_done', 'keep_f3_arrived']])
    p.until("LQ_DEBUG.scene() === 'field' && !LQ_ENGINE.transition && !!LQ_ENGINE.scene.map && !LQ_ENGINE.scene.loading", 'the keep F2', 60)
    # every bark heard (setup, as stacks.PLACE does): F3's first-visit line would stop the walk, and it is not what this tests
    p.js("async () => { const { BARKS } = await import('./src/data/text.js'); const g = LQ_ENGINE.game; for (const k of Object.keys(BARKS)) g.counters['bark:' + k] = 1; }")
    p.frames(20)
    settle(p)
    settle_all(p)
    p.until(FIELD_QUIET, 'the keep F2 is free', 20)
    stairs = p.js("(() => { const f = LQ_ENGINE.stack.find((x) => x.name === 'field'), e = f && f.entities.get('stairs_f3'); return e ? { x: e.x, y: e.y, present: e.present } : null; })()")
    if not p.check(stairs and stairs['present'], 'the stairs to F3 are open', stairs):
        return
    seen = held_for(p, 'up', 240)
    at = leader(p)
    p.shot('doors-keep-held')
    p.check(seen == ['ep4_keep_f2', 'ep4_keep_f3'], 'Up held: one trip up, never back down', seen)
    p.check(at and (at['x'], at['y']) == (17, 12), 'the party waits where it landed, below the stairs down', at)
    seen = held_for(p, 'up', 60)
    p.check(seen == ['ep4_keep_f3', 'ep4_keep_f2'], 'a fresh press of Up takes the stairs down', seen)
    at = leader(p)
    p.check(at and (at['x'], at['y']) == (20, 15), 'back on F2 below its stairs up', at)


def library_trapdoor(p):
    """The library's trapdoor with Up held: the Deep Stacks' hall, and the party stays there (its stair up is one cell above)."""
    import stacks
    p.js(stacks.PLACE)
    p.until("LQ_PACKS.packReady('cave') && !!LQ_ENGINE.cave", 'the cave pack', 40)
    stacks.on_map(p, 'library', 'the library', 30)
    p.frames(10)
    stacks.play_through(p)
    seen = held_for(p, 'up', 200)
    at = leader(p)
    p.check(seen == ['library', 'cave_landing0'], 'Up held: down the trapdoor once, not back up', seen)
    p.check(at and (at['x'], at['y']) == (5, 5), 'the party waits at the hall arrival', at)
    p.shot('doors-trapdoor-held')


SEQUENCES = [('held keep stairs', keep_stairs), ('held library trapdoor', library_trapdoor)]
TOUCH_ONLY = []


def main():
    import argparse
    import traceback
    from driver import Play, Stuck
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
                p.boot('&pack=ep4')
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
