"""A vow at a rest point by real input (docs/VOWS.md): the Regent's Hall hand-bell in Valewyn, Rest, "Take a vow?", Walk the
road, Take the vow; a running step ends it (Shift held on desktop, the RUN toggle on a phone); the next rest says so; the vow
taken again, a fight won at a walk, the next rest keeps it and pays mastery.

The start point is set up: the Episode 4 quick start in the Regent's Hall past its scene, beside the bell. Every action after
it is a real key or finger, except the one fight a kept vow needs (a vow with no battle under it rides on, unpaid): that fight
is started by LQ_DEBUG.battle as a set-up and played by Auto and the rewards by confirm.

    python next/qa/realplay/vows.py                 desktop keys, then phone touch

run.py takes this module (SEQUENCES).
"""
import argparse
import pathlib
import sys
import time
import traceback

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from driver import KEY_FOR, Play, Stuck  # noqa: E402
from ep4field import DIRV, leader, place, step  # noqa: E402
from menus import free, menu_cmd, open_menu  # noqa: E402

HALL = ['ep4_started', 'ep4_morning_done', 'ep4_opening_done', 'saw_valewyn', 'first_fight_done', 'e4_first_fight_done', 'vw_arrived', 'met_regent']
VOW = "(() => { const g = LQ_ENGINE.game; return g.vow ? { id: g.vow.id, state: g.vow.state, by: g.vow.brokenBy } : null; })()"
DIALOG = "(() => { const s = LQ_ENGINE.scene; return s && s.name === 'dialog' ? { ...s.debugState(), text: s.text } : null; })()"


def boxes_until(p, want, pick=None, timeout=40):
    """Read boxes with confirm until a box whose text holds `want` is up; then choose `pick` (a label) if given. Returns the box."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        d = p.js(DIALOG)
        if d and d.get('readyIn', 0) <= 0 and not d.get('typing'):
            text = d.get('text') or ''
            if want in text:
                if pick is None:
                    return d
                ch = d.get('choices') or []
                if pick in ch:
                    i = ch.index(pick)
                    p.frames(8)
                    for _ in range(len(ch) + 2):
                        cur = p.js(DIALOG)
                        if cur['choiceIndex'] == i:
                            break
                        p.act('down' if i > cur['choiceIndex'] else 'up')
                    p.act('confirm')
                    p.frames(4)
                    return d
            p.act('confirm')
        elif p.scene() == 'choice':
            p.frames(8)
            p.act('confirm')
        p.frames(4)
    p.check(False, f'a box saying "{want}"', p.js(DIALOG))
    return None


def ring_bell(p):
    """Face the bell (12, 11) from (12, 10) and confirm."""
    l = leader(p)
    if (l['x'], l['y']) != (12, 10):
        from stacks import walk_to
        walk_to(p, 12, 10, 'the bell')
    if leader(p)['dir'] != 'down':
        p.act('down')
        p.frames(3)
    p.act('confirm')
    p.until("LQ_DEBUG.scene() === 'dialog'", 'the bell speaks', 8)


def rest_and_take(p, vow_name):
    boxes_until(p, 'Rest here?', 'Rest')
    boxes_until(p, 'Take a vow?', vow_name)
    boxes_until(p, 'Walk every step', 'Take the vow')
    boxes_until(p, 'Record your journey', 'Not now')
    p.until("(() => { const f = LQ_ENGINE.scene; return f.name === 'field' && !f.inputLocked && !(f.cutscene && f.cutscene.running); })()", 'the rest ends', 15)


def open_dir(p):
    """A direction the party can step and come back from (read, not acted)."""
    return p.js("""(() => { const f = LQ_ENGINE.scene, L = f.leader; const V = { left: [-1, 0], right: [1, 0], up: [0, -1], down: [0, 1] };
      for (const d of ['left', 'right', 'down', 'up']) { const [dx, dy] = V[d]; if (f.canStep(L, L.tx, L.ty, L.tx + dx, L.ty + dy, d) === true) return d; } return null; })()""")


BACK = {'left': 'right', 'right': 'left', 'up': 'down', 'down': 'up'}


def pace(p):
    """One step out and one back, at a walk."""
    d = open_dir(p)
    p.check(d, 'the party has room to step', leader(p))
    step(p, d)
    step(p, BACK[d])


def run_steps(p, d, n):
    """`n` tiles in `d` with Run on: Shift held (desktop), the RUN toggle (phone)."""
    if p.touch:
        p.press_control('run')
        p.frames(3)
    else:
        p.page.keyboard.down(KEY_FOR['run'])
    try:
        from stacks import hold_run
        hold_run(p, d, n)     # game time slowed while held: a running step is too quick to stop on a tile at full speed
    finally:
        if p.touch:
            p.press_control('run')
        else:
            p.page.keyboard.up(KEY_FOR['run'])
    p.frames(4)


def walk_road(p):
    place(p, 'ep4_vw_palace', 12, 10, 'down', HALL)
    p.js("LQ_DEBUG.settings({ alwaysRun: false })")
    p.check(free(p), 'the hall is free', p.lite()['scenes'])
    ring_bell(p)
    rest_and_take(p, 'Walk the road')
    p.shot('vows-taken')
    v = p.js(VOW)
    p.check(v and v['id'] == 'walk' and v['state'] == 'active', 'Walk the road is carried', v)
    # walking keeps it
    pace(p)
    p.check(p.js(VOW)['state'] == 'active', 'walking keeps the vow', p.js(VOW))
    # the menu shows it
    open_menu(p)
    p.shot('vows-menu')
    p.act('cancel')
    p.until("LQ_DEBUG.scene() === 'field'", 'the menu closes', 6)
    # one running step ends it
    d = open_dir(p)
    run_steps(p, d, 1)
    v = p.js(VOW)
    p.shot('vows-ran')
    p.check(v and v['state'] == 'broken' and v['by'] == 'run', 'a running step ends the vow', v)
    run_steps(p, BACK[d], 1)
    # the next rest says it ended, then offers again
    ring_bell(p)
    boxes_until(p, 'Rest here?', 'Rest')
    d = boxes_until(p, 'Take a vow?')
    p.check(p.js(VOW) is None, 'the rest settles the broken vow', p.js(VOW))
    boxes_until(p, 'Take a vow?', 'No vow')
    boxes_until(p, 'Record your journey', 'Not now')
    p.until("(() => { const f = LQ_ENGINE.scene; return f.name === 'field' && !f.inputLocked; })()", 'the rest ends', 15)
    p.check(p.js(VOW) is None, 'No vow takes none', p.js(VOW))


def kept_vow(p):
    """Walk the road taken at the bell, one fight won without a running step, the bell again: kept, mastery paid."""
    place(p, 'ep4_vw_palace', 12, 10, 'down', HALL)
    p.js("LQ_DEBUG.settings({ alwaysRun: false, autoBattle: true })")
    ring_bell(p)
    rest_and_take(p, 'Walk the road')
    m0 = p.js("LQ_ENGINE.game.party[0].mastery ? { ...LQ_ENGINE.game.party[0].mastery } : {}")
    b0 = p.js("(LQ_ENGINE.game.counters || {}).battles || 0")
    # a fight: the party's step into a set-up foe, by a real walk (set-up: the encounter starts where the party stands)
    p.js("LQ_DEBUG.battle('e4r_first', { seed: 7, canFlee: false, gameover: false })")
    t0 = time.time()
    while time.time() - t0 < 90:
        if p.scene() == 'field' and free(p):
            break
        if p.scene() == 'battle' and p.battle().get('phase') == 'rewards':
            p.act('confirm')
        elif p.scene() in ('dialog', 'choice'):
            p.frames(8)
            p.act('confirm')
        p.frames(10)
    p.check(p.js("(LQ_ENGINE.game.counters || {}).battles || 0") > b0, 'a fight was won under the vow')
    p.check(p.js(VOW)['state'] == 'active', 'a fight at a walk keeps the vow', p.js(VOW))
    ring_bell(p)
    boxes_until(p, 'Rest here?', 'Rest')
    d = boxes_until(p, 'kept', None, timeout=20) or {}
    p.shot('vows-kept')
    m1 = p.js("LQ_ENGINE.game.party[0].mastery ? { ...LQ_ENGINE.game.party[0].mastery } : {}")
    p.check(sum(m1.values()) > sum(m0.values()), 'the kept vow pays mastery to the hero', (m0, m1))
    p.check(p.js("(LQ_ENGINE.game.vowsKept || []).length") == 1, 'the kept vow is recorded once', p.js("LQ_ENGINE.game.vowsKept"))
    boxes_until(p, 'Take a vow?', 'No vow')
    boxes_until(p, 'Record your journey', 'Not now')


SEQUENCES = [('vow walk the road', walk_road), ('vow kept', kept_vow)]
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
                p.boot('&pack=ep4')
                status = 'ok'
                try:
                    fn(p)
                except Stuck as e:
                    status = f'STUCK {e}'
                except Exception:  # noqa: BLE001
                    status = 'ERROR ' + traceback.format_exc()[-3000:]
                fails = [c for c in p.checks[n0:] if not c['ok']]
                errs = p.errors + p.engine_errors()
                calls = p.guard_calls()
                if status == 'ok' and (fails or errs or calls):
                    status = 'FAIL'
                bad += status != 'ok'
                print(f'{status[:3000]:<6} {dev} {name} {len(p.checks) - n0} checks', flush=True)
                for c in fails:
                    print('   ', c['label'], c['detail'][:200])
                for e in (errs + calls)[:6]:
                    print('   ', str(e)[:300])
        finally:
            p.close()
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
