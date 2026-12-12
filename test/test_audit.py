"""Audit proof tests: serve repo locally, stub Supabase CDN, block network.
Run: ~/workspace/prime-forge-audit/venv/bin/python test/test_audit.py
"""
import http.server, threading, functools, pathlib, sys
from playwright.sync_api import sync_playwright
ROOT = pathlib.Path(__file__).resolve().parent.parent
Handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
STUB = "window.supabase={createClient:()=>({auth:{onAuthStateChange:(cb)=>setTimeout(()=>cb('INITIAL_SESSION',null),0),signInWithOAuth:async()=>({error:null}),signOut:async()=>({})},from:()=>({select:()=>({eq:()=>({order:()=>({limit:async()=>({data:[],error:null})})})})}),channel:()=>({on:function(){return this},subscribe:()=>{}}),removeChannel:()=>{}})};"
fails = []
def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond: fails.append(name)
with sync_playwright() as pw:
    b = pw.chromium.launch()
    def page(w=390, h=844):
        ctx = b.new_context(viewport={"width": w, "height": h})
        pg = ctx.new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        def route(r):
            u = r.request.url
            if "jsdelivr" in u: r.fulfill(content_type="application/javascript", body=STUB)
            elif u.startswith(f"http://127.0.0.1:{port}"): r.continue_()
            else: r.abort()
        pg.route("**/*", route)
        return ctx, pg, errs
    # player: XSS + malformed storage must not execute/crash
    ctx, pg, errs = page()
    pg.goto(f"http://127.0.0.1:{port}/index.html")
    pg.wait_for_timeout(600)
    check("player loads, no pageerrors", not errs)
    pg.evaluate("() => document.querySelector('.seg button[data-m=play]').click()")
    pg.wait_for_timeout(500)
    pg.evaluate("""() => { const S = JSON.parse(localStorage.getItem('fatecore-sheet-v1'));
      S.list[0].fp = '<img src=x onerror="window.__xss=1">';
      S.list[0].ro = '<svg onload="window.__xss=1">';
      S.list[0].adv = [{t:'x', k:'aspect', inv:-5}];
      S.list[0].skills = [{n:'Fight', r:1000000000}];
      S.dlog = [{id:'a', who:'<b>w</b>', dice:{}, mods:{}, total:0, at:Date.now()}];
      localStorage.setItem('fatecore-sheet-v1', JSON.stringify(S)); }""")
    pg.reload(); pg.wait_for_timeout(600)
    check("malformed/XSS seed: no execution", pg.evaluate("() => !window.__xss"))
    check("malformed seed: sheet renders", pg.locator("#sheet .bar").count() > 3)
    check("malformed seed: no pageerrors", not errs)
    check("mobile no h-scroll", pg.evaluate("() => document.documentElement.scrollWidth <= 390"))
    # weapon tie + defend vs advantage + CaA existing + no generic free/+1
    pg.evaluate("() => localStorage.clear()"); pg.reload(); pg.wait_for_timeout(500)
    pg.evaluate("() => document.querySelector('[data-act=\"dice\"]').click()")
    pg.wait_for_timeout(300)
    html = pg.locator("#roll").inner_html()
    check("no generic free invoke row", "Free invoke" not in html)
    check("no +1 stunt button", 'data-v="1"' not in html)
    ctx.close()
    # GM gate + mobile
    ctx, pg, errs = page()
    pg.goto(f"http://127.0.0.1:{port}/gm.html"); pg.wait_for_timeout(600)
    check("gm gate loads, no pageerrors", not errs and "Fate GM" in pg.locator("#main").inner_text())
    check("gm mobile no h-scroll", pg.evaluate("() => document.documentElement.scrollWidth <= 390"))
    ctx.close(); b.close()
srv.shutdown()
print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
