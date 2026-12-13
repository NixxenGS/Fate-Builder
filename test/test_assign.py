"""Permanent character assignment tests (2026-12-13).

GM owns a campaign character, assigns it to a joined player through the
party-card picker + permanent-transfer confirmation; ownership changes in
the mock DB, the character stays in the campaign, and the player app then
shows it as theirs. Also checks the no-players-joined explanation and the
SQL migration/schema contents.
Run: ~/workspace/prime-forge-audit/venv/bin/python test/test_assign.py
"""
import http.server, threading, functools, pathlib, sys, os, json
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

# Static SQL checks: migration + schema carry the same guarded RPC.
mig = (ROOT / "supabase" / "assign-character.sql").read_text()
schema = (ROOT / "supabase" / "schema.sql").read_text()
for label, sql in (("migration", mig), ("schema", schema)):
    check(f"{label}: assign_character RPC", "create or replace function public.assign_character(p_campaign uuid, p_character uuid, p_new_owner uuid)" in sql)
    check(f"{label}: security definer", "security definer set search_path = public" in sql)
    check(f"{label}: GM check", "is_campaign_gm(p_campaign)" in sql)
    check(f"{label}: character in campaign check", "campaign_id = p_campaign" in sql)
    check(f"{label}: joined player check", "role = 'player'" in sql and "has not joined this campaign yet" in sql)
    check(f"{label}: owner transfer, campaign kept", "set owner_id = p_new_owner" in sql and "campaign_id = null" not in sql.split("assign_character")[1].split("revoke execute")[0])
    check(f"{label}: grants", "grant  execute on function public.assign_character(uuid, uuid, uuid) to authenticated" in sql)

CID = "c0000000-0000-4000-8000-000000000001"
PC = "a0000000-0000-4000-8000-0000000000aa"
def char(cid, name):
    return {"id": cid, "name": name, "fp": 2,
            "set": {"base": 2, "free": 3, "cap": 4, "hints": True}, "ss": {"p": "Physique", "m": "Will"},
            "aspects": [{"l": "High Concept", "t": "Firebender of the North"}, {"l": "Trouble", "t": "My Fire Looks Weird"}],
            "skills": [{"n": "Bending", "r": 4}, {"n": "Fight", "r": 3}],
            "stunts": [], "extras": [], "stress": {"p": [0, 0, 0, 0], "m": [0, 0, 0, 0]},
            "cq": {"mild": {"t": "", "rec": False}, "mod": {"t": "", "rec": False}, "sev": {"t": "", "rec": False}},
            "adv": [], "notes": []}
def seed(with_players=True):
    members = [{"campaign_id": CID, "user_id": "u-gm", "role": "gm"}]
    if with_players:
        members += [{"campaign_id": CID, "user_id": "u-p1", "role": "player"},
                    {"campaign_id": CID, "user_id": "u-p2", "role": "player"}]
    return {"characters": [{"id": PC, "owner_id": "u-gm", "campaign_id": CID, "name": "Meeroh",
                            "data": char(PC, "Meeroh"), "updated_at": "2026-12-13T00:00:00Z"}],
            "campaigns": [{"id": CID, "name": "Avatar: Broken Balance", "code": "ZE26BP", "gm_id": "u-gm", "scene_name": ""}],
            "campaign_members": members,
            "scene_aspects": [], "campaign_events": [], "compel_offers": [], "rolls": [],
            "gm_state": [{"campaign_id": CID, "updated_at": "x", "data": {
                "pool": 2, "poolCarry": 0, "hideRolls": False, "npcs": [], "conflict": None,
                "contest": None, "challenge": None, "log": [], "clocks": [], "notes": {}, "compelLogged": []}}],
            "profiles": [{"id": "u-gm", "display_name": "GM Nix"},
                         {"id": "u-p1", "display_name": "Steph"},
                         {"id": "u-p2", "display_name": "jojo"}]}

with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=os.environ.get("CHROME") or None, args=["--no-sandbox"])
    def route(r):
        u = r.request.url
        if "jsdelivr" in u: r.fulfill(content_type="application/javascript", body=MOCK)
        elif u.startswith(BASE): r.continue_()
        else: r.abort()
    def new_ctx(seed_data):
        ctx = b.new_context(viewport={"width": 1280, "height": 900})
        ctx.route("**/*", route)
        ctx.add_init_script(
            "if(!localStorage.__seeded){localStorage.setItem('__mockdb',%s);"
            "localStorage.setItem('fategm-cid','%s');localStorage.setItem('fategm-tab','party');"
            "localStorage.__seeded=1}" % (json.dumps(json.dumps(seed_data)), CID))
        return ctx

    # --- GM assigns Meeroh to Steph ---
    ctx = new_ctx(seed())
    errs = []
    gm = ctx.new_page(); gm.on("pageerror", lambda e: errs.append("gm: " + str(e)))
    gm.add_init_script("sessionStorage.setItem('__u','u-gm')")
    gm.goto(BASE + "/gm.html"); gm.wait_for_timeout(1400)
    body = gm.locator("body").inner_text()
    check("party card shows Meeroh unassigned", "Meeroh" in body and "not assigned yet" in body, body[:400])
    gm.get_by_role("button", name="Assign to player").click(); gm.wait_for_timeout(300)
    body = gm.locator("body").inner_text()
    check("picker lists joined players by name", "Steph" in body and "jojo" in body and "already joined" in body, body[:600])
    gm.get_by_role("button", name="Steph", exact=True).click(); gm.wait_for_timeout(300)
    body = gm.locator("body").inner_text()
    check("permanent confirmation shown", "Permanently assign Meeroh to Steph?" in body and "Ownership transfers for good" in body, body[:600])
    gm.get_by_role("button", name="Confirm permanent transfer").click(); gm.wait_for_timeout(700)
    db = gm.evaluate("JSON.parse(localStorage.getItem('__mockdb'))")
    row = db["characters"][0]
    check("ownership transferred to player", row["owner_id"] == "u-p1", str(row))
    check("character stays in campaign", row["campaign_id"] == CID, str(row))
    body = gm.locator("body").inner_text()
    check("GM still sees character under Steph", "Meeroh" in body and "Steph" in body and "not assigned yet" not in body, body[:600])

    # --- Player app: Steph now owns Meeroh ---
    pl = ctx.new_page(); pl.on("pageerror", lambda e: errs.append("pl: " + str(e)))
    pl.add_init_script("sessionStorage.setItem('__u','u-p1')")
    pl.goto(BASE + "/index.html"); pl.wait_for_timeout(1600)
    body = pl.locator("body").inner_text()
    check("player app shows assigned character", "Meeroh" in body, body[:600])
    check("no page errors", not errs, "; ".join(errs))
    ctx.close()

    # --- No players joined yet: explanation instead of picker ---
    ctx2 = new_ctx(seed(with_players=False))
    gm2 = ctx2.new_page(); gm2.on("pageerror", lambda e: errs.append("gm2: " + str(e)))
    gm2.add_init_script("sessionStorage.setItem('__u','u-gm')")
    gm2.goto(BASE + "/gm.html"); gm2.wait_for_timeout(1400)
    gm2.get_by_role("button", name="Assign to player").click(); gm2.wait_for_timeout(300)
    body = gm2.locator("body").inner_text()
    check("join-first explanation when no players", "No players have joined this campaign yet" in body and "join" in body, body[:600])
    check("no page errors (empty roster)", not errs, "; ".join(errs))
    ctx2.close(); b.close()

print("\n%d failures" % len(fails))
sys.exit(1 if fails else 0)
