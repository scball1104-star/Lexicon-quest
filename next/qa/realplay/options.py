"""Config rows that change play, by real input, checked where the player meets them (not only in the settings object):

  battle cursor   Config > Battle cursor > Attack: after a Defend the next turn's menu opens on Attack; back to Last used: it
                  opens on Defend.
  reduce motion   a device that asks for reduced motion: the game follows it; the player turns it Off in Config, the page is
                  reloaded and it stays Off; Reset to defaults (with its question) hands it back to the device.
  text speed      Config > Text speed to the slowest, a Talk box types out; to Instant, the next box is whole at once.
  touch back on   (phone) Touch controls > Off hides them; the finger that brings them back on the glass does not also act on
                  the Config row under it; with the controls back, the d-pad sets Auto; a reload keeps them.

The start point is the menus.py field (Episode 4, the flood road). Every action after it is a real key or finger.

    python next/qa/realplay/options.py                 desktop keys, then phone touch
    python next/qa/realplay/options.py --device phone --only touch

run.py takes this module (SEQUENCES / TOUCH_ONLY).
"""
import argparse
import pathlib
import sys
import traceback

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from driver import GUARD_JS, Play, Stuck  # noqa: E402
from menus import field, free, menu_cmd, mode, open_menu, settle  # noqa: E402

SETTINGS = "JSON.parse(localStorage.getItem('lq-next-settings') || '{}')"


def open_config(p):
    open_menu(p)
    p.check(menu_cmd(p, 'config'), 'the cursor reaches Config')
    p.act('confirm')
    p.until("LQ_DEBUG.scene() === 'config' && !LQ_ENGINE.scene.busy", 'Config opens', 6)


def to_row(p, key):
    for _ in range(20):
        if p.ss()['key'] == key:
            return True
        p.act('down')
    return p.check(False, f'the Config row {key} is reached', p.ss())


def set_choice(p, key, value, label):
    """Left/right on the row (keys or the d-pad) until it shows `value`."""
    to_row(p, key)
    for _ in range(6):
        if p.js(f"LQ_ENGINE.settings.{key}") == value:
            break
        p.act('right')
    return p.check(p.js(f"LQ_ENGINE.settings.{key}") == value, label, p.js(f"LQ_ENGINE.settings.{key}"))


def close_config(p):
    p.act('cancel')
    p.until("LQ_DEBUG.scene() === 'menu'", 'Config closes', 6)
    p.frames(3)
    p.act('cancel')
    p.until("LQ_DEBUG.scene() === 'field'", 'the menu closes', 6)
    p.frames(6)


def reload(p, reduce=None):
    """The page reloaded (a closed app opened again), storage kept; `reduce` sets the device's motion preference first."""
    if reduce is not None:
        p.page.emulate_media(reduced_motion='reduce' if reduce else 'no-preference')
    p.page.reload(wait_until='load')
    p.page.wait_for_function('window.LQ_DEBUG && true', timeout=30000)
    p.page.evaluate('Promise.race([LQ_DEBUG.ready(), new Promise((_, no) => setTimeout(() => no(new Error("ready timeout")), 30000))])')
    p.page.evaluate(GUARD_JS)
    p.page.evaluate(f'LQ_DEBUG.setSpeed({p.speed})')
    p.frames(4)


# ---------------------------------------------------------------------------------------------------------------- battle cursor
def defend_then_menu(p):
    """A fight; the first member Defends by real input; the index the root menu opens on at that member's next turn."""
    from battle import cursor_to, wait_turn, over
    p.js("LQ_DEBUG.battle('e4r_first', { seed: 7, canFlee: true, gameover: false })")
    d = wait_turn(p, timeout=30)
    who = d['current']
    p.check(cursor_to(p, 'defend'), 'the cursor reaches Defend')
    p.act('confirm')
    for _ in range(12):
        d = wait_turn(p, timeout=30)
        if over(p):
            return None
        if d['current'] == who:
            return d['menuItems'][d['menuIndex']]
        p.check(cursor_to(p, 'defend'), 'the cursor reaches Defend')
        p.act('confirm')
    return None


def leave_battle(p):
    """Flee by the menu (a real Flee), else wait out the fight; then back to a free field."""
    from battle import cursor_to, over, wait_turn
    import time
    t0 = time.time()
    while p.scene() == 'battle' and time.time() - t0 < 60:
        if over(p):
            if p.battle().get('phase') == 'rewards':
                p.act('confirm')
            p.frames(10)
            continue
        wait_turn(p, timeout=30)
        if over(p):
            continue
        d = p.battle()
        if p.touch and (d.get('helpBtns') or {}).get('flee'):
            p.tap_rect(d['helpBtns']['flee'])     # the first tap arms FLEE, the second flees
            p.frames(3)
            p.tap_rect(d['helpBtns']['flee'])
        elif 'flee' in d.get('menuItems', []) and cursor_to(p, 'flee'):
            p.act('confirm')
        p.frames(20)
    settle(p)


def battle_cursor(p):
    field(p)
    open_config(p)
    set_choice(p, 'battleCursor', 'attack', 'Battle cursor turns to Attack')
    close_config(p)
    first = defend_then_menu(p)
    p.shot('options-cursor-attack')
    p.check(first == 'attack', 'with Attack, the next turn opens on Attack after a Defend', first)
    leave_battle(p)
    open_config(p)
    set_choice(p, 'battleCursor', 'last', 'Battle cursor turns back to Last used')
    close_config(p)
    again = defend_then_menu(p)
    p.shot('options-cursor-last')
    p.check(again == 'defend', 'with Last used, the next turn opens on Defend after a Defend', again)
    leave_battle(p)


# ---------------------------------------------------------------------------------------------------------------- reduce motion
def reduce_motion(p):
    field(p)
    p.js("(() => { const s = JSON.parse(localStorage.getItem('lq-next-settings') || '{}'); delete s.reduceMotion; delete s.reduceMotionSet; localStorage.setItem('lq-next-settings', JSON.stringify(s)); })()")
    reload(p, reduce=True)
    p.check(p.js("LQ_ENGINE.settings.reduceMotion") is True, 'a device that asks for reduced motion gets it', p.js("LQ_ENGINE.settings.reduceMotion"))
    field(p)
    open_config(p)
    to_row(p, 'reduceMotion')
    p.act('right')
    p.check(p.js("LQ_ENGINE.settings.reduceMotion") is False, 'Right turns Reduce motion Off', p.js("LQ_ENGINE.settings.reduceMotion"))
    p.shot('options-reduce-off')
    close_config(p)
    p.check(p.js("LQ_ENGINE.renderer.settings.reduceMotion") is False, 'the renderer sees Reduce motion Off', '')
    reload(p, reduce=True)
    p.check(p.js("LQ_ENGINE.settings.reduceMotion") is False, 'the choice outlives a reload on a reduced-motion device', p.js(SETTINGS))
    # Reset to defaults gives it back to the device
    field(p)
    open_config(p)
    to_row(p, 'reset')
    p.act('confirm')
    p.until("LQ_DEBUG.scene() === 'choice'", 'Reset asks', 6)
    p.frames(8)
    p.act('confirm')
    p.until("LQ_DEBUG.scene() === 'config' && !LQ_ENGINE.scene.busy", 'Reset returns to Config', 6)
    p.check(p.js("LQ_ENGINE.settings.reduceMotion") is True, 'Reset follows the device again', p.js("LQ_ENGINE.settings.reduceMotion"))
    close_config(p)
    reload(p, reduce=False)
    p.check(p.js("LQ_ENGINE.settings.reduceMotion") is False, 'after Reset the device decides at the next start', p.js(SETTINGS))
    p.page.emulate_media(reduced_motion='no-preference')


# ---------------------------------------------------------------------------------------------------------------- text speed
def talk_box(p):
    """Menu > Talk: the first box, `n` frames after it opens: (shown characters, full length)."""
    open_menu(p)
    p.check(menu_cmd(p, 'talk'), 'the cursor reaches Talk')
    p.act('confirm')
    p.until("LQ_DEBUG.scene() === 'dialog'", 'Talk opens a box', 8)


def typed(p):
    return p.js("(() => { const s = LQ_ENGINE.scene; const d = s.debugState ? s.debugState() : {}; return [d.shown, d.total, !d.typing && d.shown >= d.total]; })()")


def text_speed(p):
    field(p)
    open_config(p)
    to_row(p, 'textSpeed')
    for _ in range(5):
        if p.js("LQ_ENGINE.settings.textSpeed") == 1:
            break
        p.act('left')
    p.check(p.js("LQ_ENGINE.settings.textSpeed") == 1, 'Text speed reaches the slowest', p.js("LQ_ENGINE.settings.textSpeed"))
    close_config(p)
    talk_box(p)
    p.frames(3)
    slow = typed(p)
    p.shot('options-text-slow')
    p.check(not slow[2], 'at the slowest a box is still typing after 3 frames', slow)
    for _ in range(30):
        if p.scene() != 'dialog':
            break
        p.frames(8)
        p.act('confirm')
    p.until("LQ_DEBUG.scene() === 'menu' && LQ_ENGINE.scene.mode === 'commands'", 'Talk returns', 10)
    p.act('cancel')
    p.until("LQ_DEBUG.scene() === 'field'", 'the menu closes', 6)
    open_config(p)
    to_row(p, 'textSpeed')
    for _ in range(5):
        if p.js("LQ_ENGINE.settings.textSpeed") == 4:
            break
        p.act('right')
    p.check(p.js("LQ_ENGINE.settings.textSpeed") == 4, 'Text speed reaches Instant', p.js("LQ_ENGINE.settings.textSpeed"))
    close_config(p)
    talk_box(p)
    p.frames(3)
    fast = typed(p)
    p.shot('options-text-instant')
    p.check(fast[2], 'at Instant the box is whole after 3 frames', fast)
    for _ in range(30):
        if p.scene() != 'dialog':
            break
        p.frames(8)
        p.act('confirm')


# ---------------------------------------------------------------------------------------------------------------- touch on a phone
def touch_back_on(p):
    if not p.touch:
        return
    field(p)
    open_config(p)
    to_row(p, 'touchControls')
    p.act('right')
    p.act('right')
    p.check(p.js("LQ_ENGINE.settings.touchControls") == 'off', 'the d-pad turns Touch controls to Off', p.js("LQ_ENGINE.settings.touchControls"))
    p.frames(4)
    p.check(not p.js("LQ_ENGINE.touch.visible"), 'Off hides the controls')
    p.shot('options-touch-off')
    # the finger that brings them back, on the glass away from any row (a tap on a row is a tap on that row: canvas taps play
    # the game with the overlay hidden, so the gate must not eat them)
    before = p.js("({ ...LQ_ENGINE.settings })")
    idx0 = p.ss()['index']
    v = p.js('LQ_DEBUG.view()')
    p._touch('touchStart', 8, v['cssY'] + 8)
    p.frames(3)
    p._touch('touchEnd', 8, v['cssY'] + 8)
    p.frames(6)
    p.check(p.js("LQ_ENGINE.touch.visible"), 'a touch on the glass brings the controls back')
    after = p.js("({ ...LQ_ENGINE.settings })")
    changed = {k: (before.get(k), after.get(k)) for k in set(before) | set(after) if before.get(k) != after.get(k)}
    p.check(not changed, 'the touch that brings them back changes no setting', changed)
    p.check(p.ss()['index'] == idx0, 'nor moves the Config cursor', (idx0, p.ss()['index']))
    p.check(p.scene() == 'config', 'nor closes Config', p.lite()['scenes'])
    p.shot('options-touch-back')
    # with the controls back, the d-pad sets Auto
    to_row(p, 'touchControls')
    p.act('right')
    p.check(p.js("LQ_ENGINE.settings.touchControls") == 'auto', 'the d-pad turns Touch controls to Auto', p.js("LQ_ENGINE.settings.touchControls"))
    p.check(p.js("LQ_ENGINE.touch.visible"), 'Auto on a phone shows the controls')
    close_config(p)
    reload(p)
    p.check(p.js("LQ_ENGINE.touch.visible"), 'after a reload the controls are on screen', p.js(SETTINGS).get('touchControls'))


SEQUENCES = [('battle cursor', battle_cursor), ('reduce motion', reduce_motion), ('text speed', text_speed)]
TOUCH_ONLY = [('touch back on', touch_back_on)]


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
