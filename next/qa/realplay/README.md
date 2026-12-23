# qa/realplay: the game played through real controls

Every bot and test before this one acts through `LQ_DEBUG`, which closes menus itself and skips the input path. That hid a
frozen battle for 11 days (PR #14). This driver reads through `LQ_DEBUG` and `LQ_ENGINE` and may set up a start point (a save,
a fight, a warp), but every action inside a tested sequence is a real key press, a finger on an on-screen control, or a touch
on the canvas. A guard counts `LQ_DEBUG.press`, `battleAct` and `battleUntil`; one call fails the sequence.

    python next/qa/realplay/run.py                 desktop, phone, a portrait subset (about 25 minutes on a quiet PC, more under load)
    python next/qa/realplay/run.py --full          every sequence on all three
    python next/qa/realplay/run.py --device phone --only flee,shop

Exit 1 on a failed check, a Stuck wait (a screenshot is taken), a console or engine error. Output in `next/qa/out/realplay/`.
A local pre-ship step, not part of CI (`next/qa/run.mjs` does not run it). It needs Playwright with Chromium.

| File | Covers |
|---|---|
| `driver.py` | `Play`: boot, `act`, `tap`, `until`, `check`, the guard |
| `battle.py` | every root command, sub-lists, targets, Item, Swap, Flee, Auto, Answer, rewards |
| `menus.py` | pause menu pages, equip, Config, Save, quit, Load |
| `ep4field.py` | walking, talk, chest, map stairs, a wheel low / mid / high, a pontoon, a forged seal |
| `title.py` | the tap gate, the Episode 4 row and its asks, `?ep=4`, name entry, the rotate card |
| `boss.py` | the Inkbound Barrister, from the trigger to the field after the win |
| `hunt.py` | what bots never do: mashing, keys held across changes, every list row, a shop, a wipe, Touch controls Off |
| `worldmap.py` | world map travel (#103): Valewyn's stone to Willowmere and back by road, the arrival cell, music, autosave slot; the offline refusal |
| `stacks.py` | the Deep Stacks: the library trapdoor, the Archivist's offer, B1 to B3 by the stairs, the menu's Map refused inside a reading, the Keeper's Bookmark from Key Items; the title's Resume row after a reload, at a floor and from inside a fight |
| `tier.py` | Fine Print from the title: the row under Continue, the record ask and the terms (Back at each step), Begin, the cold open; the record in the autosave is never written |
| `resume.py` | a menu save in Episodes 3, 5, 6, 7 and 8, the page reopened from the plain address, Continue: the same map and cell, the pack loaded on demand, a step; no other slot written |
| `options.py` | Config rows checked where they act: Battle cursor (Attack / Last used after a Defend), Reduce motion against a reduced-motion device and Reset, Text speed (slowest / Instant), Touch controls Off and back on a phone |
| `vows.py` | a vow at the Regent's Hall bell: Walk the road taken, ended by a running step (Shift, or the RUN toggle), the next rest; a vow kept over a fight and paid |
| `doors.py` | a direction held through stairs: the keep's F2 to F3 and the library trapdoor, one trip and a wait, a fresh press to go back (the bug this hunt fixed) |
| `shopping.py` | a piece of gear bought at the Valewyn forge and sold back, potions bought by quantity and every one sold, by keys and by taps |

On touch the driver runs at 1x: a CDP touch takes about 100 ms to land, and at 2x that is the 18 frames of menu auto-repeat, so
one press would walk two rows. That is the harness, not the game.

On a loaded PC (seen 2026-12-23 with a gate and a timing agent on the same machine) a key-up could land 150 ms or more after it
was sent, and a look from Python could come a step late. None of that is the game, so the driver takes the timing into the page:

- a press (`act`, `hold`, a key or a control) slows game time to 0.5x (`driver.PRESS_SPEED`) until the game has seen the key-up;
  the game still sees the same number of held frames, so one press is one row however late the release lands;
- `Play.hold_until(dir, cond)` holds a direction while the page checks `cond` every frame and stops game time the frame it comes
  true (`ep4field.step`, `stacks.hold_run`): the walk ends on its cell;
- `ep7field.held_walk` counts its held frames and records every cell in the page, and stops game time when the count is up;
- `battle.MENU_GONE` also counts a close the page saw at any logic step since the last press (`GUARD_JS` reads every step), so a
  next member's menu opening quickly is not read as "the confirm did nothing".

Add a sequence: write a function taking `p`, list it in the module's `SEQUENCES`. Start points are set-up; after that use only
`p.act`, `p.tap`, `p.hold` and the walkers.
