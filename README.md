# Fate Builder

A Fate Core character builder and sheet for players, plus a GM screen. Players can sign in with Google, Discord, or an email sign-in link to save their characters online, use them on any device, and join a campaign with a code from their GM. Without signing in, the player sheet still works and saves characters in the browser.

- **Player sheet:** https://nixxengs.github.io/Fate-Builder/
- **GM app:** https://nixxengs.github.io/Fate-Builder/gm.html

## What's in here

| File | What it does |
| --- | --- |
| `index.html` | The player sheet |
| `gm.html` | The GM app |
| `config.js` | Your Supabase project address and public key (empty = offline mode) |
| `supabase/schema.sql` | Database tables and the rules for who can see what |
| `manifest.webmanifest`, `gm.webmanifest`, `icons/` | App names and icons for installing |
| `sw.js` | Lets the apps install and open offline |
| `.github/workflows/keepalive.yml` | Pings the database every 3 days so the free project doesn't pause |

## Setup (about 20 minutes)

### 1. Turn on GitHub Pages

Repo **Settings → Pages → Build and deployment**. Set **Source** to *Deploy from a branch*, **Branch** to `main` and the folder to `/ (root)`, then **Save**. After a minute the site is at https://nixxengs.github.io/Fate-Builder/

### 2. Create the Supabase project

1. Sign in at [supabase.com](https://supabase.com/dashboard) and click **New project** (Free plan). Pick a region close to your players.
2. Open **SQL Editor → New query**, paste everything from `supabase/schema.sql`, and click **Run**. It should say *Success*. Running it again later is safe.

### 3. Connect the app to the project

1. Click **Connect** at the top of the project (or **Settings → API Keys**) and copy:
   - the **Project URL** (`https://xxxx.supabase.co`)
   - the **Publishable key** (`sb_publishable_…`)
2. Put them in `config.js` and commit. The publishable key is meant to be public. **Never** put the secret key (`sb_secret_…`) in this repo.

### 4. Tell Supabase where the site lives

**Authentication → URL Configuration**

- **Site URL:** `https://nixxengs.github.io/Fate-Builder/`
- **Redirect URLs:** add `https://nixxengs.github.io/Fate-Builder/**`
  (add `http://localhost:8000/**` too if you want to test on your own computer)

### 5. Discord login

1. In Supabase, open **Authentication → Providers** (under *Configuration*), expand **Discord** and copy the **Callback URL** (`https://xxxx.supabase.co/auth/v1/callback`).
2. Go to [discord.com/developers](https://discord.com/developers/applications) → **New Application**, name it *Fate Builder*.
3. In **OAuth2 → Redirects**, click **Add Redirect**, paste the callback URL and **Save Changes**.
4. Copy the **Client ID** and **Client Secret** from the same page (use *Reset Secret* if it's hidden).
5. Back in Supabase, turn on **Discord Enabled**, paste both values and **Save**.

### 6. Google login

Google renames these menus now and then, so the labels may differ slightly.

1. Open [Google Cloud Console](https://console.cloud.google.com/) and create a project (e.g. *Fate Builder*).
2. Go to **Google Auth Platform** (also listed as *APIs & Services → OAuth consent screen*) and fill in the branding: app name, support email, audience **External**.
3. Under **Clients**, choose **Create client → Web application**:
   - **Authorized JavaScript origins:** `https://nixxengs.github.io`
   - **Authorized redirect URIs:** the Supabase callback URL from step 5
4. Copy the **Client ID** and **Client secret**.
5. In Supabase **Authentication → Providers → Google**, enable it, paste both values and **Save**.
6. While the Google app is in *Testing*, only the test users you list can sign in. Publish it under **Audience** so any player can. It only asks for name, email and picture, which don't need Google's review.

### 7. Try it

Open the site, tap the menu (☰) and choose **Continue with Discord**, **Continue with Google**, or enter your email for a sign-in link.

### Email sign-in links

Email login needs the Email provider on in Supabase: **Authentication → Providers → Email**, enable it (the default magic-link template is fine). Also make sure **Authentication → URL Configuration** lists the site under **Site URL** and `https://nixxengs.github.io/Fate-Builder/**` under **Redirect URLs**, so the link lands back in the right app. Note the free plan's built-in email sender is rate-limited and meant for testing; for a busy table, set up custom SMTP under **Authentication → Emails**.

## The GM app

Sign in at `gm.html` with the same Google, Discord, or email account. Everything updates live as players change their sheets.

- **Party:** every character in the campaign (with their portrait, if they set one). You can give or take fate points, mark stress and write consequences. Everything else on a sheet stays the player's to change. Rename the campaign or **Copy invite link** right from the Party tab — the link opens the player sheet with the join code filled in. Each card also has **Offer compel** (below) and a **GM notes** box only you can see.
- **Scene:** name the scene and add situation aspects, boosts and zones with free invokes. Players see them on their sheets right away, and can spend a scene aspect's free invoke from their own roll panel. Hidden aspects stay secret until you reveal them.
- **Clocks:** countdowns with 4, 6 or 8 segments on the Scene tab. Tap a segment (or +/−) to tick. Visible clocks appear on player sheets live; hidden clocks never leave your GM state, so players can't see them.
- **NPCs:** nameless mooks in Average, Fair or Good quality (with group size for mobs), supporting and main NPCs, each with aspects, skills you can roll, stunts, extras, stress and consequences. Only you see them. Stunts use the same templates as the player sheet (+2 bonus, new action, rules exception, freeform), and extras use the same presets (gear, weapon/armor, power, magic, vehicle, location, organization, ally, custom). Main NPCs follow the player refresh math (base 3, three free stunts, never below 1). Supporting and nameless NPCs show the book's stunt budget (one and none) and flag going over it. Older NPCs with plain-text stunts load as they were.
- **Conflict:** pick who's in it, and turn order starts from Notice (physical) or Empathy (mental). Mark stress (physical and mental) and see consequences on each row, take people out, step through turns and rounds. Ending the conflict clears stress.
  - **Exchanges:** tap **Act** on a row. Pick attack, create an advantage or overcome, both sides' skills, and roll (or type in a result a player rolled on their own sheet). It works out the shifts and the Fate Core outcome, reads Weapon/Armor ratings from extras, and lets either side invoke for +2 or a reroll with a fate point (the player's or your pool), a free invoke on a scene aspect, or a boost. Undo refunds them.
  - **Hits:** the exchange offers the legal ways to absorb a hit (a stress box, consequences, or both) and writes them to the PC or NPC. Nameless mobs take overflow member by member (p. 216). Success with style can trade a shift for a boost; ties and defending with style hand out boosts.
  - **Full defense:** +2 to that character's defense rolls until their next turn, and it uses their action.
  - **Zones:** add Zone aspects in the Scene tab, then place everyone. Moving one zone is free; more than one zone (or something in the way) opens an Athletics overcome against a difficulty you set. **Concede** gives a PC (or your GM pool, for an NPC) 1 fate point plus 1 for each consequence taken in that conflict.
- **Contest:** sides race to three victories. Enter each side's result and score the exchange: highest gets a victory, two if they succeed with style and nobody else does (set the environment difficulty when sides roll against the environment, not each other), and a tie for highest adds a twist to the scene.
- **Challenge:** a list of tasks, each with a skill, a difficulty and its outcome, with a running tally.
- **Rolls:** pick the action and what you're rolling against to see the Fate Core outcome, put the boost or new aspect on the scene, and spend scene free invokes right from the roll.
- **Dice log:** at the bottom of every tab. Player rolls show up live, with invokes, rerolls and the final total. You can hide your own rolls from players or clear the log.
- **Session:** your GM fate point pool, refresh everyone's fate points at the start of a session, clear all stress, send milestones (players get a banner and choose their own benefits), a private session log, and **Copy session recap** — party state, scene, clocks, compels, log and recent rolls as plain text ready to paste into Discord.
- **Compel offers:** on a party card, tap **Offer compel**, pick one of their aspects (or type a situation aspect) and say what goes wrong. The player gets a live prompt on their sheet: **Accept** (+1 fate point, the complication happens) or **Refuse** (−1 fate point; blocked at 0, per the rules). The result lands in your session log. One pending offer per character; you can cancel it from the Party tab.

## Fate Core rules built in

On the player sheet:

- **Outcomes:** in the roll panel, choose overcome, create an advantage, attack or defend and enter the difficulty or opposing roll. It tells you whether you failed, tied, succeeded or succeeded with style, and what that gets you.
- **Boosts and advantages:** take the boost or aspect you earned with one tap. It lands in **Advantages & boosts** with its free invokes, ready to spend in the next roll. Boosts go away once used.
- **Take a hit:** shows the ways to absorb the shifts (a stress box, consequences, or both) and fills them in for you.
- **Concede:** adds 1 fate point plus 1 for each consequence taken in this conflict.
- **Extreme consequence:** absorbs 8, replaces one of your aspects (not your high concept — Take a hit asks which one), and can be used once between major milestones.
- **Weapon/Armor ratings** apply in the roll panel: set Weapon on an attack (it counts even on a tie) or Armor on a defend (dropping a hit to 0 gives the attacker a boost). Defending against create-an-advantage can be marked as such, so a failed defense doesn't invent stress.
- **Fate points:** compel buttons (+1 / −1), New session (top up to refresh) and New scenario (reset to refresh). When your GM offers a compel, it appears at the top of your sheet with Accept/Refuse buttons.
- **Portraits:** in Build mode, **Add portrait** next to your name. The image is shrunk on your device (small JPEG) and syncs with the character; it shows on your sheet, the GM's party cards and conflict rows.
- **Rules reference:** the **?** button (or the `?` key) opens a searchable short reference — ladder, actions, outcomes, invokes, compels, stress, milestones. Keyboard shortcuts: player sheet `D` roll, `B`/`P` build/play, `M` menu; GM app `D` roll, `1`–`5` tabs, `M` menu. They never fire while you're typing.
- **Stunts** can be marked as costing a fate point, with a Use it button in Play mode.
- **Milestones:** minor, significant and major milestones follow *The Long Game* chapter. Taking a benefit starts the milestone and records it on the character, so it survives reloads and syncs: a minor milestone gives exactly one benefit, each benefit has Undo, and Cancel puts everything back. Significant and major milestones add a skill point; spend it from the dialog (only raises that fit the skill cap and the columns rule are offered, plus one raise past the cap at a major milestone) or leave it banked. Editing your high concept after your first milestone warns you unless a major milestone is recording the rename. An extreme consequence is renamed at a major milestone (not back to the aspect it replaced).
- **Refresh floor:** a stunt, an extra's refresh cost or a settings change that would take refresh below 1 is refused (Fate Core p. 49). The Refresh box shows the math, e.g. `3 −2 stunts = 1`, and sheets saved over the limit are flagged on the sheet and on the GM's party card.

On the player sheet, the **Dice log** sits at the bottom. Rolls from a character in a campaign are shared with everyone in it; otherwise they stay on that device. Extras can have an **Actions** element: tick overcome, create an advantage, attack or defend, name the skill it rolls with, and in Play mode those become roll buttons.

Updating from an earlier version? Run `supabase/schema.sql` again in the SQL Editor. It is idempotent — it only adds what's missing (GM tables, and for the 2026-12-12 upgrade: compel offers, player scene invokes and clocks) and keeps everything you already have. Until you re-run it, those three features show a clear "needs the updated schema" message and everything else works as before.

## Installing as an app

Both pages can be installed like regular apps, with their own icon and window.

- **Chrome or Edge on a computer:** open the page, then the ⋮ menu → **Install Fate Builder** (or **Install Fate GM** on the GM page). There's also an **Install** button in each app's menu when the browser offers it.
- **Android:** ⋮ menu → **Add to Home screen** / **Install app**.
- **iPhone or iPad (Safari):** Share → **Add to Home Screen**.

The player sheet opens without internet once it has been loaded at least once; online saving catches up when the connection returns. After an update is pushed, open tabs show a **New version available — Reload** prompt instead of silently running stale code; the version is listed in each app's menu.

## How saving works

- **Signed out:** characters stay in that browser only.
- **Signed in:** characters save to the device and to the account. The dot next to the character name shows *Saved online*, *Saving…* or a problem. Edits made offline sync when the connection comes back.
- **First sign-in:** the app offers to move the characters already on that device into the account.
- **Campaigns:** a player enters the GM's join code under **Menu → Campaigns**, then picks which character plays in it. That character becomes readable by the campaign's GM. Only the owner can change it.
- **GMs:** create campaigns in the GM app (or from *Menu → Campaigns → Running a game?* on the player sheet).

## Keeping the free project awake

Free Supabase projects pause after about a week with no database activity. The data is kept, but players can't sign in until you click **Resume project** in the dashboard. The keep-alive workflow prevents that:

- Test it once in **Actions → Keep Supabase awake → Run workflow**.
- GitHub switches off scheduled workflows after 60 days without any activity in the repo. It emails you first, and one click turns it back on.

## Security notes

- Every table has row-level security on. Players can only read and change their own characters. A GM can read characters attached to their campaign and change only fate points, stress and consequences, through a database function that ignores anything else. People outside a campaign see nothing.
- NPCs, the conflict tracker and the session log are visible only to the campaign's GM.
- Anyone in a campaign can log rolls; only the GM can make hidden rolls. Each campaign keeps its newest 200 rolls. The GM can rotate the join code from the Party tab — the old code stops working, which makes removing a player effective.
- Joining, creating and leaving campaigns go through database functions, so nobody can add themselves to a campaign without the code.
- Compel offers are visible only to the GM and the target player, and can only be answered once — the database function moves the fate point atomically. Players spending a scene free invoke go through a checked function too; hidden aspects and hidden clocks are never sent to player devices. GM notes per character live in the GM-only state.
