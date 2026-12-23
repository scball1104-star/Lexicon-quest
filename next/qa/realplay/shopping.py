"""Shops by real input, past what hunt.py's shop covers (Buy and a look at Sell): a piece of gear bought at the Valewyn forge and
sold back, a quantity of potions bought and every one of them sold, by keys on desktop and by taps on the phone (the command
strip, a row tapped twice, the quantity box's + and - zones, a tap on the box to confirm).

The start point is set up (the Episode 4 quick start in the forge or on the flood road, gold for the purchases). Every action
after that is a real key or finger.

    python next/qa/realplay/shopping.py                 desktop keys, then phone touch

run.py takes this module (SEQUENCES).
"""
import argparse
import pathlib
import sys
import time
import traceback

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from driver import Play, Stuck  # noqa: E402
from ep4field import face, place, settle_all  # noqa: E402
from menus import free  # noqa: E402

VALEWYN = ['ep4_started', 'ep4_morning_done', 'ep4_opening_done', 'saw_valewyn', 'first_fight_done', 'e4_first_fight_done', 'vw_arrived', 'met_regent']
ROAD = ['flood_road_arrived', 'flood_first_fight_done', 'saw_flood_lane']
SHOP = "(() => { const s = LQ_ENGINE.scene; return s && s.name === 'shop' ? { focus: s.focus, cmd: s.cmd, qty: s.qty ? { n: s.qty.n, max: s.qty.max } : null, index: s.list.index, ids: s.list.items.map(i => i.id), note: s.note } : null; })()"
QTY = {'x': 100, 'y': 80, 'w': 184, 'h': 50, 'zone': 28}     # scenes/shop.js QTY


def gold(p):
    return p.js("LQ_ENGINE.game.gold")


def open_shop(p):
    face(p, 'up')
    p.act('confirm')
    t0 = time.time()
    while time.time() - t0 < 20 and p.scene() != 'shop':
        if p.scene() in ('dialog', 'choice'):
            p.frames(8)
            p.act('confirm')
        p.frames(3)
    p.check(p.scene() == 'shop', 'the shop opens', p.lite()['scenes'])
    p.frames(8)


def to_cmd(p, i):
    """The Buy / Sell / Leave strip: tapped (phone), or left/right (keys)."""
    if p.touch:
        p.tap(12 + i * 46 + 22, 16)
    else:
        for _ in range(4):
            if p.js(SHOP)['cmd'] == i:
                break
            p.act('right')
    p.frames(3)
    p.check(p.js(SHOP)['cmd'] == i, f'the strip reaches {["Buy", "Sell", "Leave"][i]}', p.js(SHOP))


def open_list(p):
    """Confirm the command: a second tap on it (phone), or confirm."""
    if p.touch:
        p.tap(12 + p.js(SHOP)['cmd'] * 46 + 22, 16)
    else:
        p.act('confirm')
    p.frames(4)
    p.check(p.js(SHOP)['focus'] == 'list', 'the command opens its list', p.js(SHOP))


def pick_row(p, row_id):
    """Put the glove on `row_id` and confirm it: two taps on the row (phone; the list scrolls by the d-pad first), or keys."""
    st = p.js(SHOP)
    if not p.check(row_id in st['ids'], f'{row_id} is a row', st['ids']):
        return False
    want = st['ids'].index(row_id)
    for _ in range(len(st['ids']) + 2):
        i = p.js(SHOP)['index']
        if i == want:
            break
        if p.touch and p.js(f"LQ_ENGINE.scene.list.isVisible({want})"):
            p.tap_rect(p.js(f"LQ_ENGINE.scene.list.rowRect({want})"))
            continue
        p.act('down' if want > i else 'up')
    p.check(p.js(SHOP)['index'] == want, f'the glove reaches {row_id}', p.js(SHOP))
    if p.touch:
        p.tap_rect(p.js(f"LQ_ENGINE.scene.list.rowRect({want})"))
    else:
        p.act('confirm')
    p.frames(4)
    return True


def qty_to(p, n):
    """The quantity box to `n`: the + / - zones tapped (phone), or right / left / up (keys); then confirmed."""
    for _ in range(40):
        q = p.js(SHOP)['qty']
        if not q or q['n'] == n:
            break
        more = n > q['n']
        if p.touch:
            x = QTY['x'] + QTY['w'] - (QTY['zone'] / 2 + 2 if more else QTY['zone'] * 1.5 + 8)
            p.tap(x, QTY['y'] + QTY['h'] / 2 + 3)
        else:
            p.act('up' if more and n - q['n'] >= 10 else 'right' if more else 'left')
    q = p.js(SHOP)['qty']
    p.check(q and q['n'] == n, f'the quantity reaches {n}', q)
    p.shot('shop-qty')
    if p.touch:
        p.tap(QTY['x'] + 30, QTY['y'] + QTY['h'] / 2)
    else:
        p.act('confirm')
    p.frames(4)
    p.check(p.js(SHOP)['qty'] is None, 'the quantity box closes on confirm', p.js(SHOP))


def leave(p):
    p.act('cancel')
    p.frames(3)
    if p.scene() == 'shop':
        p.act('cancel')
    p.until("LQ_DEBUG.scene() !== 'shop'", 'the shop closes', 6)
    settle_all(p)
    p.check(free(p), 'the field after the shop', p.lite()['scenes'])


def gear_round_trip(p):
    place(p, 'ep4_vw_forge', 10, 6, 'up', VALEWYN)
    p.js("LQ_ENGINE.game.gold = 20000")
    open_shop(p)
    p.shot('forge')
    to_cmd(p, 0)
    open_list(p)
    ids = p.js(SHOP)['ids']
    want = 'tempered_sword' if 'tempered_sword' in ids else ids[0]
    g0, n0 = gold(p), p.js("LQ_ENGINE.game.gear.length")
    price = p.js(f"LQ_ENGINE.scene.list.items.find(i => i.id === '{want}').price")
    pick_row(p, want)
    p.shot('forge-bought')
    p.check(gold(p) == g0 - price, f'buying {want} costs its price', (g0, gold(p), price))
    p.check(p.js("LQ_ENGINE.game.gear.length") == n0 + 1, 'the gear is in the bag', p.js("LQ_ENGINE.game.gear.length"))
    uid = p.js(f"(LQ_ENGINE.game.gear.filter(it => it.base === '{want}' || it.id === '{want}').map(it => it.uid).pop())")
    p.check(uid is not None, 'the new piece has an instance', uid)
    # back to the strip, Sell, the piece
    p.act('cancel')
    p.frames(3)
    p.check(p.js(SHOP)['focus'] == 'cmds', 'cancel returns to the strip', p.js(SHOP))
    to_cmd(p, 1)
    open_list(p)
    g1 = gold(p)
    sale = p.js(f"(LQ_ENGINE.scene.list.items.find(i => i.id === 'uid:{uid}') || {{}}).price")
    pick_row(p, f'uid:{uid}')
    p.shot('forge-sold')
    p.check(gold(p) == g1 + (sale or 0) and (sale or 0) > 0, 'selling the piece pays its listed price', (g1, gold(p), sale))
    p.check(p.js("LQ_ENGINE.game.gear.length") == n0, 'the piece left the bag', p.js("LQ_ENGINE.game.gear.length"))
    p.check(f'uid:{uid}' not in p.js(SHOP)['ids'], 'the sold row is gone')
    p.check(sale < price, 'a piece sells for less than it costs', (sale, price))
    leave(p)


def potions_round_trip(p):
    place(p, 'ep4_flood_road', 40, 18, 'up', ROAD)
    p.js("(() => { const g = LQ_ENGINE.game; g.gold = 5000; delete g.items.potion; })()")
    open_shop(p)
    to_cmd(p, 0)
    open_list(p)
    g0 = gold(p)
    price = p.js("LQ_ENGINE.scene.list.items.find(i => i.id === 'potion').price")
    pick_row(p, 'potion')
    p.check(p.js(SHOP)['qty'] is not None, 'a potion asks how many', p.js(SHOP))
    qty_to(p, 3)
    p.check(p.js("LQ_ENGINE.game.items.potion || 0") == 3, 'three potions bought', p.js("LQ_ENGINE.game.items.potion"))
    p.check(gold(p) == g0 - 3 * price, 'three times the price paid', (g0, gold(p), price))
    p.act('cancel')
    p.frames(3)
    to_cmd(p, 1)
    open_list(p)
    g1 = gold(p)
    pick_row(p, 'potion')
    q = p.js(SHOP)['qty']
    p.check(q and q['max'] == 3, 'selling asks how many, up to the three held', q)
    qty_to(p, 3)
    p.check(not p.js("LQ_ENGINE.game.items.potion"), 'every potion sold', p.js("LQ_ENGINE.game.items.potion"))
    p.check(gold(p) > g1, 'the sale pays', (g1, gold(p)))
    st = p.js(SHOP)
    p.check('potion' not in st['ids'], 'the potion row is gone', st['ids'])
    p.check(st['focus'] == 'list' and 0 <= st['index'] < max(1, len(st['ids'])), 'the glove stays on a row of the list', st)
    p.shot('shop-sold-all')
    leave(p)


SEQUENCES = [('shop gear round trip', gear_round_trip), ('shop potions round trip', potions_round_trip)]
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
