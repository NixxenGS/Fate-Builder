"""Upgrade tests (2026-12-12): campaign rename, invite links, update prompt,
rules reference, session recap, GM compel offers, player scene invokes,
clocks, GM private notes, portraits, keyboard shortcuts, email magic-link login.
Serves the repo locally, replaces the Supabase CDN script with
test/mock_supabase.js (a localStorage-backed fake), blocks the network.
Run: ~/workspace/prime-forge-audit/venv/bin/python test/test_upgrades.py
"""
import http.server, threading, functools, pathlib, sys, os, json, base64
from playwright.sync_api import sync_playwright
ROOT = pathlib.Path(__file__).resolve().parent.parent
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
CLOCKROW = "c0000000-0000-4000-8000-0000000000c1"
PORTRAIT = "data:image/jpeg;base64,/9j/2Q=="
def seed():
    pc = {"id": PC, "name": "Rin", "fp": 3, "ro": None, "portrait": PORTRAIT,
          "set": {"base": 3, "free": 3, "cap": 4, "hints": True}, "ss": {"p": "Physique", "m": "Will"},
          "aspects": [{"l": "High Concept", "t": "Wandering Swordswoman"}, {"l": "Trouble", "t": "Owes the Fire Nation"},
                      {"l": "", "t": ""}, {"l": "", "t": ""}, {"l": "", "t": ""}],
          "skills": [{"n": "Fight", "r": 4}, {"n": "Athletics", "r": 3}, {"n": "Physique", "r": 3}, {"n": "Will", "r": 2}],
          "stunts": [], "extras": [], "stress": {"p": [1, 0, 0, 0], "m": [0, 0, 0, 0]},
          "cq": {"mild": {"t": "Bruised ribs", "rec": False}, "mod": {"t": "", "rec": False}, "sev": {"t": "", "rec": False}},
          "adv": [], "notes": []}
    sa = lambda i, t, k, f, n, **kw: {"id": i, "campaign_id": CID, "text": t, "kind": k, "free_invokes": f,
                                      "hidden": False, "sort": n, "created_at": str(n), **kw}
    return {"characters": [{"id": PC, "owner_id": "u-p1", "campaign_id": CID, "name": "Rin", "data": pc,
                            "updated_at": "2026-12-12T00:00:00Z"}],
            "campaigns": [{"id": CID, "name": "Ember Isles", "code": "EMBER1", "gm_id": "u-gm", "scene_name": "The Courtyard"}],
            "campaign_members": [{"campaign_id": CID, "user_id": "u-gm", "role": "gm"},
                                 {"campaign_id": CID, "user_id": "u-p1", "role": "player"}],
            "scene_aspects": [sa("s1", "Smoke Everywhere", "situation", 2, 0),
                              sa("b1", "Off Balance", "boost", 1, 1),
                              sa(CLOCKROW, "The dam breaks", "clock", 2, 900, segments=6)],
            "campaign_events": [], "compel_offers": [],
            "rolls": [{"id": "r1", "campaign_id": CID, "user_id": "u-p1", "who": "Rin", "label": "Fight", "base": 4,
                       "dice": [1, 0, 0, -1], "mods": [], "total": 4, "gm": False, "hidden": False,
                       "created_at": "2026-12-12T01:00:00Z"}],
            "gm_state": [{"campaign_id": CID, "updated_at": "x", "data": {
                "pool": 2, "poolCarry": 0, "hideRolls": False, "npcs": [], "conflict": None,
                "contest": None, "challenge": None,
                "log": [{"id": "l1", "at": 1765500000000, "title": "Session 1", "body": "Rin reached the courtyard."}],
                "clocks": [{"id": "ck1", "pubId": CLOCKROW, "name": "The dam breaks", "seg": 6, "filled": 2, "visible": True},
                           {"id": "ck2", "pubId": "c0000000-0000-4000-8000-0000000000c2", "name": "Secret ritual", "seg": 4, "filled": 3, "visible": False}],
                "notes": {}, "compelLogged": []}}],
            "profiles": [{"id": "u-gm", "display_name": "GM Nix"}, {"id": "u-p1", "display_name": "Player One"}]}

with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=os.environ.get("CHROME") or None, args=["--no-sandbox"])
    def route(r):
        u = r.request.url
        if "jsdelivr" in u: r.fulfill(content_type="application/javascript", body=MOCK)
        elif u.startswith(BASE): r.continue_()
        else: r.abort()
    def new_ctx(w=1280, h=900):
        ctx = b.new_context(viewport={"width": w, "height": h})
        ctx.route("**/*", route)
        ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=BASE)
        ctx.add_init_script(
            "if(!localStorage.__seeded){localStorage.setItem('__mockdb',%s);"
            "localStorage.setItem('fategm-cid','%s');localStorage.setItem('fategm-tab','party');"
            "localStorage.__seeded=1}" % (json.dumps(json.dumps(seed())), CID))
        return ctx

    ctx = new_ctx()
    gm = ctx.new_page(); errs = []
    gm.on("pageerror", lambda e: errs.append("gm: " + str(e)))
    gm.add_init_script("sessionStorage.setItem('__u','u-gm')")
    pl = ctx.new_page()
    pl.on("pageerror", lambda e: errs.append("pl: " + str(e)))
    pl.add_init_script("sessionStorage.setItem('__u','u-p1')")
    gm.goto(BASE + "/gm.html"); gm.wait_for_timeout(1400)
    pl.goto(BASE + "/index.html"); pl.wait_for_timeout(1400)
    db = lambda: gm.evaluate("JSON.parse(localStorage.getItem('__mockdb'))")
    pcd = lambda: db()["characters"][0]["data"]
    toast = lambda pg: pg.locator("#toast").inner_text()

    # ---------- GM party: portrait, rename, invite ----------
    check("gm party card shows portrait", gm.locator(".card.pc img.pthumb").count() == 1)
    gm.fill("#campRename", "Ember Isles II")
    gm.click("[data-form=rename] button"); gm.wait_for_timeout(400)
    check("campaign rename saves", db()["campaigns"][0]["name"] == "Ember Isles II", db()["campaigns"][0]["name"])
    check("rename shows in header", "Ember Isles II" in gm.locator("h1").first.inner_text())
    gm.evaluate("document.querySelector('#campRename').value='x'.repeat(81)")
    gm.click("[data-form=rename] button"); gm.wait_for_timeout(300)
    check("rename over 80 chars refused", db()["campaigns"][0]["name"] == "Ember Isles II" and "1–80" in toast(gm), toast(gm))
    gm.fill("#campRename", "   ")
    gm.click("[data-form=rename] button"); gm.wait_for_timeout(300)
    check("blank rename refused", db()["campaigns"][0]["name"] == "Ember Isles II")
    gm.click("[data-act=copyInvite]"); gm.wait_for_timeout(300)
    clip = gm.evaluate("navigator.clipboard.readText()")
    check("copy invite link has join code", "index.html?join=EMBER1" in clip, clip)

    # ---------- GM private notes ----------
    gm.fill("[data-gmnote]", "SECRET: Rin is the heir.")
    gm.wait_for_timeout(1100)
    check("gm note saved to gm_state", "SECRET" in json.dumps(db()["gm_state"][0]["data"].get("notes", {})))
    pl.reload(); pl.wait_for_timeout(1200)
    check("gm note never reaches player page", "SECRET" not in pl.locator("body").inner_text())
    check("hidden clock never reaches player page", "Secret ritual" not in pl.locator("body").inner_text())
    check("visible clock on player sheet", "The dam breaks" in pl.locator("body").inner_text() and "2/6" in pl.locator("body").inner_text())
    check("clock not listed as scene aspect chip", pl.locator(".sasp", has_text="The dam breaks").count() == 0)

    # ---------- compel offer -> accept ----------
    gm.click("[data-act=compelOpen]"); gm.wait_for_timeout(200)
    gm.fill("#compelNote", "The Fire Nation collects")
    gm.click("[data-form=compel] button[type=submit], [data-form=compel] .btn.pri"); gm.wait_for_timeout(600)
    offers = db()["compel_offers"]
    check("compel offer created pending", len(offers) == 1 and offers[0]["status"] == "pending", offers)
    pl.wait_for_timeout(800)
    check("player sees compel banner", "Compel offered" in pl.locator("body").inner_text())
    check("banner names aspect + note", "Wandering Swordswoman" in pl.locator("body").inner_text()
          and "Fire Nation collects" in pl.locator("body").inner_text())
    pl.click("[data-act=compelResp][data-v='1']"); pl.wait_for_timeout(700)
    check("accept: +1 fate point in db", pcd()["fp"] == 4, pcd()["fp"])
    check("accept: offer resolved + event logged", db()["compel_offers"][0]["status"] == "accepted"
          and any(e["kind"] == "compel" for e in db()["campaign_events"]))
    again = pl.evaluate("""async () => { const sb = window.supabase.createClient();
        const r = await sb.rpc('respond_compel', {p_offer: %s, p_accept: true});
        return r.error ? r.error.message : 'no error'; }""" % json.dumps(offers[0]["id"]))
    check("double-accept refused by RPC", "already answered" in again and pcd()["fp"] == 4, again)
    gm.wait_for_timeout(800)
    check("gm sees resolved compel + session log entry",
          "accepted" in gm.locator("body").inner_text()
          and any("Compel accepted" in x["title"] for x in db()["gm_state"][0]["data"]["log"]))

    # ---------- compel refuse, and refuse blocked at 0 FP ----------
    def send_compel():
        gm.click("[data-act=compelOpen]"); gm.wait_for_timeout(200)
        gm.click("[data-form=compel] .btn.pri"); gm.wait_for_timeout(600); pl.wait_for_timeout(600)
    send_compel()
    pl.click("[data-act=compelResp][data-v='0']"); pl.wait_for_timeout(700)
    check("refuse: -1 fate point", pcd()["fp"] == 3 and db()["compel_offers"][-1]["status"] == "refused", pcd()["fp"])
    gm.evaluate("""() => { const d = JSON.parse(localStorage.getItem('__mockdb'));
        d.characters[0].data.fp = 0; d.characters[0].data.gmrev = (d.characters[0].data.gmrev||0) + 1;
        localStorage.setItem('__mockdb', JSON.stringify(d)); }""")
    pl.reload(); pl.wait_for_timeout(1200)
    send_compel()
    check("refuse disabled at 0 FP with explanation",
          pl.locator("[data-act=compelResp][data-v='0']").is_disabled()
          and "must accept" in pl.locator("body").inner_text())
    pl.click("[data-act=compelResp][data-v='1']"); pl.wait_for_timeout(700)
    check("accept at 0 FP gives 1", pcd()["fp"] == 1, pcd()["fp"])

    # ---------- player scene invokes ----------
    pl.click("[data-act=dice]"); pl.wait_for_timeout(300)
    check("roll panel lists scene free invokes", pl.locator("#roll [data-act=sceneInv][data-id=s1]").count() == 2)
    pl.click("#roll [data-act=sceneInv][data-id=s1][data-m='2']"); pl.wait_for_timeout(600)
    sa = {a["id"]: a for a in db()["scene_aspects"]}
    check("scene invoke decrements server-side", sa["s1"]["free_invokes"] == 1, sa["s1"])
    pl.click("#roll [data-act=sceneInv][data-id=b1][data-m='2']"); pl.wait_for_timeout(600)
    check("spent boost is removed server-side", "b1" not in {a["id"] for a in db()["scene_aspects"]})
    pl.keyboard.press("Escape"); pl.wait_for_timeout(200)

    # ---------- clocks in GM scene tab ----------
    gm.click("[data-act=tab][data-k=scene]"); gm.wait_for_timeout(400)
    check("gm scene shows both clocks, hidden marked",
          gm.locator(".clock").count() == 2 and gm.locator(".clock.hid").count() == 1)
    check("clock rows not shown as aspects", gm.locator(".sa input[value='The dam breaks']").count() == 0)
    gm.click(".clock:not(.hid) [data-act=clockSet][data-v='3']"); gm.wait_for_timeout(600)
    sa = {a["id"]: a for a in db()["scene_aspects"]}
    check("ticking visible clock publishes", sa[CLOCKROW]["free_invokes"] == 3, sa.get(CLOCKROW))
    check("hidden clock absent from scene_aspects", all(a["text"] != "Secret ritual" for a in db()["scene_aspects"]))
    pl.wait_for_timeout(700)
    check("player clock updates live to 3/6", "3/6" in pl.locator("body").inner_text())
    gm.fill("#clockName", "The tide turns"); gm.select_option("#clockSeg", "4")
    gm.click("[data-form=clock] .btn.pri"); gm.wait_for_timeout(700)
    check("new clock added + published", any(a["text"] == "The tide turns" and a["kind"] == "clock" and a["segments"] == 4
                                             for a in db()["scene_aspects"]))
    gm.locator(".clock", has_text="The tide turns").locator("[data-act=clockVis]").click(); gm.wait_for_timeout(600)
    check("hiding a clock unpublishes it", all(a["text"] != "The tide turns" for a in db()["scene_aspects"]))

    # ---------- session recap ----------
    gm.click("[data-act=tab][data-k=session]"); gm.wait_for_timeout(400)
    recap = gm.locator("#recapText").input_value()
    for needle in ["Ember Isles II", "Rin", "fate points", "Session 1", "Recent rolls", "The dam breaks 3/6", "Compels:"]:
        check(f"recap contains {needle!r}", needle in recap, recap[:200])
    check("recap marks hidden clock", "Secret ritual 3/4 [hidden]" in recap)
    gm.click("[data-act=recapCopy]"); gm.wait_for_timeout(300)
    check("recap copied to clipboard", "session recap" in gm.evaluate("navigator.clipboard.readText()"))

    # ---------- rules reference + shortcuts (GM) ----------
    gm.locator("body").click(position={"x": 5, "y": 5})
    gm.keyboard.press("?"); gm.wait_for_timeout(300)
    check("? opens rules reference", gm.locator("#mdl.open").count() == 1 and "Fate Core reference" in gm.locator("#mdl").inner_text())
    gm.fill("#rulesQ", "compel"); gm.wait_for_timeout(200)
    rtxt = gm.locator("#rulesList").inner_text()
    check("rules search filters to compels", "Compels" in rtxt and "The ladder" not in rtxt)
    gm.fill("#rulesQ", "zzzz"); gm.wait_for_timeout(200)
    check("rules search empty state", "Nothing matches" in gm.locator("#rulesList").inner_text())
    gm.click("#mdl [data-act=rulesClose]"); gm.wait_for_timeout(200)
    gm.click("[data-act=tab][data-k=party]"); gm.wait_for_timeout(300)
    gm.focus("#campRename"); gm.keyboard.press("d"); gm.wait_for_timeout(200)
    check("shortcut does not fire while typing", gm.locator("#roll.open").count() == 0)
    gm.evaluate("document.activeElement.blur()")
    gm.keyboard.press("2"); gm.wait_for_timeout(300)
    check("number key switches GM tab", "Scene" in gm.locator("h1").first.inner_text())
    gm.keyboard.press("d"); gm.wait_for_timeout(300)
    check("D rolls dice (GM)", gm.locator("#roll.open").count() == 1)
    gm.keyboard.press("Escape")

    # ---------- update prompt + version (GM) ----------
    gm.evaluate("dispatchEvent(new CustomEvent('fate:update-available'))"); gm.wait_for_timeout(200)
    check("update prompt shows", gm.locator("#updBar:not([hidden])").count() == 1
          and "New version available" in gm.locator("#updBar").inner_text())
    gm.click("[data-act=updDismiss]"); gm.wait_for_timeout(200)
    check("update prompt dismisses", gm.locator("#updBar[hidden]").count() == 1)
    gm.click("[data-act=menu]"); gm.wait_for_timeout(300)
    check("version line in GM menu", "Version 2026.12.13.7" in gm.locator("#drw").inner_text())
    gm.click("[data-act=closeMenu]")

    # ---------- player rules/shortcuts/portrait upload ----------
    pl.focus("#f-name"); pl.keyboard.press("d"); pl.wait_for_timeout(200)
    check("player shortcut does not fire while typing", pl.locator("#roll.open").count() == 0)
    pl.evaluate("document.activeElement.blur()")
    pl.keyboard.press("?"); pl.wait_for_timeout(300)
    check("player ? opens rules", pl.locator("#mdl.open").count() == 1)
    pl.fill("#rulesQ", "ladder"); pl.wait_for_timeout(200)
    check("player rules search works", "Legendary" in pl.locator("#rulesList").inner_text())
    pl.click("#mdl [data-act=rulesClose]"); pl.wait_for_timeout(200)
    png = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII=")
    pl.locator("#portraitFile").set_input_files({"name": "rin.png", "mimeType": "image/png", "buffer": png})
    pl.wait_for_timeout(900)
    src = pl.locator(".port img").get_attribute("src") or ""
    check("portrait upload compresses to small jpeg data URL",
          src.startswith("data:image/jpeg;base64,") and len(src) <= 100000, src[:60])
    pl.click("[data-act=portraitDel]"); pl.wait_for_timeout(300)
    check("portrait remove works", pl.locator(".port img").count() == 0)

    # ---------- mobile no h-scroll ----------
    for pg, name in [(gm, "gm"), (pl, "player")]:
        pg.set_viewport_size({"width": 390, "height": 844}); pg.wait_for_timeout(400)
        over = pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        check(f"{name} mobile no h-scroll", over <= 1, over)
        pg.set_viewport_size({"width": 1280, "height": 900})
    check("no page errors (main flow)", not errs, errs)
    ctx.close()

    # ---------- invite link flow (signed out -> sign in -> prefilled join) ----------
    ctx2 = new_ctx(); pg = ctx2.new_page(); errs2 = []
    pg.on("pageerror", lambda e: errs2.append(str(e)))
    pg.goto(BASE + "/index.html?join=EMBER1"); pg.wait_for_timeout(1400)
    check("invite opens menu with code ready", "Invite code" in pg.locator("body").inner_text()
          and "EMBER1" in pg.locator("body").inner_text())
    check("join param cleared from URL", "join=" not in pg.url, pg.url)
    pg.evaluate("window.__login('u-p1')"); pg.wait_for_timeout(1500)
    check("join code prefilled after sign-in", pg.locator("#joinCode").input_value() == "EMBER1",
          pg.locator("#joinCode").input_value() if pg.locator("#joinCode").count() else "no input")
    pg.click("[data-form=join] button"); pg.wait_for_timeout(800)
    check("join via invite works + pending cleared", "Joined" in toast(pg)
          and pg.evaluate("localStorage.getItem('fate-pending-join')") is None, toast(pg))
    check("no page errors (invite)", not errs2, errs2)
    ctx2.close()

    # ---------- email magic-link UI (both apps, signed out) ----------
    ctx3 = new_ctx(); pg = ctx3.new_page()
    pg.goto(BASE + "/gm.html"); pg.wait_for_timeout(1200)
    pg.fill("#emailIn", "gm@example.com"); pg.click("[data-form=email] button"); pg.wait_for_timeout(500)
    otp = pg.evaluate("window.__otp")
    check("gm email login calls signInWithOtp with gm redirect",
          otp and otp["email"] == "gm@example.com" and otp["options"]["emailRedirectTo"].endswith("/gm.html"), otp)
    check("gm email sent state shown", "Check" in pg.locator("body").inner_text() and "gm@example.com" in pg.locator("body").inner_text())
    pg2 = ctx3.new_page()
    pg2.goto(BASE + "/index.html"); pg2.wait_for_timeout(1200)
    pg2.click("[data-act=menu]"); pg2.wait_for_timeout(300)
    pg2.fill("#emailIn", "player@example.com"); pg2.click("[data-form=email] button"); pg2.wait_for_timeout(500)
    otp2 = pg2.evaluate("window.__otp")
    check("player email login calls signInWithOtp with player redirect",
          otp2 and otp2["email"] == "player@example.com" and otp2["options"]["emailRedirectTo"].endswith("/index.html"), otp2)
    check("player email sent state shown", "player@example.com" in pg2.locator("#drw").inner_text())
    check("version line in player menu", "Version 2026.12.13.7" in pg2.locator("#drw").inner_text())
    ctx3.close()

    # ---------- malformed portrait is rejected ----------
    ctx4 = b.new_context(viewport={"width": 390, "height": 844}); ctx4.route("**/*", route)
    evil = {"v": 1, "cur": PC, "mode": "build", "list": [{
        "id": PC, "name": "Evil", "desc": "", "fp": 3, "portrait": 'x" onerror="window.__pwned=1',
        "set": {"cap": 4, "base": 3, "free": 3, "hints": True},
        "aspects": [{"l": "High Concept", "t": "Bad"}], "skills": [], "stunts": [], "extras": [],
        "stress": {"p": [0, 0, 0, 0], "m": [0, 0, 0, 0]}, "cq": {}, "notes": []}]}
    ctx4.add_init_script("localStorage.setItem('fatecore-sheet-v1', %s)" % json.dumps(json.dumps(evil)))
    pg = ctx4.new_page(); errs4 = []
    pg.on("pageerror", lambda e: errs4.append(str(e)))
    pg.goto(BASE + "/index.html"); pg.wait_for_timeout(1200)
    check("malformed portrait not rendered, no execution",
          pg.locator(".port img").count() == 0 and pg.evaluate("window.__pwned") is None and not errs4, errs4)
    over = pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check("player mobile no h-scroll (portrait UI)", over <= 1, over)
    ctx4.close()

    # ---------- desktop layout: single party card fills the grid ----------
    ctx5 = new_ctx(1438, 890); pg = ctx5.new_page()
    pg.add_init_script("sessionStorage.setItem('__u','u-gm')")
    pg.goto(BASE + "/gm.html"); pg.wait_for_timeout(1300)
    lay = pg.evaluate("""()=>{const c=document.querySelector('.card.pc').getBoundingClientRect();
      const g=document.querySelector('.grid').getBoundingClientRect();
      const nm=document.querySelector('.pcn b').getBoundingClientRect();
      return {frac:c.width/g.width, nameH:nm.height,
              over:document.documentElement.scrollWidth-document.documentElement.clientWidth}}""")
    check("single party card fills grid width on desktop", lay["frac"] > 0.9, lay)
    check("party card name on one line on desktop", lay["nameH"] < 40, lay)
    check("gm desktop no h-scroll", lay["over"] <= 1, lay)
    pg.set_viewport_size({"width": 800, "height": 900}); pg.wait_for_timeout(400)
    over8 = pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check("gm mid-width (800) no h-scroll", over8 <= 1, over8)
    pg.set_viewport_size({"width": 390, "height": 844}); pg.wait_for_timeout(400)
    over3 = pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    check("gm mobile no h-scroll (party card)", over3 <= 1, over3)
    ctx5.close(); b.close()


print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
