"""Pack code archives in a real browser (docs/PWA_PACKS.md "Pack code archives"). Not part of node qa/run.mjs: run by hand.

A returning player (the worker in control, nothing of the packs cached: HTTP cache, runtime cache and the running worker cleared)
enters the Keeper's Watch with ep3 to ep8 (qa/ui/ep8_saves_headless.py's entry, ep8 forced on), three times:

  1. archives     every chain pack's modules come from its archive: no pack module reaches the server, each chain archive
                  is fetched exactly once, every pack ready, no console error
  2. no archive   every archive answers 404 (a build from before the archives): the modules are fetched one by one as before,
                  every pack ready, no console error
  3. stale        the ep8 archive lacks one module (a module added after the last build): only that module reaches the server,
                  every pack ready, no console error

    python next/qa/pwa/packcode_check.py
"""
import json
import pathlib
import re
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pack_timing as pt  # noqa: E402

NEXT = pt.NEXT
CHAIN = ('ep3', 'ep4', 'ep5', 'ep6', 'ep7', 'ep8')
MODULE = re.compile(r'^/next/src/data/(?:(ep[3-8])/|maps/(ep[3-8])[_/]).*\.js$')


def enter(browser, base, server):
    """The returning entry; returns (server paths asked during the timed entry only, result, console errors)."""
    ctx, page, cdp, errors = pt.new_page(browser)
    try:
        page.goto(base + '/next/index.html', wait_until='load')
        pt.e7.boot(page)
        page.wait_for_function('navigator.serviceWorker && navigator.serviceWorker.controller', timeout=120000)
        page.evaluate("async () => { await caches.delete('lq-next-runtime-v1'); }")
        cdp.send('Network.clearBrowserCache')
        cdp.send('ServiceWorker.enable')
        cdp.send('ServiceWorker.stopAllWorkers')
        page.reload(wait_until='load')
        pt.e7.boot(page)
        data = pt.save_data(page)
        server.hits.clear()
        r = page.evaluate(pt.e8.TIME_JS % json.dumps({'data': data, 'packs': list(CHAIN), 'force': ['ep8']}))
        hits = list(server.hits)
    finally:
        ctx.close()
    return hits, r, [e for e in errors if not ('Failed to load resource' in e and '404' in e)]


def check(cond, msg, fails):
    print(('  ok   ' if cond else '  FAIL ') + msg, flush=True)
    if not cond:
        fails.append(msg)


def main():
    from playwright.sync_api import sync_playwright
    t0 = time.time()
    names = [f'assets/packcode/{p}.json' for p in CHAIN]
    for n in names:
        if not (NEXT / n).is_file():
            print(f'PACKCODE_CHECK: FAIL {n} is missing (run python next/tools/pwa/build_pwa.py)')
            return 1
    ep8 = json.loads((NEXT / 'assets/packcode/ep8.json').read_text(encoding='utf-8'))
    dropped = 'src/data/ep8/credits.js'
    assert dropped in ep8['files'], dropped
    stale = dict(ep8, files={k: v for k, v in ep8['files'].items() if k != dropped})
    cases = [
        ('archives', {}),
        ('no archive', {n: None for n in names}),
        ('stale', {'assets/packcode/ep8.json': json.dumps(stale).encode('utf-8')}),
    ]
    fails = []
    pw = sync_playwright().start()
    browser = pw.chromium.launch(headless=True, args=pt.fieldlab.GPU_ARGS)
    try:
        for name, overrides in cases:
            server = pt.make_server(overrides, 'no-cache')
            try:
                hits, r, errors = enter(browser, f'http://127.0.0.1:{server.server_port}', server)
            finally:
                server.shutdown()
            mods = [h for h in hits if MODULE.match(h)]
            arch = {p: sum(1 for h in hits if h == f'/next/assets/packcode/{p}.json') for p in CHAIN}
            print(f'{name}: entry {r["ms"]} ms, ready {r["ready"]}; {len(mods)} pack modules and archives {arch} asked of the server', flush=True)
            check(all(p in r['ready'] for p in CHAIN), f'{name}: every pack of the chain ready', fails)
            check(not errors, f'{name}: no console error {errors[:3]}', fails)
            if name == 'archives':
                check(not mods, f'archives: no pack module reached the server {mods[:5]}', fails)
                check(all(v == 1 for v in arch.values()), 'archives: each chain archive fetched exactly once', fails)
            elif name == 'no archive':
                check(len(mods) >= sum(len(json.loads((NEXT / n).read_text(encoding='utf-8'))['files']) for n in names) // 2,
                      f'no archive: the modules were fetched one by one ({len(mods)} requests)', fails)
            else:
                check(set(mods) == {f'/next/{dropped}'}, f'stale: only the module the archive lacks reached the server {sorted(set(mods))[:5]}', fails)
    finally:
        browser.close()
        pw.stop()
    print(f'PACKCODE_CHECK: {"PASS" if not fails else "FAIL"} ({time.time() - t0:.0f} s)')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
