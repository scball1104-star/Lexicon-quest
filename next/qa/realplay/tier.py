"""Fine Print from the title by real input (docs/TIER.md): the row under Continue, the record ask, the terms, Begin, the cold
open; and Back at each step leaves the title as it was.

The start point is set up: a finished Episode 3 record (the Episode 4 quick start's party, which carries ep3_complete) in the
autosave slot, where a player who just watched the credits has it. Then every action is a real key (desktop) or a finger on the
canvas and the on-screen controls (phone): walk to the row, confirm, the record, Back, the record again, Begin. The checks: the
run carries the record's party into a new save slot (Record 1, since the autosave is taken), the record itself is never
written, the run has the tier flag, and the cold open plays to a free field.

    python next/qa/realplay/tier.py                  desktop keys, then phone touch
    python next/qa/realplay/tier.py --device phone

run.py takes this module (SEQUENCES).
"""
import argparse
import pathlib
import sys
import time
import traceback

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from driver import Play, Stuck  # noqa: E402
from menus import free  # noqa: E402
from title import TITLE_READY, menu_state, walk  # noqa: E402

SEED = """async () => {
  LQ_PACKS.forcePack('ep4'); await LQ_PACKS.ensurePack('ep4');
  const { serialize, saveMeta } = await import(new URL('src/game/state.js', LQ_ENGINE.assets.base || location.href).href);
  LQ_DEBUG.newGameEp4('Arden', { slot: 0, scene: 'none' });
  const g = LQ_ENGINE.game;
  g.playtime = 21600;
  LQ_ENGINE.save.save(0, serialize(g), saveMeta(g));
  LQ_ENGINE.game = null;
  LQ_DEBUG.settings({ rotateHintSeen: true, textSpeed: 4, equipPrompts: false });
  return { level: g.party[0].level, party: g.party.map((m) => m.id) };
}"""
SLOT = "(n) => localStorage.getItem('lq-next-slot-' + n)"
ASK = "(() => { const s = LQ_ENGINE.scene; return s && s.name === 'finePrint' ? s.debugState() : null; })()"
TIER_ROW = "LQ_DEBUG.scene() === 'title' && (LQ_ENGINE.scene.menu.items || []).some(i => i.id === 'tier') && !LQ_ENGINE.scene.busy"


def ask_box_rect(p):
    return p.js("(() => { const s = LQ_ENGINE.scene; const b = s.box; return { list: b.list.items.map((_, i) => b.list.rowRect(i)), rect: b.rect }; })()")


def choose(p, i, label):
    """Choose row i of the ask's box: the glove walked there and confirmed (keys), or tapped (two taps: the box is 'double')."""
    p.frames(8)   # the box takes no press during its 5-frame opening
    if p.touch:
        r = ask_box_rect(p)['list'][i]
        p.tap_rect(r)
        p.frames(4)
        if p.js(ASK) and p.js(ASK)['index'] == i and p.js(ASK)['step'] == label:
            p.tap_rect(r)
    else:
        for _ in range(8):
            st = p.js(ASK)
            if not st or st['index'] == i:
                break
            p.act('down' if i > st['index'] else 'up')
        p.act('confirm')
    p.frames(4)


def to_tier_row(p):
    p.until(TIER_ROW, 'the Fine Print row', 20)
    p.frames(10)
    st = menu_state(p)
    p.check(st['items'].index('tier') == st['items'].index('continue') + 1, 'the row sits under Continue', st['items'])
    if p.touch:
        # Tap where the row is now: a later pack row (the Episode 4 "New party..." quick start) can still arrive, grow
        # the window upward and move every row, and a tap at the old place lands on Continue. So wait for two equal
        # layouts, then read the rect again before each tap (the first tap selects, the second opens the ask).
        for _ in range(10):
            a = menu_state(p)
            p.frames(10)
            st = menu_state(p)
            if st['items'] == a['items'] and st['rects'] == a['rects']:
                break
        for _ in range(3):
            if p.scene() != 'title' or p.js(ASK) or p.js("!!(LQ_ENGINE.scene || {}).busy"):
                break   # busy: the second tap is already opening the ask, so a third would land on it
            st = menu_state(p)
            p.tap_rect(st['rects'][st['items'].index('tier')])
            p.frames(4)
    else:
        p.check(walk(p, 'tier'), 'the cursor reaches Fine Print', menu_state(p))
        p.shot('tier-row')
        p.act('confirm')
    p.until("LQ_DEBUG.scene() === 'finePrint'", 'the Fine Print ask opens', 8)


def fine_print(p):
    p.boot('&pack=ep4')
    seeded = p.js(SEED)
    p.boot('&pack=ep4', keep=True)
    p.until(TITLE_READY, 'the title', 15)
    before = p.js(SLOT, 0)
    to_tier_row(p)
    st = p.js(ASK)
    p.shot('tier-pick')
    p.check(st['step'] == 'pick' and st['records'] == [0], 'the ask lists the autosave record', st)
    p.check(st['options'][-1] == 'Back', 'Back is the last row', st['options'])
    # Back from the record list: the title as it was
    p.frames(8)
    p.act('cancel')
    p.until("LQ_DEBUG.scene() === 'title' && !LQ_ENGINE.scene.busy && !LQ_ENGINE.scene.guard", 'cancel returns to the title', 8)
    p.check(p.js("LQ_ENGINE.scene.menu.item.id") == 'tier', 'the glove stays on Fine Print after Back', p.js("LQ_ENGINE.scene.menu.item.id"))
    # again: the record, then the terms
    if p.touch:
        to_tier_row(p)
    else:
        p.act('confirm')
        p.until("LQ_DEBUG.scene() === 'finePrint'", 'the ask opens again', 8)
    choose(p, 0, 'pick')
    st = p.js(ASK)
    p.shot('tier-terms')
    p.check(st and st['step'] == 'terms', 'the record opens the terms', st)
    p.check(st and st['ids'] == ['back', 'begin'] and st['index'] == 0, 'Back is first and selected', st)
    p.check(st and st['slot'] == 1, 'the run will save to Record 1 (the autosave holds the record)', st)
    lines = p.js("LQ_ENGINE.stack.find(s => s.name === 'title').guard.lines.map(l => l.text)")
    p.check(any('record 1' in t.lower() for t in lines), 'the terms say where the run saves', lines)
    # Back from the terms (one record: back to the title)
    choose(p, 0, 'terms')
    p.until("LQ_DEBUG.scene() === 'title' && !LQ_ENGINE.scene.busy", 'Back from the terms returns to the title', 8)
    p.check(p.js(SLOT, 0) == before, 'Back wrote nothing')
    # and Begin
    to_tier_row(p)
    choose(p, 0, 'pick')
    choose(p, 1, 'terms')
    p.until("LQ_DEBUG.scene() === 'prologue' || LQ_DEBUG.scene() === 'field'", 'Begin opens the cold open', 15)
    p.shot('tier-cold-open')
    g = p.js("(() => { const g = LQ_ENGINE.game; return g ? { tier: !!(g.flags && g.flags.tier_1), slot: g.autosaveSlot, level: g.party[0] && g.party[0].level, ids: g.party.map(m => m.id), reserve: (g.reserve || []).map(m => m.id) } : null; })()")
    p.check(g and g['tier'], 'the run carries the tier flag', g)
    p.check(g and g['slot'] == 1, 'the run is in Record 1', g)
    p.check(g and g['level'] >= seeded['level'], 'the hero keeps the record level', (g, seeded))
    # the cold open by this device's own control, to the field
    t0 = time.time()
    while time.time() - t0 < 120:
        if free(p):
            break
        name = p.scene()
        if name in ('prologue', 'dialog', 'choice', 'titleCard'):
            p.frames(8)
            if p.touch and name in ('prologue', 'titleCard'):
                p.tap(192, 108)
            else:
                p.act('confirm')
        else:
            p.frames(6)
    p.check(free(p), 'the cold open plays to a free field', p.lite()['scenes'])
    p.shot('tier-field')
    p.check(p.js(SLOT, 0) == before, 'the record in the autosave slot is untouched by the run', '')
    saved = p.js("LQ_ENGINE.save.list(true).filter(s => s.exists).map(s => s.slot)")
    p.check(set(saved) <= {0, 1}, 'nothing but the run slot was written', saved)


SEQUENCES = [('fine print', fine_print)]
TOUCH_ONLY = []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--device', default='desktop,phone')
    args = ap.parse_args()
    bad = 0
    for dev in args.device.split(','):
        p = Play(dev)
        try:
            for name, fn in SEQUENCES + (TOUCH_ONLY if p.touch else []):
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
