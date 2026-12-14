"""Menu tidy upgrade tests (2026.12.13.4): grouped/labeled drawer nav in
player + GM apps, quick actions, active states, >=44px menu touch targets,
aria-expanded/current, Escape close + focus return, header labels.
Also writes desktop+mobile menu screenshots to ../menu-preview2/.
Run: ~/workspace/prime-forge-audit/venv/bin/python test/test_menu.py
"""
import http.server, threading, functools, pathlib, os, json
from playwright.sync_api import sync_playwright
ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = ROOT.parent / "menu-preview2"; SHOTS.mkdir(exist_ok=True)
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

CID = "c0000000-0000-4000-8000-000000000001"; PC = "a0000000-0000-4000-8000-000000000001"
def seed():
    pc = {"id": PC, "name": "Meeroh", "fp": 2, "ro": None,
          "set": {"base": 3, "free": 3, "cap": 4, "hints": True}, "ss": {"p": "Physique", "m": "Will"},
          "aspects": [{"l": "High Concept", "t": "Firebender Found in the Northern Water Tribe"},
                      {"l": "Trouble", "t": "Raised by Waterbenders"}, {"l": "", "t": ""},
                      {"l": "", "t": ""}, {"l": "", "t": ""}],
          "skills": [{"n": "Fight", "r": 3}], "stunts": [], "extras": [],
          "stress": {"p": [0]*4, "m": [0]*4},
          "cq": {"mild": {"t": "", "rec": False}, "mod": {"t": "", "rec": False}, "sev": {"t": "", "rec": False}},
          "notes": []}
    return {"characters": [{"id": PC, "owner_id": "u-p1", "campaign_id": CID, "name": "Meeroh", "data": pc,
                            "updated_at": "2026-12-13T00:00:00Z"}],
            "campaigns": [{"id": CID, "name": "Avatar: Broken Balance", "code": "ZE26BP", "gm_id": "u-gm",
                           "scene_name": ""}],
            "campaign_members": [{"campaign_id": CID, "user_id": "u-gm", "role": "gm"},
                                 {"campaign_id": CID, "user_id": "u-p1", "role": "player"}],
            "scene_aspects": [], "campaign_events": [], "compel_offers": [], "rolls": [],
            "gm_state": [{"campaign_id": CID, "updated_at": "x", "data": {
                "pool": 2, "poolCarry": 0, "hideRolls": False, "npcs": [], "conflict": None,
                "contest": None, "challenge": None, "log": [], "clocks": [], "notes": {},
                "compelLogged": []}}],
            "profiles": [{"id": "u-gm", "display_name": "GM Nix"}, {"id": "u-p1", "display_name": "Steph"}]}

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
            check(f"{app} {tag}: header Menu/Rules/Roll labels in DOM",
                  pg.locator(".top .hlbl").count() == 3)
            check(f"{app} {tag}: menu button aria-controls/expanded",
                  pg.locator("[data-act=menu]").get_attribute("aria-controls") == "drw"
                  and pg.locator("[data-act=menu]").get_attribute("aria-expanded") == "false")
            pg.click("[data-act=menu]"); pg.wait_for_timeout(450)
            check(f"{app} {tag}: drawer opens, aria-expanded true",
                  pg.locator("#drw.open").count() == 1
                  and pg.locator("[data-act=menu]").get_attribute("aria-expanded") == "true")
            txt = pg.locator("#drw").inner_text(); low = txt.lower()
            check(f"{app} {tag}: version line", "Version 2026.12.13.8" in txt)
            # dedupe: each action once inside drawer
            acts = pg.evaluate("[...document.querySelectorAll('#drw [data-act]')].map(e=>e.dataset.act)")
            for a in (["dice","rules","msOpen","print"] if app=="player" else ["dice","rules"]):
                check(f"{app} {tag}: drawer action '{a}' exactly once", acts.count(a)==1, acts)
            check(f"{app} {tag}: no Advancement/Export duplicate sections",
                  pg.locator('#drw section[aria-label="Advancement"], #drw section[aria-label="Export"]').count()==0)
            # collapsible: every section has toggle w/ aria-expanded+controls+chevron
            secs = pg.evaluate("""[...document.querySelectorAll('#drw .msec-btn')].map(b=>({k:b.dataset.k,
                exp:b.getAttribute('aria-expanded'), ctl:b.getAttribute('aria-controls'),
                chev:!!b.querySelector('.mchev2'), h:b.getBoundingClientRect().height,
                bodyHidden:document.getElementById(b.getAttribute('aria-controls'))?.hidden}))""")
            check(f"{app} {tag}: all sections collapsible w/ aria+chevron+44px",
                  len(secs)>=4 and all(x["exp"] in ("true","false") and x["ctl"] and x["chev"] and x["h"]>=44
                                       and x["bodyHidden"]==(x["exp"]=="false") for x in secs), secs)
            byk={x["k"]:x["exp"] for x in secs}
            if app=="player":
                check(f"player {tag}: defaults quick+characters+campaigns open, settings/help closed",
                      byk.get("quick")=="true" and byk.get("characters")=="true"
                      and byk.get("settings")=="false" and byk.get("help")=="false", byk)
            else:
                check(f"gm {tag}: defaults tools+campaigns open, help/player closed",
                      byk.get("tools")=="true" and byk.get("campaigns")=="true"
                      and byk.get("help")=="false" and byk.get("player")=="false", byk)
            heads = pg.locator("#drw .msec").all_inner_texts()
            check(f"{app} {tag}: grouped section headings", len(heads) >= 4, heads)
            small = pg.evaluate("""() => [...document.querySelectorAll('#drw button, #drw select, #drw input:not([type=checkbox])')]
                .filter(e => e.offsetParent !== null)
                .map(e => ({t:(e.innerText||e.getAttribute('aria-label')||'').trim().slice(0,30), h:e.getBoundingClientRect().height}))
                .filter(x => x.h < 44)""")
            check(f"{app} {tag}: all visible menu targets >=44px", not small, small)
            pg.screenshot(path=str(SHOTS / f"{app}-menu-{tag}.png"))
            if app == "player":
                check(f"player {tag}: quick actions present",
                      all(x in low for x in ["quick actions", "roll dice", "milestone", "print / pdf"]))
                check(f"player {tag}: current character marked",
                      pg.locator(".chi.cur[aria-current=true]").count() == 1 and "current" in low)
                check(f"player {tag}: character actions labeled",
                      all(x in low for x in ["new character", "duplicate current", "delete"]))
            else:
                check(f"gm {tag}: GM tools nav with descriptions",
                      all(x in low for x in ["gm tools", "party", "scene", "npcs", "conflict", "session"]))
                check(f"gm {tag}: active tab marked Open + aria-current",
                      pg.locator(".mitem.cur[aria-current=page]").count() == 1 and "Open" in txt)
                check(f"gm {tag}: current campaign marked",
                      pg.locator(".chi.cur[aria-current=true]").count() == 1)
                check(f"gm {tag}: header tabs have icons",
                      pg.locator("#tabs button svg").count() == 5)
            # Escape closes + focus returns to menu button
            pg.keyboard.press("Escape"); pg.wait_for_timeout(300)
            check(f"{app} {tag}: Escape closes drawer", pg.locator("#drw.open").count() == 0)
            check(f"{app} {tag}: focus returns to menu button",
                  pg.evaluate("document.activeElement.dataset.act") == "menu")
            check(f"{app} {tag}: no page errors", not errs, errs)
            pg.context.close()

    # GM drawer nav actually switches tab and closes drawer
    pg, errs = new_page("u-gm", 1280, 900)
    pg.goto(BASE + "/gm.html"); pg.wait_for_timeout(1400)
    pg.click("[data-act=menu]"); pg.wait_for_timeout(400)
    pg.click("#drw .mitem[data-k=scene]"); pg.wait_for_timeout(500)
    check("gm drawer nav switches to Scene and closes drawer",
          pg.locator("#drw.open").count() == 0
          and pg.locator("#tabs button[data-k=scene]").get_attribute("aria-selected") == "true")
    # player quick action opens milestone modal
    pg2, errs2 = new_page("u-p1", 1280, 900)
    pg2.goto(BASE + "/index.html"); pg2.wait_for_timeout(1400)
    pg2.click("[data-act=menu]"); pg2.wait_for_timeout(400)
    pg2.click("#drw .qbtn[data-act=msOpen]"); pg2.wait_for_timeout(500)
    check("player quick action opens milestones, drawer closed",
          pg2.locator("#drw.open").count() == 0 and "Milestones" in pg2.locator("#mdl").inner_text())
    check("no page errors in nav actions", not errs and not errs2, errs + errs2)

    # collapse state persists across drawer reopen + reload (player settings)
    pg3, errs3 = new_page("u-p1", 1280, 900)
    pg3.goto(BASE + "/index.html"); pg3.wait_for_timeout(1400)
    pg3.click("[data-act=menu]"); pg3.wait_for_timeout(400)
    pg3.click("#drw .msec-btn[data-k=settings]"); pg3.wait_for_timeout(250)
    check("toggle expands settings + aria sync",
          pg3.locator("#drw .msec-btn[data-k=settings]").get_attribute("aria-expanded")=="true"
          and pg3.evaluate("document.getElementById('mb-settings').hidden")==False)
    pg3.keyboard.press("Escape"); pg3.wait_for_timeout(300)
    pg3.click("[data-act=menu]"); pg3.wait_for_timeout(400)
    check("collapse state survives drawer reopen",
          pg3.locator("#drw .msec-btn[data-k=settings]").get_attribute("aria-expanded")=="true")
    pg3.reload(); pg3.wait_for_timeout(1400)
    pg3.click("[data-act=menu]"); pg3.wait_for_timeout(400)
    check("collapse state survives reload (localStorage)",
          pg3.locator("#drw .msec-btn[data-k=settings]").get_attribute("aria-expanded")=="true"
          and pg3.evaluate("document.getElementById('mb-settings').hidden")==False)
    # keyboard: focus toggle, Enter collapses
    pg3.focus("#drw .msec-btn[data-k=quick]"); pg3.keyboard.press("Enter"); pg3.wait_for_timeout(250)
    check("keyboard Enter toggles section",
          pg3.locator("#drw .msec-btn[data-k=quick]").get_attribute("aria-expanded")=="false")
    check("no page errors in collapse tests", not errs3, errs3)

print("\nFAILURES:", fails if fails else "none")
raise SystemExit(1 if fails else 0)
