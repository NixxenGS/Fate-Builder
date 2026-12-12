"""GM app tests: conflict tracker exchanges (Fate Core pp. 155-170, 216) and NPC extras/stunt templates (pp. 215-220, 269-280).
Serves the repo locally, replaces the Supabase CDN script with test/mock_supabase.js (a localStorage-backed fake), blocks the network.
Run: python test/test_gm_conflict.py   (set CHROME=/path/to/chrome to use a system browser)
"""
import http.server, threading, functools, pathlib, sys, os, json
from playwright.sync_api import sync_playwright
ROOT = pathlib.Path(__file__).resolve().parent.parent
Handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
Handler.log_message = lambda *a, **k: None
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
MOCK = (ROOT / "test" / "mock_supabase.js").read_text()
fails = []
def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra and not cond else ""))
    if not cond: fails.append(name)

CID = "c0000000-0000-4000-8000-000000000001"; PC = "a0000000-0000-4000-8000-000000000001"
KAIDA_STUNTS = ["Fire Whip: +2 to Shoot attacks within one zone", "Flame Step: once per scene move two zones",
                "Blazing Glare: +2 Provoke when flames are visible", "Inner Heat: ignore cold-based aspects"]
KAIDA_NOTES = "Discipline: once per conflict, when she takes a consequence, she can clear one stress box."
def seed():
    pc = {"id": PC, "name": "Rin", "fp": 3, "ro": None, "set": {"base": 3, "free": 3, "cap": 4}, "ss": {"p": "Physique", "m": "Will"},
          "aspects": [{"l": "High Concept", "t": "Wandering Swordswoman"}, {"l": "Trouble", "t": "Owes the Fire Nation"}],
          "skills": [{"n": "Fight", "r": 4}, {"n": "Athletics", "r": 3}, {"n": "Physique", "r": 3}, {"n": "Will", "r": 2}, {"n": "Notice", "r": 2}, {"n": "Empathy", "r": 1}, {"n": "Provoke", "r": 1}],
          "stunts": [], "extras": [{"cat": "weapon", "name": "Jian", "costT": "free", "comps": [{"k": "rating", "kind": "Weapon", "v": 2}]}],
          "stress": {"p": [0, 0, 0, 0], "m": [0, 0, 0, 0]}, "cq": {"mild": {"t": "", "rec": False}, "mod": {"t": "", "rec": False}, "sev": {"t": "", "rec": False}}, "adv": []}
    kaida = {"id": "kaida1", "name": "Kaida", "kind": "main", "group": 1, "aspects": ["Firebending Prodigy of the Inner Court", "Pride Before the Fall", "", "", ""],
             "skills": [{"n": "Shoot", "r": 4}, {"n": "Fight", "r": 2}, {"n": "Athletics", "r": 3}, {"n": "Will", "r": 3}, {"n": "Notice", "r": 3}, {"n": "Physique", "r": 2}, {"n": "Provoke", "r": 2}],
             "stunts": list(KAIDA_STUNTS), "stress": [{"n": "Physical", "b": [0, 0, 0]}, {"n": "Mental", "b": [0, 0, 0, 0]}],
             "cq": [{"v": 2, "t": ""}, {"v": 4, "t": ""}, {"v": 6, "t": ""}, {"v": 8, "t": ""}], "notes": KAIDA_NOTES}
    mob = {"id": "mob1", "name": "Fire Nation Soldiers", "kind": "nameless", "q": "fair", "group": 3, "aspects": ["Drilled Formation"],
           "skills": [{"n": "Shoot", "r": 2}, {"n": "Athletics", "r": 1}], "stunts": [], "stress": [{"n": "Stress", "b": [0]}], "cq": [], "notes": ""}
    sup = {"id": "sup1", "name": "Lieutenant Hao", "kind": "supporting", "group": 1, "aspects": ["Loyal Lieutenant", "", ""],
           "skills": [{"n": "Fight", "r": 3}, {"n": "Athletics", "r": 2}, {"n": "Will", "r": 1}, {"n": "Notice", "r": 1}],
           "stunts": ["Shield Wall: +2 to defend allies"], "stress": [{"n": "Physical", "b": [0, 0]}, {"n": "Mental", "b": [0, 0]}], "cq": [{"v": 2, "t": ""}], "notes": ""}
    sa = lambda i, t, k, f, n: {"id": i, "campaign_id": CID, "text": t, "kind": k, "free_invokes": f, "hidden": False, "sort": n, "created_at": str(n)}
    return {"characters": [{"id": PC, "owner_id": "u-p1", "campaign_id": CID, "name": "Rin", "data": pc, "updated_at": "2026-12-12T00:00:00Z"}],
            "campaigns": [{"id": CID, "name": "Ember Isles", "code": "EMBER1", "gm_id": "u-gm", "scene_name": "The Courtyard"}],
            "campaign_members": [{"campaign_id": CID, "user_id": "u-gm", "role": "gm"}, {"campaign_id": CID, "user_id": "u-p1", "role": "player"}],
            "scene_aspects": [sa("z1", "Gatehouse", "zone", 0, 0), sa("z2", "Courtyard", "zone", 0, 1), sa("z3", "Throne Room", "zone", 0, 2),
                              sa("s1", "Smoke Everywhere", "situation", 1, 3), sa("b1", "Off Balance", "boost", 1, 4)],
            "campaign_events": [], "rolls": [],
            "gm_state": [{"campaign_id": CID, "data": {"pool": 2, "poolCarry": 0, "hideRolls": False, "npcs": [kaida, mob, sup], "conflict": None, "contest": None, "challenge": None, "log": []}, "updated_at": "x"}],
            "profiles": [{"id": "u-gm", "display_name": "GM Nix"}, {"id": "u-p1", "display_name": "Player One"}]}

with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=os.environ.get("CHROME") or None, args=["--no-sandbox"])
    ctx = b.new_context(viewport={"width": 1280, "height": 900})
    pg = ctx.new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    def route(r):
        u = r.request.url
        if "jsdelivr" in u: r.fulfill(content_type="application/javascript", body=MOCK)
        elif u.startswith(f"http://127.0.0.1:{port}"): r.continue_()
        else: r.abort()
    pg.route("**/*", route)
    pg.add_init_script("if(!sessionStorage.__seeded){localStorage.setItem('__mockdb',%s);localStorage.setItem('fategm-cid','%s');localStorage.setItem('fategm-tab','npcs');localStorage.setItem('fategm-mode','conflict');sessionStorage.setItem('__u','u-gm');sessionStorage.__seeded=1}" % (json.dumps(json.dumps(seed())), CID))
    pg.goto(f"http://127.0.0.1:{port}/gm.html"); pg.wait_for_timeout(1200)
    db = lambda: pg.evaluate("JSON.parse(localStorage.getItem('__mockdb'))")
    gm = lambda: db()["gm_state"][0]["data"]
    npc = lambda i: next(n for n in gm()["npcs"] if n["id"] == i)
    pcd = lambda: db()["characters"][0]["data"]
    sa = lambda i: next((a for a in db()["scene_aspects"] if a["id"] == i), None)
    def saved(): pg.wait_for_timeout(950)
    def clk(sel): pg.click(sel); pg.wait_for_timeout(120)
    toast = lambda: pg.locator("#toast").inner_text()
    card = lambda name: pg.locator("details.npc", has=pg.locator("summary b", has_text=name))

    # ================= NPC editor =================
    pg.evaluate("document.querySelectorAll('details.npc').forEach(d=>d.open=true)")
    k = card("Kaida")
    vals = [k.locator(f"textarea[data-p='stunts.{j}']").input_value() for j in range(4)]
    check("legacy NPC: plain-text stunts load unchanged as Freeform", vals == KAIDA_STUNTS, vals)
    check("legacy NPC: notes (Discipline) unchanged", k.locator("textarea[data-p=notes]").input_value() == KAIDA_NOTES)
    check("main NPC shows refresh math (3 −1 stunt = 2)", "Refresh 3 −1 stunt = 2" in k.locator(".nbud").inner_text(), k.locator(".nbud").inner_text())
    clk("details.npc:has(summary b:text-is('Kaida')) [data-act=npcAddStunt][data-k=bonus]")
    check("adding a +2 bonus stunt takes refresh to 1", "= 1" in card("Kaida").locator(".nbud").inner_text())
    clk("details.npc:has(summary b:text-is('Kaida')) [data-act=npcAddStunt][data-k=action]"); saved()
    check("refresh floor blocks a stunt below 1 for a main NPC", len(npc("kaida1")["stunts"]) == 5 and "below 1" in toast(), toast())
    clk("details.npc:has(summary b:text-is('Kaida')) [data-act=nxAdd][data-k=power]"); saved()
    check("Power extra (1 refresh) blocked at refresh 1", len(npc("kaida1")["extras"]) == 0)
    clk("details.npc:has(summary b:text-is('Kaida')) [data-act=nxAdd][data-k=weapon]"); saved()
    ex = npc("kaida1")["extras"]
    check("Weapon / Armor preset adds a Weapon:2 rating element", len(ex) == 1 and ex[0]["comps"][0]["k"] == "rating" and ex[0]["comps"][0]["v"] == 2)
    pg.select_option("details.npc:has(summary b:text-is('Kaida')) select[data-p='extras.0.costT']", "refresh"); saved()
    check("changing an extra's cost to refresh is reverted at the floor", npc("kaida1")["extras"][0]["costT"] == "free")
    base = card("Kaida").locator("input[data-p='ref.base']"); base.fill("2"); saved()
    check("lowering base refresh below the floor is reverted", npc("kaida1")["ref"]["base"] == 3 and base.input_value() == "3")
    pg.select_option("details.npc:has(summary b:text-is('Kaida')) select[data-npaddcomp]", "skill"); saved()
    check("extra elements can be added (Skill)", [c["k"] for c in npc("kaida1")["extras"][0]["comps"]] == ["rating", "skill"])
    pg.select_option("details.npc:has(summary b:text-is('Kaida')) select[data-npstype][data-j='0']", "bonus"); saved()
    s0 = npc("kaida1")["stunts"][0]
    check("picking a template converts a legacy stunt and keeps its text", isinstance(s0, dict) and s0["type"] == "bonus" and s0["text"] == KAIDA_STUNTS[0])
    card("Kaida").locator("input[data-p='stunts.4.because']").fill("trained in the Royal Academy"); saved()
    check("template stunt fields save", npc("kaida1")["stunts"][4]["because"] == "trained in the Royal Academy")
    check("untouched legacy stunts stay plain text", npc("kaida1")["stunts"][1:4] == KAIDA_STUNTS[1:4] and npc("kaida1")["notes"] == KAIDA_NOTES)
    clk("details.npc:has(summary b:text-is('Lieutenant Hao')) [data-act=npcAddStunt][data-k=bonus]"); saved()
    hb = card("Lieutenant Hao").locator(".nbud")
    check("supporting NPC: over the book's 1-stunt budget is flagged, not blocked", len(npc("sup1")["stunts"]) == 2 and "2 of 1" in hb.inner_text() and "w" in (hb.get_attribute("class") or ""))
    check("nameless NPC: budget 0 stunts shown", "0 of 0" in card("Fire Nation Soldiers").locator(".nbud").inner_text())
    check("no page errors (NPC editor)", not errs, errs)

    # ================= conflict tracker =================
    clk("[data-act=tab][data-k=conflict]")
    for r in ["npc:kaida1", "npc:mob1"]: pg.check(f"[data-cref='{r}']")
    clk("[data-act=cStart]"); pg.wait_for_timeout(200)
    row = lambda name: pg.locator(".crow", has=pg.locator(".cn b", has_text=name))
    check("rows show physical and mental stress for PCs and NPCs", row("Rin").locator(".ctrk").count() == 2 and row("Kaida").locator(".ctrk").count() == 2)
    ri = lambda name: [b2.inner_text() for b2 in pg.locator(".crow .cn b").all()].index(name)
    # zones
    pg.select_option(f"[data-czone='{ri('Rin')}']", "z1"); saved()
    check("first placement in a zone is free", next(p for p in gm()["conflict"]["list"] if p["ref"] == "pc:" + PC)["zone"] == "z1")
    pg.select_option(f"[data-czone='{ri('Rin')}']", "z2"); pg.wait_for_timeout(150)
    check("moving one zone offers a free move", row("Rin").locator("[data-act=cMvFree]").count() == 1)
    clk(f".crow:nth-child({ri('Rin')+1}) [data-act=cMvFree]"); saved()
    check("free move updates the zone", next(p for p in gm()["conflict"]["list"] if p["ref"] == "pc:" + PC)["zone"] == "z2")
    pg.select_option(f"[data-czone='{ri('Kaida')}']", "z1"); pg.wait_for_timeout(150)
    pg.select_option(f"[data-czone='{ri('Kaida')}']", "z3"); pg.wait_for_timeout(150)
    check("moving two zones needs an overcome (no free move)", row("Kaida").locator("[data-act=cMvFree]").count() == 0 and row("Kaida").locator("[data-act=cMvRoll]").count() == 1)
    clk(f".crow:nth-child({ri('Kaida')+1}) [data-act=cMvRoll]")
    x = pg.locator("#xch")
    check("overcome to move: Athletics vs Fair (+2) for two zones", pg.input_value("[data-xsk=a]") == "Athletics" and "Fair (+2)" in x.locator(".xdiff").inner_text())
    pg.fill("[data-xman=a]", "3"); pg.wait_for_timeout(600)
    clk("[data-act=xMove]"); saved()
    check("successful overcome moves them", next(p for p in gm()["conflict"]["list"] if p["ref"] == "npc:kaida1")["zone"] == "z3")
    clk("#xch [data-act=xDone]")
    # attack: success with style, weapon, less-for-boost, apply hit
    clk(f".crow:nth-child({ri('Kaida')+1}) [data-act=xNew]")
    check("Act opens an exchange: Kaida's Shoot vs Rin's Athletics", pg.input_value("[data-xsk=a]") == "Shoot" and pg.input_value("[data-xref=b]") == "pc:" + PC and pg.input_value("[data-xsk=b]") == "Athletics")
    check("weapon rating read from the NPC's Weapon extra", pg.locator(".xwa b").first.inner_text() == "2")
    pg.fill("[data-xman=a]", "5"); pg.fill("[data-xman=b]", "2"); pg.wait_for_timeout(700)
    out = pg.locator("#xch .rout").inner_text()
    check("success with style by 3; Weapon:2 makes it a 5-shift hit", "Success with style by 3" in out and "for 5 shifts" in out, out)
    pg.check("[data-xlfb]"); pg.wait_for_timeout(200)
    check("one less for a boost: 4 shifts and a boost button", pg.input_value("[data-xsh]") == "4" and pg.locator("[data-act=xBoost][data-k=a]").count() == 1)
    opts = pg.locator("#xch .hopt button").all_inner_texts()
    check("absorb options for a 4-shift physical hit", "Stress box 4" in opts and any("Moderate" in o for o in opts), opts)
    clk(f"#xch .hopt button:text-is('Stress box 4')"); clk("[data-act=xApply]"); saved()
    check("applying marks the PC's box 4 (via the GM play-stat RPC)", pcd()["stress"]["p"] == [0, 0, 0, 1], pcd()["stress"])
    clk("[data-act=xBoost][data-k=a]"); pg.fill("#xBoostName", "Pinned Down"); pg.press("#xBoostName", "Enter"); pg.wait_for_timeout(400)
    check("boost goes on the scene with one free invoke", any(a["text"] == "Pinned Down" and a["kind"] == "boost" and a["free_invokes"] == 1 for a in db()["scene_aspects"]))
    clk("#xch [data-act=xDone]")
    # invokes: GM fate point, free invokes on scene aspects, boosts, PC fate point, undo
    clk(f".crow:nth-child({ri('Kaida')+1}) [data-act=xNew]")
    clk("[data-act=xRoll][data-s=a]"); pg.wait_for_timeout(300)
    check("rolling logs to the shared dice log", any(r2["who"] == "Kaida" for r2 in db()["rolls"]))
    clk("#xch .xs >> nth=0 >> [data-act=xInv][data-k=fp][data-m='2']"); saved()
    check("GM fate point invoke: +2 and the pool drops", gm()["pool"] == 1 and "invoked +2" in pg.locator("#xch .xm").first.inner_text())
    clk("#xch .xs >> nth=0 >> .xfa:has-text('Smoke Everywhere') [data-m='2']"); pg.wait_for_timeout(400)
    check("free invoke uses the scene aspect's invoke", sa("s1")["free_invokes"] == 0)
    clk("#xch .xs >> nth=0 >> .xfa:has-text('Off Balance') [data-m='r']"); pg.wait_for_timeout(400)
    check("boost reroll removes the boost", sa("b1") is None and "(reroll)" in pg.locator("#xch .xm").first.inner_text())
    clk("#xch .xs >> nth=0 >> [data-act=xUndo]"); pg.wait_for_timeout(500)
    check("undo brings a used boost back", any(a["text"] == "Off Balance" and a["kind"] == "boost" for a in db()["scene_aspects"]))
    clk("#xch .xs >> nth=0 >> [data-act=xUndo]"); pg.wait_for_timeout(400)
    clk("#xch .xs >> nth=0 >> [data-act=xUndo]"); saved()
    check("undo refunds the free invoke and the GM point", sa("s1")["free_invokes"] == 1 and gm()["pool"] == 2)
    clk("#xch .xs >> nth=1 >> [data-act=xInv][data-k=fp][data-m='2']"); pg.wait_for_timeout(500)
    check("PC invoke spends the player's fate point", pcd()["fp"] == 2, pcd()["fp"])
    clk("#xch .xs >> nth=1 >> [data-act=xUndo]"); pg.wait_for_timeout(500)
    check("undo refunds the player's fate point", pcd()["fp"] == 3)
    # tie and defend with style
    clk("[data-act=xW][data-d='-1']"); clk("[data-act=xW][data-d='-1']")
    pg.fill("[data-xman=a]", "3"); pg.fill("[data-xman=b]", "3"); clk("[data-act=xClear][data-s=a]"); pg.wait_for_timeout(700)
    out = pg.locator("#xch .rout").inner_text()
    check("attack tie (no weapon): no harm, attacker gets a boost", "Tie" in out and "Kaida gets a boost" in out, out)
    pg.fill("[data-xman=a]", "1"); pg.fill("[data-xman=b]", "4"); pg.wait_for_timeout(700)
    check("defend with style: defender gets a boost", "Rin defends with style" in pg.locator("#xch .rout").inner_text() and pg.locator("[data-act=xBoost][data-k=b]").count() == 1)
    clk("#xch [data-act=xDone]")
    # full defense
    clk(f".crow:nth-child({ri('Rin')+1}) [data-act=cFd]"); saved()
    clk(f".crow:nth-child({ri('Kaida')+1}) [data-act=xNew]")
    pg.fill("[data-xman=a]", "4"); pg.fill("[data-xman=b]", "2"); pg.wait_for_timeout(700)
    check("full defense adds +2 to the defense", "full defense +2" in pg.locator("#xch .xm").nth(1).inner_text() and pg.locator("#xch .xt b").nth(1).inner_text() == "+4")
    clk("#xch [data-act=xDone]")
    for _ in range(4):
        cur = pg.locator(".crow.cur .cn b").inner_text()
        if cur == "Rin": break
        clk("[data-act=cNext]")
    saved()
    check("full defense ends when their turn comes round", next(p for p in gm()["conflict"]["list"] if p["ref"] == "pc:" + PC)["fd"] is False)
    # mental attack
    clk(f".crow:nth-child({ri('Kaida')+1}) [data-act=xNew]")
    clk("[data-act=xHt][data-k=mental]")
    check("mental attack defaults: Provoke vs Will", pg.input_value("[data-xsk=a]") == "Provoke" and pg.input_value("[data-xsk=b]") == "Will")
    clk("[data-act=xW][data-d='-1']"); clk("[data-act=xW][data-d='-1']")
    pg.fill("[data-xman=a]", "4"); pg.fill("[data-xman=b]", "1"); pg.wait_for_timeout(700)
    clk("#xch .hopt button:text-is('Stress box 3')"); clk("[data-act=xApply]"); saved()
    check("mental hit marks the mental track", pcd()["stress"]["m"] == [0, 0, 1, 0], pcd()["stress"])
    clk("#xch [data-act=xDone]")
    # consequence, then concession pays 1 + 1 per consequence taken in this conflict
    clk(f".crow:nth-child({ri('Kaida')+1}) [data-act=xNew]")
    clk("[data-act=xW][data-d='-1']"); clk("[data-act=xW][data-d='-1']")
    pg.fill("[data-xman=a]", "7"); pg.fill("[data-xman=b]", "1"); pg.wait_for_timeout(700)
    opts = pg.locator("#xch .hopt button").all_inner_texts()
    pick = next(o for o in opts if o.startswith("Moderate") or ("Moderate" in o and "box" in o))
    clk(f"#xch .hopt button:text-is('{pick}')")
    pg.fill("[data-xcq=mod]", "Burned Shoulder"); clk("[data-act=xApply]"); saved()
    check("consequence written to the PC with a timestamp", pcd()["cq"]["mod"]["t"] == "Burned Shoulder" and pcd()["cq"]["mod"]["at"] > 0)
    check("consequence shows on the tracker row", "Moderate: Burned Shoulder" in row("Rin").inner_text())
    clk("#xch [data-act=xDone]")
    fp0 = pcd()["fp"]; clk(f".crow:nth-child({ri('Rin')+1}) [data-act=cConcede]"); pg.wait_for_timeout(600)
    check("concession: 1 + 1 per consequence taken in the conflict", pcd()["fp"] == fp0 + 2, (fp0, pcd()["fp"]))
    # mob overflow
    clk(f".crow:nth-child({ri('Kaida')+1}) [data-act=xNew]")
    pg.select_option("[data-xref=b]", "npc:mob1"); pg.wait_for_timeout(150)
    clk("[data-act=xW][data-d='-1']"); clk("[data-act=xW][data-d='-1']")
    pg.fill("[data-xman=a]", "6"); pg.fill("[data-xman=b]", "1"); pg.wait_for_timeout(700)
    prev = pg.locator("#xch .xp").inner_text()
    check("mob preview: 5 shifts drop two Fair soldiers, the third marks box 1", "Takes out 2 of 3" in prev and "box 1" in prev, prev)
    clk("[data-act=xApply]"); saved()
    m = npc("mob1")
    check("mob hit applied: group 3 → 1, box 1 marked", m["group"] == 1 and m["stress"][0]["b"] == [1], (m["group"], m["stress"]))
    clk("#xch [data-act=xDone]")
    # create an advantage with style
    clk(f".crow:nth-child({ri('Kaida')+1}) [data-act=xNew]")
    pg.select_option("[data-xact]", "create an advantage"); pg.wait_for_timeout(150)
    pg.fill("[data-xman=a]", "5"); pg.fill("[data-xman=b]", "1"); pg.wait_for_timeout(700)
    pg.fill("#xAdvName", "Ring of Fire"); pg.press("#xAdvName", "Enter"); pg.wait_for_timeout(400)
    check("create an advantage with style: aspect with 2 free invokes", any(a["text"] == "Ring of Fire" and a["free_invokes"] == 2 for a in db()["scene_aspects"]))
    # manual override still works
    clk(f".crow:nth-child({ri('Kaida')+1}) [data-act=npcBox][data-t='0'][data-v='0']"); saved()
    check("manual stress boxes still toggle", npc("kaida1")["stress"][0]["b"][0] == 1)
    check("no page errors (conflict)", not errs, errs)
    # phone width
    pg.set_viewport_size({"width": 390, "height": 844}); pg.wait_for_timeout(300)
    check("conflict tab with an exchange: no sideways scroll at 390px", pg.evaluate("document.documentElement.scrollWidth") <= 390)
    clk("[data-act=tab][data-k=npcs]"); pg.evaluate("document.querySelectorAll('details.npc').forEach(d=>d.open=true)"); pg.wait_for_timeout(200)
    check("NPC tab with extras and stunts: no sideways scroll at 390px", pg.evaluate("document.documentElement.scrollWidth") <= 390)
    check("no page errors (mobile)", not errs, errs)
    ctx.close(); b.close()
srv.shutdown()
print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
