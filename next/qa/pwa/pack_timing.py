"""Interleaved timing of the cold Episode 8 entry: a base revision against the working tree, in one session (PWA_PACKS.md,
"Pack code archives"). Not part of node qa/run.mjs: one browser job at a time, run by hand.

Each run times qa/ui/ep8_saves_headless.py's entry (phone profile: CPU 4x, 10 Mbps, 40 ms, GPU on; the Keeper's Watch with ep4
to ep8 ready) for both trees on both servers, alternating which tree goes first, so machine load lands on both arms alike:

  standard    qa/pwa/pwa.py's server as the timing scripts use it: HTTP/1.1, gzip, Cache-Control: no-cache
  pages       the same server answering Cache-Control: max-age=600, as GitHub Pages does (Load8's "Pages-like")

The base tree is the working tree with every file that differs from --base (git diff, plus new untracked files) served as it is
at --base (a file that did not exist there answers 404), so no second checkout is needed. Modes per run:

  cold        a fresh profile (no worker at the reset; it installs during the entry), then
  warm        the same profile reloaded once the worker's runtime cache holds every pack file (both as ep8_saves_headless.py)
  returning   a fresh profile whose worker already controls the page, with the HTTP cache, the runtime cache and the running
              worker cleared before the entry: a returning player whose packs were never fetched

    python next/qa/pwa/pack_timing.py [--base origin/overhaul] [--runs 8] [--servers standard,pages] [--modes cold,warm,returning]
"""
import argparse
import gzip
import http.server
import json
import os
import pathlib
import re
import socketserver
import statistics
import subprocess
import sys
import threading
import time
import urllib.parse

HERE = pathlib.Path(__file__).resolve().parent
NEXT = HERE.parent.parent
REPO = NEXT.parent
sys.path.insert(0, str(HERE.parent / 'world'))
sys.path.insert(0, str(HERE.parent / 'ui'))
sys.path.insert(0, str(HERE))
import fieldlab  # noqa: E402
import pwa  # noqa: E402  (MIME, GZIP_EXT)
import ep8_saves_headless as e8  # noqa: E402  (TIME_JS, CHAINS, PACK_FLAGS, COUNTERS6, e7)

e7 = e8.e7


def base_overrides(rev):
    """{path under next/: bytes or None} for every file whose bytes at `rev` differ from the working tree (None: absent at rev)."""
    def git(*a, text=True):
        return subprocess.run(['git', *a], cwd=REPO, capture_output=True, text=text, timeout=120, check=True).stdout
    names = set(git('diff', '--name-only', rev, '--', 'next/').split())
    names |= set(git('ls-files', '--others', '--exclude-standard', '--', 'next/').split())
    out = {}
    for n in sorted(names):
        r = subprocess.run(['git', 'show', f'{rev}:{n}'], cwd=REPO, capture_output=True, timeout=60)
        out[n[len('next/'):]] = r.stdout if r.returncode == 0 else None
    return out


def make_server(overrides, cache_control):
    gz = {}

    class H(pwa.Handler):
        hits = []           # every path asked for (the run reads and clears it)

        def do_GET(self):
            path = urllib.parse.unquote(urllib.parse.urlparse(self.path).path)
            H.hits.append(path)
            rel = path[len('/next/'):] if path.startswith('/next/') else None
            if overrides is not None and rel in overrides:
                body = overrides[rel]
                if body is None:
                    self.send_error(404)
                    return
                ext = os.path.splitext(rel)[1].lower()
                enc = ext in pwa.GZIP_EXT and 'gzip' in self.headers.get('Accept-Encoding', '')
                if enc:
                    body = gz.setdefault(rel, gzip.compress(body, 6))
                self.send_response(200)
                self.send_header('Content-Type', pwa.MIME.get(ext, 'application/octet-stream'))
                if enc:
                    self.send_header('Content-Encoding', 'gzip')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            super().do_GET()

        def end_headers(self):
            self.send_header('Cache-Control', cache_control)
            http.server.SimpleHTTPRequestHandler.end_headers(self)

    s = pwa.Server(('127.0.0.1', 0), H)
    s.hits = H.hits
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def new_page(browser):
    dev = fieldlab.DEVICES['phone']
    ctx = browser.new_context(viewport={'width': dev['width'], 'height': dev['height']}, device_scale_factor=dev['dpr'],
                              is_mobile=True, has_touch=True)
    page = ctx.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(f'pageerror: {e}'))
    page.on('console', lambda m: errors.append(f'console.error: {m.text}') if m.type == 'error' else None)
    cdp = ctx.new_cdp_session(page)
    cdp.send('Network.enable')
    return ctx, page, cdp, errors


def throttle(cdp):
    cdp.send('Emulation.setCPUThrottlingRate', {'rate': 4})
    cdp.send('Network.emulateNetworkConditions', {'offline': False, 'latency': 40, 'downloadThroughput': 10 * 1024 * 1024 / 8,
                                                  'uploadThroughput': 10 * 1024 * 1024 / 16})


def save_data(page):
    core = page.evaluate(e7.CORE_FLAGS_JS)
    return page.evaluate(e7.BUILD_JS % json.dumps({'name': 'Pia', 'map': 'ep7_palehaven', 'x': 20, 'y': 20, 'slot': 3,
                                                   'flags': core + e8.PACK_FLAGS, 'counters': e8.COUNTERS6 + ['credits7_rolled']}))


def time_entry(page, data, chain):
    force = ['ep8'] if chain == 'ep8' else []
    return page.evaluate(e8.TIME_JS % json.dumps({'data': data, 'packs': list(e8.CHAINS[chain]), 'force': force}))


CACHED_LEFT_JS = """async (want) => { const c = await caches.open('lq-next-runtime-v1'); const keys = (await c.keys()).map(r => new URL(r.url).pathname);
  return want.filter(w => !keys.some(k => k.endsWith('/next/' + w))).length; }"""


def run_cold_warm(browser, base, chain, want, warm=True):
    ctx, page, cdp, errors = new_page(browser)
    try:
        throttle(cdp)
        page.goto(base + '/next/index.html', wait_until='load')
        e7.boot(page)
        data = save_data(page)
        r = time_entry(page, data, chain)
        out = {'cold': r['ms'] / 1000, 'cold_sw': [r['sw0'], r['swAt']]}
        if TRACE:
            print('    cold ready', r['ready'], 'trace', json.dumps(r['trace']), flush=True)
        if warm:
            left, t0 = None, time.time()
            while time.time() - t0 < 120:
                left = page.evaluate(CACHED_LEFT_JS, want)
                if left == 0:
                    break
                page.wait_for_timeout(1000)
            page.reload(wait_until='load')
            e7.boot(page)
            out['warm'] = time_entry(page, data, chain)['ms'] / 1000
            out['warm_left'] = left
    finally:
        ctx.close()
    out['errors'] = errors
    return out


def run_returning(browser, base, chain):
    ctx, page, cdp, errors = new_page(browser)
    try:
        page.goto(base + '/next/index.html', wait_until='load')
        e7.boot(page)
        page.wait_for_function('navigator.serviceWorker && navigator.serviceWorker.controller', timeout=120000)
        page.evaluate("async () => { await caches.delete('lq-next-runtime-v1'); }")
        cdp.send('Network.clearBrowserCache')
        cdp.send('ServiceWorker.enable')
        cdp.send('ServiceWorker.stopAllWorkers')
        throttle(cdp)
        page.reload(wait_until='load')
        e7.boot(page)
        data = save_data(page)
        r = time_entry(page, data, chain)
        out = {'returning': r['ms'] / 1000, 'returning_sw': [r['sw0'], r['swAt']]}
        if TRACE:
            print('    returning ready', r['ready'], 'trace (first start, median end, last end ms; requests; KB)', json.dumps(r['trace']), flush=True)
    finally:
        ctx.close()
    out['errors'] = errors
    return out


NOT_YET = e8.NOT_YET
TRACE = False


def summary(xs):
    if not xs:
        return '-'
    return f'{statistics.median(xs):.2f} ({min(xs):.2f} to {max(xs):.2f})'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--base', default='origin/overhaul')
    ap.add_argument('--runs', type=int, default=8)
    ap.add_argument('--servers', default='standard,pages')
    ap.add_argument('--modes', default='cold,warm,returning')
    ap.add_argument('--chain', default='ep8')
    ap.add_argument('--json', help='write every sample here')
    ap.add_argument('--trace', action='store_true', help='print when each pack was ready and the resource timing spans')
    ap.add_argument('--hits', action='store_true', help='print the pack modules each run asked the server for')
    args = ap.parse_args()
    from playwright.sync_api import sync_playwright
    modes = args.modes.split(',')
    global TRACE
    TRACE = args.trace
    overrides = base_overrides(args.base)
    print(f'base {args.base}: {len(overrides)} files served as they were there: {", ".join(sorted(overrides))}', flush=True)
    headers = {'standard': 'no-cache', 'pages': 'max-age=600'}
    servers = {}
    for kind in args.servers.split(','):
        for tree in ('base', 'branch'):
            servers[(kind, tree)] = make_server(overrides if tree == 'base' else None, headers[kind])
    def want_of(tree):
        rel = 'assets/pack_files.json'
        text = overrides[rel] if tree == 'base' and rel in overrides else (NEXT / rel).read_bytes()
        lists = json.loads(text)
        return sorted(f for k in e8.CHAINS[args.chain] for f in lists.get(k, []) if not f.endswith(('.mp3', '.wav')))
    wants = {t: want_of(t) for t in ('base', 'branch')}
    samples = {}
    pw = sync_playwright().start()
    browser = pw.chromium.launch(headless=True, args=fieldlab.GPU_ARGS)
    t_start = time.time()
    try:
        page = browser.new_page()
        page.goto(f'http://127.0.0.1:{servers[next(iter(servers))].server_port}/next/index.html', wait_until='load')
        print(f'renderer: {page.evaluate(fieldlab.GPU_JS)}', flush=True)
        page.close()
        for n in range(args.runs):
            for kind in args.servers.split(','):
                order = ('base', 'branch') if n % 2 == 0 else ('branch', 'base')
                for tree in order:
                    base = f'http://127.0.0.1:{servers[(kind, tree)].server_port}'
                    if not browser.is_connected():
                        browser = pw.chromium.launch(headless=True, args=fieldlab.GPU_ARGS)
                    res = {}
                    srv = servers[(kind, tree)]
                    srv.hits.clear()
                    try:
                        if 'cold' in modes or 'warm' in modes:
                            res.update(run_cold_warm(browser, base, args.chain, wants[tree], warm='warm' in modes))
                        if 'returning' in modes:
                            r2 = run_returning(browser, base, args.chain)
                            res['errors'] = res.get('errors', []) + r2.pop('errors')
                            res.update(r2)
                    except Exception as e:  # noqa: BLE001  (a run over the entry's 90 s limit on a loaded PC: drop the sample, keep going)
                        print(f'run {n + 1} {kind:<8} {tree:<6} FAILED: {str(e).splitlines()[0][:200]}', flush=True)
                        res = {k: v for k, v in res.items() if k != 'errors'}
                        res['errors'] = []
                    code = sum(1 for h in srv.hits if re.search(r'/next/src/data/', h) and h.endswith('.js'))
                    arch = sum(1 for h in srv.hits if '/next/assets/packcode/' in h)
                    if args.hits:
                        print('   ', sorted(h for h in srv.hits if '/next/src/data/' in h and h.endswith('.js')), flush=True)
                    errs = [e for e in res.pop('errors') if not ('Failed to load resource' in e and '404' in e)]
                    for m in ('cold', 'warm', 'returning'):
                        if m in res:
                            samples.setdefault((kind, tree, m), {})[n] = res[m]
                    print(f'run {n + 1} {kind:<8} {tree:<6} ' + ', '.join(f'{m} {res[m]:.2f}' for m in ('cold', 'warm', 'returning') if m in res)
                          + f"  sw {res.get('cold_sw')} {res.get('returning_sw')}; server hits: {code} pack modules, {arch} archives" + (f'  ERRORS {errs[:3]}' if errs else ''), flush=True)
    finally:
        if browser.is_connected():
            browser.close()
        pw.stop()
        for s in servers.values():
            s.shutdown()
    print(f'\n{args.runs} runs each, interleaved, {time.time() - t_start:.0f} s; median (range) in s over the runs where both trees finished;'
          f' "faster" counts the runs in which the branch beat the base on the same server and mode')
    print(f'{"server":<10}{"mode":<11}{"base " + args.base:<28}{"branch":<28}{"paired":<10}')
    for kind in args.servers.split(','):
        for m in modes:
            b, w = samples.get((kind, 'base', m), {}), samples.get((kind, 'branch', m), {})
            both = sorted(set(b) & set(w))
            bs, ws = [b[n] for n in both], [w[n] for n in both]
            diffs = [w[n] - b[n] for n in both]
            paired = f'{statistics.median(diffs):+.2f} s, faster {sum(d < 0 for d in diffs)}/{len(diffs)}' if diffs else '-'
            print(f'{kind:<10}{m:<11}{summary(bs):<28}{summary(ws):<28}{paired}')
    if args.json:
        pathlib.Path(args.json).write_text(json.dumps({'|'.join(k): v for k, v in samples.items()}, indent=1), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
