"""Advancement rules tests (Fate Core pp. 49, 256-260): refresh floor, milestone one-benefit state, skill points.
Serves the repo locally, stubs the Supabase CDN, blocks the network.
Run: python test/test_advancement.py   (set CHROME=/path/to/chrome to use a system browser)
"""
import http.server, threading, functools, pathlib, sys, os, json
from playwright.sync_api import sync_playwright
ROOT = pathlib.Path(__file__).resolve().parent.parent
Handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
Handler.log_message = lambda *a, **k: None
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
STUB = "window.supabase={createClient:()=>({auth:{onAuthStateChange:(cb)=>setTimeout(()=>cb('INITIAL_SESSION',null),0),signInWithOAuth:async()=>({error:null}),signOut:async()=>({})},from:()=>({select:()=>({eq:()=>({order:()=>({limit:async()=>({data:[],error:null})})})})}),channel:()=>({on:function(){return this},subscribe:()=>{}}),removeChannel:()=>{}})};"
KEY = "fatecore-sheet-v1"
fails = []
def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra and not cond else ""))
    if not cond: fails.append(name)

def char(skills, stunts=3, base=3, free=3, cap=4, extras=None, **kw):
    c = {"id": "11111111-1111-4111-8111-111111111111", "name": "Tester", "fp": 3, "ro": None,
         "set": {"powered": False, "cap": cap, "base": base, "free": free, "hints": True},
         "aspects": [{"id": f"a{i}", "l": l, "t": t} for i, (l, t) in enumerate(
             [("High Concept", "Wizard for Hire"), ("Trouble", "Rivals"), ("", "One"), ("", "Two"), ("", "Three")])],
         "custom": [], "skills": [{"n": n, "r": r} for n, r in skills],
         "stunts": [{"id": f"s{i}", "name": f"Stunt {i}", "type": "free", "text": "x"} for i in range(stunts)],
         "extras": extras or [], "adv": [], "notes": [], "notesOpen": True}
    c.update(kw)
    return {"v": 1, "cur": c["id"], "mode": "build", "list": [c]}

PYRAMID = [("Lore", 4), ("Rapport", 3), ("Crafts", 3), ("Athletics", 2), ("Will", 2), ("Investigate", 2),
           ("Fight", 1), ("Resources", 1), ("Contacts", 1), ("Notice", 1)]

with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=os.environ.get("CHROME") or None, args=["--no-sandbox"])
    def page(state, w=1280, h=900, url="index.html"):
        ctx = b.new_context(viewport={"width": w, "height": h})
        pg = ctx.new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        def route(r):
            u = r.request.url
            if "jsdelivr" in u: r.fulfill(content_type="application/javascript", body=STUB)
            elif u.startswith(f"http://127.0.0.1:{port}"): r.continue_()
            else: r.abort()
        pg.route("**/*", route)
        if state is not None:
            pg.add_init_script(f"if(!sessionStorage.__seeded){{localStorage.setItem('{KEY}',{json.dumps(json.dumps(state))});sessionStorage.__seeded=1}}")
        pg.goto(f"http://127.0.0.1:{port}/{url}"); pg.wait_for_timeout(500)
        return ctx, pg, errs
    cur = lambda pg: pg.evaluate(f"(()=>{{const s=JSON.parse(localStorage.getItem('{KEY}'));return s.list.find(x=>x.id===s.cur)}})()")
    def settle(pg): pg.wait_for_timeout(350)
    def ms_open(pg, tab=None):
        pg.evaluate("()=>{closeModal();openMs()}"); pg.wait_for_timeout(100)
        if tab: pg.click(f"#mdl [data-act=msTab][data-k={tab}]"); pg.wait_for_timeout(100)
    toast = lambda pg: pg.locator("#toast").inner_text()

    # ---------- 1. refresh floor ----------
    ctx, pg, errs = page(char(PYRAMID, stunts=4))  # refresh 2
    check("refresh math in header: 3 −1 stunt = 2", "3 −1 stunt = 2" in pg.locator("#refHint").inner_text(), pg.locator("#refHint").inner_text())
    pg.click("[data-act=addStunt][data-k=bonus]"); settle(pg)
    check("5th stunt allowed (refresh 1)", len(cur(pg)["stunts"]) == 5 and pg.input_value("#refVal") == "1")
    pg.click("[data-act=addStunt][data-k=bonus]"); settle(pg)
    check("6th stunt blocked by the floor", len(cur(pg)["stunts"]) == 5, f"{len(cur(pg)['stunts'])} stunts")
    check("block explains p. 49", "below 1" in toast(pg) and "49" in toast(pg), toast(pg))
    pg.click("[data-act=addExtra][data-k=power]"); settle(pg)
    check("Power extra (1 refresh) blocked at refresh 1", len(cur(pg)["extras"]) == 0)
    pg.click("[data-act=addExtra][data-k=gear]"); settle(pg)
    check("free extra still allowed", len(cur(pg)["extras"]) == 1)
    pg.select_option("[data-a='extras.0'][data-f=costT]", "refresh"); settle(pg)
    check("changing an extra's cost to refresh is reverted", cur(pg)["extras"][0]["costT"] == "free"
          and pg.input_value("[data-a='extras.0'][data-f=costT]") == "free")
    pg.select_option("[data-a='extras.0'][data-f=costT]", "stunt"); settle(pg)
    check("paying an extra with a stunt slot (beyond free) is reverted", cur(pg)["extras"][0]["costT"] == "free")
    pg.evaluate("()=>openDrawer(true)"); settle(pg)
    pg.click("#drw .msec-btn[data-k=settings]"); settle(pg)  # settings section collapsed by default
    base = pg.locator("[data-a=set][data-f=base]")
    if base.count():
        base.fill("2"); settle(pg)
        check("lowering base refresh below the floor is reverted", cur(pg)["set"]["base"] == 3 and base.input_value() == "3")
    else:
        check("settings base refresh field found", False)
    pg.evaluate("()=>openDrawer(false)")
    check("no page errors (refresh floor)", not errs, errs)
    ctx.close()
    # legacy sheet already over the limit: show it, don't hide it
    ctx, pg, errs = page(char(PYRAMID, stunts=6))
    rh = pg.locator("#refHint")
    check("legacy over-limit shows true math", "= 0" in rh.inner_text() and "over by 1" in rh.inner_text(), rh.inner_text())
    check("legacy over-limit is flagged", "w" in (rh.get_attribute("class") or "") and "over the refresh limit" in pg.locator("#stMeta").inner_text())
    check("fate points still use refresh 1", "Refresh 1" in pg.locator("#fpHint").inner_text(), pg.locator("#fpHint").inner_text())
    ctx.close()
    ctx, pg, errs = page(None, url="gm.html")
    note = pg.evaluate("refreshNote({set:{base:3,free:3},stunts:[{},{},{},{},{},{}],extras:[]})")
    check("GM party card flags over-limit sheet", "over the refresh limit by 1" in note, note)
    check("GM fate point resets still use 1", pg.evaluate("refreshOf({set:{base:3,free:3},stunts:[{},{},{},{},{},{}],extras:[]})") == 1)
    check("GM legal sheet has no flag", pg.evaluate("refreshNote({set:{base:3,free:3},stunts:[{},{},{}],extras:[]})") == "")
    check("GM no page errors", not errs, errs)
    ctx.close()

    # ---------- 2. milestone state: one minor benefit, persisted, undo/cancel ----------
    ctx, pg, errs = page(char(PYRAMID, stunts=3))
    ms_open(pg, "minor")
    pg.click("#mdl [data-act=msStunt]"); settle(pg)
    c = cur(pg)
    check("buying a stunt records a minor milestone", c["msCur"] and c["msCur"]["lvl"] == "minor" and [p["k"] for p in c["msCur"]["picks"]] == ["stuntBuy"] and len(c["stunts"]) == 4)
    ms_open(pg)
    check("reopening shows the benefit as taken", pg.locator("#mdl .msi", has_text="Buy a new stunt").locator(".chip.on").count() == 1)
    dis = pg.evaluate("[...document.querySelectorAll('#mdl [data-act=msSkills],#mdl [data-act=msStuntChg],#mdl [data-act=msAspect]')].map(b=>b.disabled)")
    check("other minor benefits are disabled", dis == [True, True, True], dis)
    check("other milestone levels are locked", pg.evaluate("[...document.querySelectorAll('#mdl [data-act=msTab]')].map(b=>b.disabled)") == [False, True, True])
    pg.evaluate("()=>{const b=document.querySelector('#mdl [data-act=msSkills]');b.disabled=false;b.click()}"); settle(pg)
    check("a second minor benefit is refused by the handler too", [p["k"] for p in cur(pg)["msCur"]["picks"]] == ["stuntBuy"] and "already took" in toast(pg), toast(pg))
    pg.reload(); pg.wait_for_timeout(500)
    check("milestone in progress survives a reload", cur(pg)["msCur"]["picks"][0]["k"] == "stuntBuy")
    ms_open(pg)
    pg.click("#mdl .msi:has-text('Buy a new stunt') [data-act=msUndo]"); settle(pg)
    c = cur(pg)
    check("undo removes the bought stunt and frees the slot", len(c["stunts"]) == 3 and c["msCur"]["picks"] == [])
    pg.click("#mdl [data-act=msAspect]"); settle(pg)
    pg.fill("textarea[data-a='aspects.2']", "Renamed Aspect"); settle(pg)
    ms_open(pg)
    pg.click("#mdl [data-act=msCancel]"); pg.click("#mdl [data-act=msCancel]"); settle(pg)
    c = cur(pg)
    check("cancel restores the renamed aspect", c["msCur"] is None and c["aspects"][2]["t"] == "One", c["aspects"][2]["t"])
    ms_open(pg, "minor")
    pg.click("#mdl [data-act=msSkills]"); settle(pg)
    ms_open(pg); pg.click("#mdl [data-act=msLog]"); settle(pg)
    c = cur(pg)
    check("logging finishes it: note + history, state cleared", c["msCur"] is None and len(c["msHist"]) == 1 and c["notes"][0]["title"] == "Minor milestone" and "Swapped skills" in c["notes"][0]["body"])
    # high concept warning after creation
    pg.click("textarea[data-a='aspects.0']"); pg.keyboard.type(" Extraordinaire"); settle(pg)
    check("editing high concept after a milestone warns", pg.locator("#hcWarn").is_visible())
    pg.click("[data-act=hcRevert]"); settle(pg)
    check("warning offers a revert", cur(pg)["aspects"][0]["t"] == "Wizard for Hire")
    ms_open(pg, "major")
    pg.click("#mdl [data-act=msHC]"); settle(pg)
    pg.click("textarea[data-a='aspects.0']"); pg.keyboard.type(" Emeritus"); settle(pg)
    check("no warning while a major milestone records the rename", not pg.locator("#hcWarn").is_visible())
    ms_open(pg)
    pg.click("#mdl [data-act=msRefresh]"); settle(pg)
    pg.evaluate("()=>{const b=document.createElement('button');b.dataset.act='msRefresh';document.querySelector('#mdl').appendChild(b);b.click()}"); settle(pg)
    check("+1 refresh once per major", cur(pg)["set"]["base"] == 4, cur(pg)["set"]["base"])
    check("major includes one minor benefit too", pg.locator("#mdl [data-act=msStunt]").is_enabled())
    check("no page errors (milestones)", not errs, errs)
    ctx.close()
    ctx, pg, errs = page(char(PYRAMID))
    pg.click("textarea[data-a='aspects.0']"); pg.keyboard.type("!"); settle(pg)
    check("no high concept warning during character creation", not pg.locator("#hcWarn").is_visible())
    ctx.close()

    # ---------- 3. skill points ----------
    ctx, pg, errs = page(char(PYRAMID))
    ms_open(pg, "significant")
    opts = pg.locator("#msSp option").all_inner_texts()
    check("pyramid at a significant milestone: only a new Average skill is legal (book p. 258)", opts == ["New skill at Average (+1) · 1 point"], opts)
    pg.fill("#msSpName", "Stealth"); pg.click("#mdl [data-act=msSpend]"); settle(pg)
    c = cur(pg)
    check("spend adds the skill and uses the point", any(s["n"] == "Stealth" and s["r"] == 1 for s in c["skills"]) and c["bank"] == 0 and c["msCur"]["sp"] == 1)
    check("no points left: no spend button", pg.locator("#mdl [data-act=msSpend]").count() == 0)
    pg.click("#mdl [data-act=msLog]"); settle(pg)
    ms_open(pg, "significant"); pg.click("#mdl [data-act=msBank]"); settle(pg)
    check("bank it: point saved", cur(pg)["bank"] == 1)
    pg.click("#mdl [data-act=msLog]"); settle(pg)
    check("banked point survives logging", cur(pg)["bank"] == 1 and "Skill points banked: 1" in cur(pg)["notes"][0]["body"])
    ms_open(pg, "significant")
    opts = pg.locator("#msSp option").all_inner_texts()
    check("2 points: new Fair skill offered", "New skill at Fair (+2) · 2 points" in opts, opts)
    check("Average → Fair raise offered (5 Average skills)", any("Average → Fair (+2)" in o for o in opts), opts)
    check("illegal Fair → Good raise not offered", not any("Fair → Good (+3)" in o for o in opts), opts)
    check("nothing past the cap at a significant milestone", not any("past the cap" in o for o in opts), opts)
    pg.select_option("#msSp", label="New skill at Fair (+2) · 2 points"); pg.fill("#msSpName", "Burglary"); pg.click("#mdl [data-act=msSpend]"); settle(pg)
    c = cur(pg)
    check("new Fair skill costs 2 points", any(s["n"] == "Burglary" and s["r"] == 2 for s in c["skills"]) and c["bank"] == 0)
    pg.click("#mdl [data-act=msUndo]"); settle(pg)
    c = cur(pg)
    check("undo returns both points and removes the skill", c["bank"] == 2 and not any(s["n"] == "Burglary" for s in c["skills"]))
    pg.click("#mdl [data-act=msCancel]"); pg.click("#mdl [data-act=msCancel]"); settle(pg)
    check("cancel takes back this milestone's point only", cur(pg)["bank"] == 1 and cur(pg)["msCur"] is None)
    ctx.close()
    # past the cap at a major milestone (needs two Great skills for the columns rule)
    TWO = [("Lore", 4), ("Fight", 4), ("Rapport", 3), ("Crafts", 3), ("Will", 3), ("Athletics", 2), ("Notice", 2), ("Investigate", 2),
           ("Resources", 1), ("Contacts", 1), ("Stealth", 1), ("Burglary", 1)]
    ctx, pg, errs = page(char(TWO))
    ms_open(pg, "significant")
    check("significant: no raise past the cap", not any("past the cap" in o for o in pg.locator("#msSp option").all_inner_texts()))
    ms_open(pg, "major")
    opts = pg.locator("#msSp option").all_inner_texts()
    check("major: one raise to Superb offered", sum("past the cap" in o for o in opts) == 2 and all("Superb" in o for o in opts if "past" in o), opts)
    pg.select_option("#msSp", label=[o for o in opts if "Lore" in o and "past" in o][0]); pg.click("#mdl [data-act=msSpend]"); settle(pg)
    c = cur(pg)
    check("raising past the cap lifts the cap to Superb", c["set"]["cap"] == 5 and any(s["n"] == "Lore" and s["r"] == 5 for s in c["skills"]))
    check("the past-cap row shows it's done", pg.locator("#mdl .msi", has_text="Go past the skill cap").locator(".chip.on").count() == 1)
    pg.click("#mdl .msdl [data-act=msUndo]"); settle(pg)
    check("undo restores the cap", cur(pg)["set"]["cap"] == 4 and cur(pg)["bank"] == 1)
    # property test: offered spends == every single legal move (cap + columns), for random legal ladders
    bad = pg.evaluate("""()=>{
      const legal=(sk,cap)=>{const n={};sk.forEach(s=>n[s.r]=(n[s.r]||0)+1);for(let r=2;r<=8;r++)if((n[r]||0)>(n[r-1]||0))return false;return sk.every(s=>s.r<=cap)};
      let bad=[];const names=['Athletics','Burglary','Contacts','Crafts','Deceive','Drive','Empathy','Fight','Investigate','Lore','Notice','Physique'];
      for(let t=0;t<400;t++){
        const cap=4+Math.floor(Math.random()*3),sk=[];let cnt=[0,0,0,0,0,0,0,0,0];
        for(let r=1;r<=cap;r++){const max=r===1?8:cnt[r-1];cnt[r]=Math.floor(Math.random()*(max+1));}
        let k=0;for(let r=1;r<=cap;r++)for(let j=0;j<cnt[r];j++)sk.push({n:names[k++%names.length]+k,r});
        const c={skills:sk,set:{cap},msCur:null};
        for(const lvl of['significant','major']){
          const offered=new Set(spOpts(c,1,lvl).filter(o=>o.v[0]==='r').map(o=>o.v));
          sk.forEach((s,i)=>{const to=s.r+1;if(to>8)return;const tr=sk.map((x,j)=>j===i?{...x,r:to}:x);
            const ok=legal(tr,lvl==='major'?Math.max(cap,Math.min(cap+1,8)):cap);
            if(ok!==offered.has('r:'+i))bad.push({lvl,cap,from:s.r,ok})});
          if(!spOpts(c,1,lvl).some(o=>o.v==='n:1'))bad.push({lvl,missing:'new Average'});
        }}
      return bad.slice(0,5)}""")
    check("spend list matches the cap and columns rule on 400 random ladders", bad == [], bad)
    check("no page errors (skill points)", not errs, errs)
    ctx.close()

    # ---------- 4. backward compatibility ----------
    old = char(PYRAMID); oc = old["list"][0]; oc["bank"] = 2  # a sheet saved before msCur/msHist existed
    ctx, pg, errs = page(old)
    pg.fill("#f-name", "Tester 2"); settle(pg)
    c = cur(pg); loaded = [c.get("msCur", "missing"), c.get("msHist", "missing"), c.get("bank")]
    check("old saves load: no milestone open, empty history, bank kept", loaded == [None, [], 2], loaded)
    ctx.close()
    bad_state = char(PYRAMID, msCur={"lvl": "major", "sp": 1, "picks": [{"k": "evil", "snap": {}},
        {"k": "hc", "label": "<img src=x onerror=window.__x=1>", "snap": {"hc": "<b>x</b>", "junk": 1}}]})
    ctx, pg, errs = page(bad_state)
    ms_open(pg)
    items = pg.locator("#mdl .msdl li").count()
    pg.click("#mdl .msdl [data-act=msUndo]"); settle(pg)
    c = cur(pg)
    check("malformed milestone state is sanitised", items == 1 and c["aspects"][0]["t"] == "<b>x</b>" and c["msCur"]["picks"] == [] and not pg.evaluate("!!window.__x"), (items, c["aspects"][0]["t"]))
    check("no page errors (compat)", not errs, errs)
    ctx.close()
    b.close()
srv.shutdown()
print("FAILURES:", fails if fails else "none")
sys.exit(1 if fails else 0)
