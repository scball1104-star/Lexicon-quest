"""The Deep Stacks by real input: the library trapdoor, the Archivist's offer, the stairs down, the Keeper's Bookmark from the
Items screen, and the title's "Resume the Deep Stacks" row after a reload.

The start point is set up (an Episode 2 quick start standing under the library trapdoor, the cave pack loaded); a Bookmark is
put in the bag once the reading has emptied it (a red chest lends one only 4% of the time). Every action after that is a real
key (desktop) or a finger on the on-screen controls (phone): one step onto the trapdoor, walk to the desk, talk, read through
the offer and choose Begin, walk B1 to its stairs and step on them, then B2's, open the menu, turn to Key Items, confirm the
Bookmark, "Close it". Then a second reading, one floor down, the page reloaded and the title's row chosen.

    python next/qa/realplay/stacks.py                  desktop keys, then phone touch
    python next/qa/realplay/stacks.py --device phone

run.py takes this module (SEQUENCES).
"""
import argparse
import pathlib
import sys
import time
import traceback

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from driver import Play, Stuck  # noqa: E402
from ep4field import leader, step  # noqa: E402
from menus import free, menu_cmd, mode, open_menu  # noqa: E402

PLACE = """async () => {
  const t0 = Date.now();
  while (!(LQ_DEBUG.commands && LQ_DEBUG.commands().includes('newGameEp2'))) {
    if (Date.now() - t0 > 60000) throw new Error('newGameEp2 never registered');
    await new Promise((ok) => setTimeout(ok, 50));
  }
  LQ_DEBUG.newGameEp2('Arden', { scene: 'none' });
  await LQ_PACKS.ensurePack('cave');
  const g = LQ_ENGINE.game;
  // a party that has already read the opening barks (a bark box is a dialog and needs no testing here)
  const { BARKS } = await import('./src/data/text.js'); for (const k of Object.keys(BARKS)) g.counters['bark:' + k] = 1;
  g.map = 'library'; g.pos = { x: 16, y: 5, dir: 'up' };
  LQ_DEBUG.settings({ textSpeed: 4, autoBattle: true, battleSpeed: 2, equipPrompts: false, rotateHintSeen: true });
  LQ_ENGINE.reset('field', { map: 'library', x: 16, y: 5, dir: 'up' });
  return true;
}"""
FIELD_QUIET = ("(() => { const f = LQ_ENGINE.scene; return !!(f && f.name === 'field' && f.map && !f.loading && !f.pendingWarp && !LQ_ENGINE.transition"
               " && !f.inputLocked && !(f.cutscene && f.cutscene.running) && !(f.leader && f.leader.moving)); })()")
CAVE = "LQ_DEBUG.state().cave"
MAP = "(() => { const f = LQ_ENGINE.stack.find(s => s.name === 'field'); return f && f.map ? f.map.id : null; })()"
STAIRS = "(() => { const f = LQ_ENGINE.scene; return f && f.map ? f.map.mark('stairs') : null; })()"


def on_map(p, map_id, label, timeout=40):
    p.until(f"{MAP} === '{map_id}' && {FIELD_QUIET}", label, timeout)


def play_through(p, timeout=90, until_map=None):
    """Dialogs and choices by confirm (the first option), a fight by Auto and the rewards by confirm, until the field is free
    (and on `until_map` when given). Every press is this device's own control."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        if free(p) and (until_map is None or p.js(MAP) == until_map):
            return True
        name = p.scene()
        if name in ('dialog', 'choice'):
            p.frames(8)    # the read guard and the choice box's opening
            p.act('confirm')
        elif name == 'battle':
            if p.battle().get('phase') == 'rewards':
                p.act('confirm')
            p.frames(10)
        else:
            p.frames(4)
    p.check(False, f'the field comes back{" on " + until_map if until_map else ""}', p.lite()['scenes'])
    return False


# A route that walks INTO a foe (that is a fight, played through) rather than around it: a foe in a one-tile corridor is not a wall.
ROUTE = """async ([x, y]) => {
  const f = LQ_ENGINE.scene, L = f.leader;
  const { findPath } = await import(new URL('src/world/pathfind.js', LQ_ENGINE.assets.base || location.href).href);
  const ok = (cx, cy, nx, ny, d) => {
    const r = f.canStep(L, cx, cy, nx, ny, d);
    if (r === true) return true;
    const o = f.actorAt(nx, ny, L);
    if (!o || o.kind !== 'enemy') return false;
    const code = f.map.codeAt(nx, ny);
    return !['solid', 'water', 'counter', 'void'].includes(code);
  };
  return findPath(ok, [L.tx, L.ty], [x, y], { maxNodes: 40000 });
}"""


def hold_run(p, d, n):
    """Hold `d` for `n` tiles with this device's own control, released as the last step starts (game time slowed for it)."""
    from ep4field import DIRV
    a = leader(p)
    want = (a['x'] + DIRV[d][0] * n, a['y'] + DIRV[d][1] * n)
    cond = (f"(() => {{ const s = LQ_ENGINE.scene, L = s && s.leader; return !L || s.name !== 'field' || !!LQ_ENGINE.transition || s.inputLocked"
            f" || (L.tx === {want[0]} && L.ty === {want[1]}); }})()")
    p.hold_until(d, cond, timeout=4 + 2.5 * n)
    p.page.wait_for_function("(() => { const s = LQ_ENGINE.scene; return !s || s.name !== 'field' || !s.leader || !s.leader.moving; })()", timeout=8000, polling=8)
    p.frames(2)


def walk_to(p, x, y, label, tries=10, into_fight=False):
    """Walk to (x, y) with real presses, a straight run at a time; a foe that touches the party is fought (Auto) and the walk
    goes on from wherever it stopped. into_fight: stop as soon as a fight begins (False back), the fight left to the caller."""
    for _ in range(tries):
        if into_fight and p.scene() == 'battle':
            return False
        play_through(p)
        l = leader(p)
        if l and (l['x'], l['y']) == (x, y):
            return True
        route = p.js(ROUTE, [x, y])
        if route is None:
            p.check(False, f'a route to {label} ({x},{y})', l)
            return False
        runs = []
        for d in route:
            if runs and runs[-1][0] == d:
                runs[-1][1] += 1
            else:
                runs.append([d, 1])
        for d, n in runs:
            try:
                hold_run(p, d, n)
            except Exception:  # noqa: BLE001  (blocked: a foe walked into the way, or a fight began)
                break
            if not free(p):
                break
        if into_fight:
            p.until(f"LQ_DEBUG.scene() === 'battle' || {FIELD_QUIET}", 'a fight or a quiet field', 15)
    l = leader(p)
    return bool(l) and (l['x'], l['y']) == (x, y)


def enter_hall(p):
    p.js(PLACE)
    p.until("LQ_PACKS.packReady('cave') && !!LQ_ENGINE.cave", 'the cave pack', 40)
    on_map(p, 'library', 'the library', 30)
    p.frames(10)
    play_through(p)
    p.check(p.js(CAVE)['hall'], 'the hall map is registered')
    ents = p.js("LQ_DEBUG.fieldState().entities")
    p.check(any(e.startswith('door:stacks_trapdoor@16,4') for e in ents), 'the trapdoor is open after Episode 1', [e for e in ents if 'stacks' in e])
    step(p, 'up')
    try:
        on_map(p, 'cave_landing0', 'one step onto the trapdoor reaches the hall', 30)
    except Stuck:
        # seen once under a loaded PC, never alone: say where the party was, then try the step again so the rest still runs
        info = {'leader': leader(p), 'map': p.js(MAP), 'scenes': p.lite()['scenes'], 'locked': p.js("!!LQ_ENGINE.scene.inputLocked"),
                'followers': p.js("LQ_ENGINE.scene.followers ? LQ_ENGINE.scene.followers.map(f => [f.tx, f.ty]) : null")}
        p.check(False, 'one step onto the trapdoor reaches the hall', info)
        print('    trapdoor miss:', info, flush=True)
        play_through(p)
        walk_to(p, 16, 5, 'under the trapdoor')
        hold_run(p, 'up', 1)
        on_map(p, 'cave_landing0', 'the trapdoor, second try', 30)
    play_through(p, until_map='cave_landing0')
    p.shot('stacks-hall')


def begin_reading(p):
    """Walk to the desk, face the Archivist, talk, choose Begin through the offer."""
    p.check(walk_to(p, 10, 10, 'the desk'), 'the party walks to the desk', leader(p))
    if leader(p)['dir'] != 'up':
        p.act('up')
        p.frames(3)
    p.act('confirm')
    p.until("LQ_DEBUG.scene() === 'dialog'", 'the Archivist talks', 8)
    p.shot('stacks-talk')
    play_through(p, timeout=120, until_map='cave_b1')
    c = p.js(CAVE)
    p.check(c['inRun'] and c['floor'] == 1, 'Begin starts a reading at B1', c)
    p.check(c['suspend'], 'the suspend save is written on B1', c)
    p.check(p.js("LQ_ENGINE.scene.floorTag ? LQ_ENGINE.scene.floorTag() : (LQ_DEBUG.fieldState() || {}).floorTag") == 'B1', 'the floor tag reads B1')


def descend(p, n_from):
    """Walk to this floor's stairs and onto them, by real presses."""
    stairs = p.js(STAIRS)
    if not p.check(stairs, f'B{n_from} has a stairs mark', stairs):
        return False
    sx, sy = stairs
    # the stairs mark is the floor tile in front of the stair door: stand there, then press into the door
    door = p.js("(() => { const f = LQ_ENGINE.scene; const d = [...f.entities.values()].find(e => e.type === 'door' && e.id === 'stairs_down'); return d ? [d.x, d.y] : null; })()")
    if not p.check(door, f'B{n_from} has its stair door', door):
        return False
    d = {(0, -1): 'up', (0, 1): 'down', (-1, 0): 'left', (1, 0): 'right'}.get((door[0] - sx, door[1] - sy))
    p.check(d, 'the stair door is beside its mark', (door, stairs))
    nxt = f'cave_b{n_from + 1}'
    for _ in range(6):
        if p.js(MAP) == nxt:
            break
        if not walk_to(p, sx, sy, f'the B{n_from} stairs'):
            continue
        try:
            hold_run(p, d, 1)
        except Exception:  # noqa: BLE001  (the warp took the field away mid-wait)
            pass
        p.until(f"{MAP} === '{nxt}' || {FIELD_QUIET}", 'the stair step', 30)
    if not p.check(p.js(MAP) == nxt, f'stepping onto the B{n_from} stairs goes down', (leader(p), stairs, door)):
        return False
    play_through(p, until_map=f'cave_b{n_from + 1}')
    c = p.js(CAVE)
    p.check(c['floor'] == n_from + 1, f'the stairs reach B{n_from + 1}', c)
    meta = p.js("(() => { const e = LQ_ENGINE.save.loadEnvelope('cave'); return e && e.meta ? e.meta.cave : null; })()")
    p.check(meta and meta['floor'] == n_from + 1, f'the suspend save follows to B{n_from + 1}', meta)
    return True


def bookmark(p):
    """Menu, Items, Key Items, the Bookmark, Close it: the reading banks and the party is back in the hall, restored."""
    before = p.js("(() => { const g = LQ_ENGINE.game; return { floor: g.cave.run.floor, readings: g.cave.record.readings }; })()")
    open_menu(p)
    menu_cmd(p, 'items')
    p.act('confirm')
    p.frames(3)
    p.check(mode(p) == 'screen', 'Items opens inside a reading', mode(p))
    if p.touch:
        p.tap(340, 14)
    else:
        p.act('pageR')
    p.frames(3)
    p.check(p.js("LQ_ENGINE.scene.screen.tab") == 1, 'Key Items inside a reading', p.js("LQ_ENGINE.scene.screen.tab"))
    rows = p.js("LQ_ENGINE.scene.screen.list.items.map(i => i.id)")
    want = rows.index('keepers_bookmark') if 'keepers_bookmark' in rows else -1
    if not p.check(want >= 0, 'the Bookmark is a Key Items row', rows):
        return
    for _ in range(len(rows) + 2):
        i = p.js("LQ_ENGINE.scene.screen.list.index")
        if i == want:
            break
        p.act('down' if want > i else 'up')
    p.shot('stacks-bookmark-row')
    p.act('confirm')
    p.until("LQ_DEBUG.scene() === 'dialog' || LQ_DEBUG.scene() === 'choice'", 'the Bookmark asks', 8)
    p.shot('stacks-bookmark-ask')
    play_through(p, timeout=120, until_map='cave_landing0')
    g = p.js("(() => { const g = LQ_ENGINE.game; return { inRun: !!(g.cave && g.cave.inRun), level: g.party[0].level, how: g.cave.lastExit && g.cave.lastExit.how, floor: g.cave.lastExit && g.cave.lastExit.floor, deepest: g.cave.record.floor }; })()")
    p.check(not g['inRun'] and g['how'] == 'bank', 'the Bookmark banks the reading', g)
    p.check(g['floor'] == before['floor'], 'the bank is at the floor the party stood on', (before, g))
    p.check(g['level'] == 9, 'the party is restored after the bank', g)
    p.check(not p.js(CAVE)['suspend'], 'the suspend save is gone after the bank')
    p.shot('stacks-banked')


def reading(p):
    """Trapdoor, Archivist, B1 to B3 by the stairs, the Bookmark."""
    enter_hall(p)
    begin_reading(p)
    p.shot('stacks-b1')
    p.js("LQ_DEBUG.give('keepers_bookmark', 1)")    # set-up: a reading starts with empty hands
    for n in (1, 2):
        if not descend(p, n):
            return
    p.shot('stacks-b3')
    map_refused(p)
    bookmark(p)


def map_refused(p):
    """The menu's Map inside a reading: the map shows, travel is refused with its line, the reading stays where it was."""
    from worldmap import MAPSS
    floor = p.js(CAVE)['floor']
    open_menu(p)
    cmds = p.js("LQ_ENGINE.scene.commands.items.map(i => i.id)")
    if not p.check('map' in cmds, 'the menu has its Map row in the Stacks', cmds):
        p.act('cancel')
        return
    menu_cmd(p, 'map')
    p.act('confirm')
    p.until("LQ_DEBUG.scene() === 'worldmap' && LQ_ENGINE.scene.debugState().composed", 'the Map row opens the map', 20)
    p.frames(10)
    st = p.js(MAPSS)
    p.check(not any(v == 'ok' for v in st['ok'].values()), 'no town is open for travel from the Stacks', st['ok'])
    p.act('confirm')
    p.frames(10)
    st = p.js(MAPSS)
    p.shot('stacks-map')
    p.check(not st.get('trip'), 'confirm on a town starts no trip', st.get('trip'))
    p.act('cancel')
    p.until("LQ_DEBUG.scene() === 'menu'", 'back to the menu', 8)
    p.act('cancel')
    p.until(FIELD_QUIET, 'back to the field', 8)
    c = p.js(CAVE)
    p.check(c['inRun'] and c['floor'] == floor and p.js(MAP) == f'cave_b{floor}', 'the reading is where it was', c)


def reload_and_resume(p, floor):
    """The page reloaded (a closed app), the title's "Resume the Deep Stacks" row chosen by this device's control."""
    p.boot('&pack=ep4', keep=True)
    p.until("LQ_DEBUG.scene() === 'title' && !LQ_ENGINE.transition && !!LQ_ENGINE.scene.menu", 'the title after the reload', 15)
    p.until("(LQ_ENGINE.scene.menu.items || []).some(i => i.id === 'stacks')", 'the Resume row', 15)
    p.frames(10)
    p.shot('stacks-title-resume')
    items = p.js("LQ_ENGINE.scene.menu.items.map(i => i.id)")
    label = p.js("LQ_ENGINE.scene.menu.items.find(i => i.id === 'stacks').label")
    p.check(f'B{floor}' in label, f'the Resume row names B{floor}', label)
    from title import walk
    if p.touch:
        r = p.js("(() => { const m = LQ_ENGINE.scene.menu; return m.rowRect(m.items.findIndex(i => i.id === 'stacks')); })()")
        p.tap_rect(r)
        p.frames(4)
        if p.scene() == 'title' and p.js("LQ_ENGINE.scene.menu.item.id") == 'stacks' and not p.js("LQ_ENGINE.scene.busy"):
            p.tap_rect(r)     # a list in two-tap mode: the first tap only moves the glove
    else:
        p.check(walk(p, 'stacks'), 'the cursor reaches the Resume row', items)
        p.act('confirm')


def resume(p):
    """A reading one floor down, the page reloaded (a closed app), the title's Resume row by real input: B2 at its arrival."""
    enter_hall(p)
    begin_reading(p)
    if not descend(p, 1):
        return
    seed = p.js(CAVE)['seed']
    arrival = p.js("(() => { const f = LQ_ENGINE.scene; return f.map.mark('arrival'); })()")
    reload_and_resume(p, 2)
    p.until(f"{MAP} === 'cave_b2' && {FIELD_QUIET}", 'the Resume row reaches B2', 40)
    play_through(p, until_map='cave_b2')
    c = p.js(CAVE)
    p.check(c['inRun'] and c['floor'] == 2 and c['seed'] == seed, 'the reading resumed at B2 with its seed', c)
    l = leader(p)
    p.check([l['x'], l['y']] == arrival, 'the party stands at B2 arrival', (l, arrival))
    p.check(p.js("(LQ_DEBUG.fieldState() || {}).floorTag") == 'B2', 'the floor tag reads B2 after the resume')
    p.shot('stacks-resumed')
    # the resumed reading still walks down
    descend(p, 2)


FOES = "(() => { const f = LQ_ENGINE.scene; return [...f.entities.values()].filter(e => e.type === 'enemy' && e.present && e.actor).map(e => ({ id: e.id, x: e.actor.tx, y: e.actor.ty })); })()"


def resume_in_battle(p):
    """A fight on B1 (walked into by real presses, Auto off so it waits on its menu), the app closed mid-fight, Resume: the same
    foe's fight again; won by Auto turned on with this device's control; the foe stays beaten and the reading goes on."""
    from battle import auto_toggle
    enter_hall(p)
    p.js("LQ_DEBUG.settings({ autoBattle: false })")
    begin_reading(p)
    fought = None
    for _ in range(8):
        foes = p.js(FOES)
        if not p.check(foes, 'foes on B1', foes):
            return
        l = leader(p)
        foe = min(foes, key=lambda f: abs(f['x'] - l['x']) + abs(f['y'] - l['y']))
        walk_to(p, foe['x'], foe['y'], f'the foe {foe["id"]}', tries=2, into_fight=True)
        if p.scene() == 'battle':
            fought = p.js("(() => { const f = LQ_ENGINE.stack.find(s => s.name === 'field'); for (const e of f.entities.values()) if (e.type === 'enemy' && e.actor && e.actor.data && e.actor.data.fighting) return e.id; return null; })()")
            break
    if not p.check(p.scene() == 'battle', 'a real walk into a foe starts a fight', p.lite()['scenes']):
        return
    p.until("(() => { const s = LQ_ENGINE.scene; return s.name === 'battle' && s.phase === 'play' && s.debugState().menu === 'root'; })()", 'the fight waits on its menu', 30)
    enc = p.js("LQ_ENGINE.scene.encounter ? LQ_ENGINE.scene.encounter.id || JSON.stringify(LQ_ENGINE.scene.encounter.enemies || null) : null")
    meta = p.js("(() => { const e = LQ_ENGINE.save.loadEnvelope('cave'); return e && e.data && e.data.cave && e.data.cave.run ? e.data.cave.run.inBattle || null : null; })()")
    p.check(meta and meta.get('foe') == fought, 'the suspend save knows the fight', (meta, fought))
    p.shot('stacks-fight-before-close')
    reload_and_resume(p, 1)
    p.until("LQ_DEBUG.scene() === 'battle'", 'Resume goes back into the fight', 40)
    p.until("(() => { const s = LQ_ENGINE.scene; return s.name === 'battle' && s.phase === 'play'; })()", 'the resumed fight plays', 30)
    p.shot('stacks-fight-resumed')
    enc2 = p.js("LQ_ENGINE.scene.encounter ? LQ_ENGINE.scene.encounter.id || JSON.stringify(LQ_ENGINE.scene.encounter.enemies || null) : null")
    p.check(enc2 == enc, 'the same encounter', (enc, enc2))
    p.until("(() => { const s = LQ_ENGINE.scene; return s.name !== 'battle' || s.debugState().menu === 'root'; })()", 'the resumed fight waits on its menu', 30)
    auto_toggle(p)
    p.check(p.battle().get('auto') is True, 'Auto turns on in the resumed fight', p.battle().get('auto'))
    play_through(p, timeout=120, until_map='cave_b1')
    gone = p.js(f"(() => {{ const f = LQ_ENGINE.scene; const e = f.entities.get('{fought}'); return !e || !e.present; }})()")
    p.check(gone, 'the beaten foe stays beaten', fought)
    c = p.js(CAVE)
    p.check(c['inRun'] and c['floor'] == 1 and c['kills'] >= 1, 'the reading goes on with the kill counted', c)
    p.js("LQ_DEBUG.settings({ autoBattle: true })")
    descend(p, 1)


SEQUENCES = [('stacks reading', reading), ('stacks resume', resume), ('stacks resume in battle', resume_in_battle)]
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
