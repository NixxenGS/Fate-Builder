"""Rules dialog typography regression (player + GM, desktop + mobile).
Screenshots to ../rules-preview/.
Run: ~/workspace/prime-forge-audit/venv/bin/python test/test_rules.py
"""
import http.server, threading, functools, pathlib, os, json
from playwright.sync_api import sync_playwright
ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = ROOT.parent / "rules-preview"; SHOTS.mkdir(exist_ok=True)
Handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
Handler.log_message = lambda *a, **k: None
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{port}"
MOCK = (ROOT / "test" / "mock_supabase.js").read_text()
fails = []
def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra and not cond else ""))
    if not cond: fails.append(name)

CID = "c0000000-0000-4000-8000-000000000001"
def seed():
    d = {"id": "a0000000-0000-4000-8000-000000000001", "name": "Meeroh", "fp": 3, "ro": None,
         "set": {"base": 3, "free": 3, "cap": 4, "hints": True},
         "ss": {"p": "Physique", "m": "Will"},
         "aspects": [{"l": "High Concept", "t": "Firebender"}, {"l": "Trouble", "t": "Trouble"},
                     {"l": "", "t": ""}, {"l": "", "t": ""}, {"l": "", "t": ""}],
         "skills": [{"n": "Bending", "r": 4}], "stunts": [], "extras": [],
         "stress": {"p": [0]*6, "m": [0]*6},
         "cq": {"mild": {"t": "", "rec": False}, "mod": {"t": "", "rec": False},
                "sev": {"t": "", "rec": False}},
         "notes": []}
    return {"characters": [{"id": d["id"], "owner_id": "u-p1", "campaign_id": CID,
                            "name": "Meeroh", "data": d, "updated_at": "2026-12-13T00:00:00Z"}],
            "campaigns": [{"id": CID, "name": "Avatar: Broken Balance", "code": "ZE26BP",
                           "gm_id": "u-gm", "scene_name": ""}],
            "campaign_members": [{"campaign_id": CID, "user_id": "u-gm", "role": "gm"},
                                 {"campaign_id": CID, "user_id": "u-p1", "role": "player"}],
            "scene_aspects": [], "campaign_events": [], "compel_offers": [], "rolls": [],
            "gm_state": [{"campaign_id": CID, "updated_at": "x", "data": {
                "pool": 2, "poolCarry": 0, "hideRolls": False, "npcs": [], "conflict": None,
                "contest": None, "challenge": None, "log": [], "clocks": [], "notes": {},
                "compelLogged": []}}],
            "profiles": [{"id": "u-gm", "display_name": "GM Nix"},
                         {"id": "u-p1", "display_name": "Steph"}]}

with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=os.environ.get("CHROME") or None, args=["--no-sandbox"])
    def route(r):
        u = r.request.url
        if "jsdelivr" in u: r.fulfill(content_type="application/javascript", body=MOCK)
        elif u.startswith(BASE): r.continue_()
        else: r.abort()
    def new_page(user, w, h):
        ctx = b.new_context(viewport={"width": w, "height": h})
        ctx.route("**/*", route)
        ctx.add_init_script(
            "if(!localStorage.__seeded){localStorage.setItem('__mockdb',%s);"
            "localStorage.setItem('fategm-cid','%s');localStorage.setItem('fategm-tab','party');"
            "localStorage.__seeded=1}" % (json.dumps(json.dumps(seed())), CID))
        pg = ctx.new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.add_init_script(f"sessionStorage.setItem('__u','{user}')")
        return pg, errs

    for app, user, path in [("player", "u-p1", "/index.html"), ("gm", "u-gm", "/gm.html")]:
        for tag, w, h in [("desktop", 1280, 900), ("mobile", 390, 844)]:
            pg, errs = new_page(user, w, h)
            pg.goto(BASE + path); pg.wait_for_timeout(1400)
            pg.click("[data-act=rules]"); pg.wait_for_timeout(500)
            t = f"{app}-{tag}"
            check(f"{t}: rules modal wide class + sticky head",
                  pg.locator("#mdl.rules.open .rhead").count() == 1)
            check(f"{t}: section nav + topic count",
                  pg.locator("#rulesNav [data-act=rulesJump]").count() >= 15
                  and "topics" in pg.locator("#rulesCount").inner_text())
            check(f"{t}: numbered h3 headings",
                  pg.locator(".ritem .rh3 h3").count() >= 15
                  and pg.locator(".ritem .rnum").first.inner_text() == "01")
            check(f"{t}: ladder rendered as rung grid (11 rungs)",
                  pg.locator("#r-the-ladder .rlad .rung").count() == 11
                  and "Legendary" in pg.locator("#r-the-ladder").inner_text())
            check(f"{t}: definition rows (four actions / outcomes)",
                  pg.locator("#r-the-four-actions .rdef").count() == 4
                  and pg.locator("#r-outcomes .rdef").count() >= 3)
            check(f"{t}: dice/rating chips + callout",
                  pg.locator(".ritem .rchip").count() >= 5
                  and pg.locator(".ritem .rcall").count() >= 1)
            check(f"{t}: content preserved (compels/consequences text)",
                  "cannot refuse" in pg.locator("#r-compels").inner_text()
                  and "mild absorbs 2" in pg.locator("#r-consequences").inner_text())
            overflow = pg.evaluate("document.querySelector('#mdl').scrollWidth - document.querySelector('#mdl').clientWidth")
            check(f"{t}: no horizontal overflow in dialog", overflow <= 1, overflow)
            pg.screenshot(path=str(SHOTS / f"rules-{app}-{tag}.png"))
            # nav jump scrolls section into view under sticky head
            pg.click("#rulesNav [data-target=r-compels]"); pg.wait_for_timeout(700)
            top = pg.evaluate("document.getElementById('r-compels').getBoundingClientRect().top")
            head_bottom = pg.evaluate("document.querySelector('.rhead').getBoundingClientRect().bottom")
            check(f"{t}: nav jump lands below sticky head", top >= head_bottom - 2, f"{top} vs {head_bottom}")
            pg.screenshot(path=str(SHOTS / f"rules-{app}-{tag}-compels.png"))
            # search filters, highlights, updates nav/count
            pg.fill("#rulesQ", "invoke"); pg.wait_for_timeout(300)
            check(f"{t}: search filters + highlights + nav shrinks",
                  pg.locator(".ritem").count() < 15
                  and pg.locator(".ritem mark").count() >= 1
                  and pg.locator("#rulesNav [data-act=rulesJump]").count() == pg.locator(".ritem").count())
            pg.fill("#rulesQ", "zzzz"); pg.wait_for_timeout(300)
            check(f"{t}: empty state styled", pg.locator(".rempty").count() == 1)
            pg.click("#mdl [data-act=rulesClose]"); pg.wait_for_timeout(300)
            check(f"{t}: close removes rules class", pg.locator("#mdl.rules").count() == 0)
            check(f"{t}: no page errors", not errs, errs[:2])
            pg.context.close()
    b.close()
print("FAILURES:", fails if fails else "none")
raise SystemExit(1 if fails else 0)
