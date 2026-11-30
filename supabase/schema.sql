-- Fate Builder: database setup for Supabase
-- Paste this whole file into Supabase > SQL Editor > New query, then press Run.
-- It is safe to run again later: it only creates what is missing and refreshes the rules.

-- ─────────────────────────────────────────────────────────────
-- Tables
-- ─────────────────────────────────────────────────────────────

-- One row per signed-in person (filled in automatically on first sign-in).
create table if not exists public.profiles (
  id           uuid primary key references auth.users (id) on delete cascade,
  display_name text,
  avatar_url   text,
  created_at   timestamptz not null default now()
);

-- A campaign is run by one GM. Players join it with its short code.
create table if not exists public.campaigns (
  id         uuid primary key default gen_random_uuid(),
  name       text not null check (char_length(name) between 1 and 80),
  code       text not null unique,
  gm_id      uuid not null references auth.users (id) on delete cascade,
  system     text not null default 'fate-core',
  created_at timestamptz not null default now()
);

create table if not exists public.campaign_members (
  campaign_id uuid not null references public.campaigns (id) on delete cascade,
  user_id     uuid not null references auth.users (id) on delete cascade,
  role        text not null default 'player' check (role in ('player', 'gm')),
  joined_at   timestamptz not null default now(),
  primary key (campaign_id, user_id)
);

-- Each character is one JSON document owned by one player.
-- campaign_id is optional: set it to show the character to that campaign's GM.
create table if not exists public.characters (
  id          uuid primary key,
  owner_id    uuid not null references auth.users (id) on delete cascade,
  campaign_id uuid references public.campaigns (id) on delete set null,
  name        text not null default '',
  data        jsonb not null,
  updated_at  timestamptz not null default now()
);

create index if not exists characters_owner_idx    on public.characters (owner_id);
create index if not exists characters_campaign_idx on public.characters (campaign_id);
create index if not exists members_user_idx        on public.campaign_members (user_id);

-- ─────────────────────────────────────────────────────────────
-- Helper checks used by the security rules
-- (security definer so the rules never loop back on themselves)
-- ─────────────────────────────────────────────────────────────

create or replace function public.is_campaign_member(cid uuid)
returns boolean language sql stable security definer set search_path = public as $$
  select exists (select 1 from campaign_members where campaign_id = cid and user_id = auth.uid());
$$;

create or replace function public.is_campaign_gm(cid uuid)
returns boolean language sql stable security definer set search_path = public as $$
  select exists (select 1 from campaigns where id = cid and gm_id = auth.uid());
$$;

create or replace function public.shares_campaign(other uuid)
returns boolean language sql stable security definer set search_path = public as $$
  select exists (
    select 1 from campaign_members a
    join campaign_members b on b.campaign_id = a.campaign_id
    where a.user_id = auth.uid() and b.user_id = other
  );
$$;

-- ─────────────────────────────────────────────────────────────
-- Row-level security: who can see and change what
-- ─────────────────────────────────────────────────────────────

alter table public.profiles         enable row level security;
alter table public.campaigns        enable row level security;
alter table public.campaign_members enable row level security;
alter table public.characters       enable row level security;

-- Profiles: you, plus anyone you share a campaign with.
drop policy if exists "profiles read"   on public.profiles;
drop policy if exists "profiles update" on public.profiles;
create policy "profiles read"   on public.profiles for select to authenticated
  using (id = auth.uid() or public.shares_campaign(id));
create policy "profiles update" on public.profiles for update to authenticated
  using (id = auth.uid()) with check (id = auth.uid());

-- Campaigns: members and the GM can see it; only the GM can rename or delete it.
-- New campaigns and joining go through the functions further down.
drop policy if exists "campaigns read"   on public.campaigns;
drop policy if exists "campaigns update" on public.campaigns;
drop policy if exists "campaigns delete" on public.campaigns;
create policy "campaigns read"   on public.campaigns for select to authenticated
  using (gm_id = auth.uid() or public.is_campaign_member(id));
create policy "campaigns update" on public.campaigns for update to authenticated
  using (gm_id = auth.uid()) with check (gm_id = auth.uid());
create policy "campaigns delete" on public.campaigns for delete to authenticated
  using (gm_id = auth.uid());

-- Members: anyone in a campaign can see its roster; you can leave, the GM can remove people.
drop policy if exists "members read"   on public.campaign_members;
drop policy if exists "members delete" on public.campaign_members;
create policy "members read"   on public.campaign_members for select to authenticated
  using (user_id = auth.uid() or public.is_campaign_member(campaign_id));
create policy "members delete" on public.campaign_members for delete to authenticated
  using (user_id = auth.uid() or public.is_campaign_gm(campaign_id));

-- Characters: the owner can do anything; the campaign's GM can read them.
-- A character can only be attached to a campaign its owner belongs to.
drop policy if exists "characters read"   on public.characters;
drop policy if exists "characters insert" on public.characters;
drop policy if exists "characters update" on public.characters;
drop policy if exists "characters delete" on public.characters;
create policy "characters read"   on public.characters for select to authenticated
  using (owner_id = auth.uid() or public.is_campaign_gm(campaign_id));
create policy "characters insert" on public.characters for insert to authenticated
  with check (owner_id = auth.uid() and (campaign_id is null or public.is_campaign_member(campaign_id)));
create policy "characters update" on public.characters for update to authenticated
  using (owner_id = auth.uid())
  with check (owner_id = auth.uid() and (campaign_id is null or public.is_campaign_member(campaign_id)));
create policy "characters delete" on public.characters for delete to authenticated
  using (owner_id = auth.uid());

-- ─────────────────────────────────────────────────────────────
-- Profile created automatically on first sign-in (Google or Discord)
-- ─────────────────────────────────────────────────────────────

create or replace function public.handle_new_user()
returns trigger language plpgsql security definer set search_path = public as $$
declare m jsonb := coalesce(new.raw_user_meta_data, '{}'::jsonb);
begin
  insert into profiles (id, display_name, avatar_url)
  values (
    new.id,
    coalesce(m->>'full_name', m->'custom_claims'->>'global_name', m->>'name', m->>'user_name', split_part(new.email, '@', 1)),
    m->>'avatar_url'
  )
  on conflict (id) do nothing;
  return new;
end $$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created after insert on auth.users
  for each row execute function public.handle_new_user();

-- ─────────────────────────────────────────────────────────────
-- Campaign functions the apps call
-- ─────────────────────────────────────────────────────────────

-- GM: make a campaign and get a 6-letter join code.
create or replace function public.create_campaign(p_name text)
returns json language plpgsql security definer set search_path = public as $$
declare
  v_alpha text := 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
  v_code  text;
  v_id    uuid;
  v_name  text := trim(coalesce(p_name, ''));
begin
  if auth.uid() is null then raise exception 'Sign in first'; end if;
  if v_name = '' then raise exception 'Give the campaign a name'; end if;
  loop
    v_code := '';
    for i in 1..6 loop
      v_code := v_code || substr(v_alpha, 1 + floor(random() * length(v_alpha))::int, 1);
    end loop;
    exit when not exists (select 1 from campaigns where code = v_code);
  end loop;
  insert into campaigns (name, code, gm_id) values (left(v_name, 80), v_code, auth.uid()) returning id into v_id;
  insert into campaign_members (campaign_id, user_id, role) values (v_id, auth.uid(), 'gm');
  return json_build_object('id', v_id, 'name', left(v_name, 80), 'code', v_code, 'role', 'gm');
end $$;

-- Player: join with a code.
create or replace function public.join_campaign(p_code text)
returns json language plpgsql security definer set search_path = public as $$
declare c campaigns;
begin
  if auth.uid() is null then raise exception 'Sign in first'; end if;
  select * into c from campaigns where code = upper(trim(coalesce(p_code, '')));
  if not found then raise exception 'No campaign uses that code'; end if;
  insert into campaign_members (campaign_id, user_id, role)
  values (c.id, auth.uid(), 'player')
  on conflict (campaign_id, user_id) do nothing;
  return json_build_object('id', c.id, 'name', c.name, 'code', c.code);
end $$;

-- Player: leave a campaign and take your characters out of it.
create or replace function public.leave_campaign(p_campaign uuid)
returns void language plpgsql security definer set search_path = public as $$
begin
  if auth.uid() is null then raise exception 'Sign in first'; end if;
  if exists (select 1 from campaigns where id = p_campaign and gm_id = auth.uid()) then
    raise exception 'You run this campaign. Delete it instead of leaving.';
  end if;
  update characters set campaign_id = null where owner_id = auth.uid() and campaign_id = p_campaign;
  delete from campaign_members where campaign_id = p_campaign and user_id = auth.uid();
end $$;

-- ═════════════════════════════════════════════════════════════
-- GM app
-- ═════════════════════════════════════════════════════════════

-- Name of the current scene, shown to players.
alter table public.campaigns add column if not exists scene_name text not null default '';

-- Scene aspects (situation aspects, boosts, zones). Hidden ones are GM-only.
create table if not exists public.scene_aspects (
  id           uuid primary key default gen_random_uuid(),
  campaign_id  uuid not null references public.campaigns (id) on delete cascade,
  text         text not null check (char_length(text) between 1 and 200),
  kind         text not null default 'situation' check (kind in ('situation', 'boost', 'zone')),
  free_invokes integer not null default 0 check (free_invokes between 0 and 9),
  hidden       boolean not null default false,
  sort         integer not null default 0,
  created_at   timestamptz not null default now()
);
create index if not exists scene_aspects_campaign_idx on public.scene_aspects (campaign_id);

-- The GM's private notes for a campaign: NPCs, conflict, fate point pool, session log.
create table if not exists public.gm_state (
  campaign_id uuid primary key references public.campaigns (id) on delete cascade,
  data        jsonb not null default '{}'::jsonb,
  updated_at  timestamptz not null default now()
);

-- Things the GM sends to the whole table, such as milestones.
create table if not exists public.campaign_events (
  id          uuid primary key default gen_random_uuid(),
  campaign_id uuid not null references public.campaigns (id) on delete cascade,
  kind        text not null check (kind in ('milestone')),
  payload     jsonb not null default '{}'::jsonb,
  created_at  timestamptz not null default now()
);
create index if not exists campaign_events_campaign_idx on public.campaign_events (campaign_id);

alter table public.scene_aspects   enable row level security;
alter table public.gm_state        enable row level security;
alter table public.campaign_events enable row level security;

drop policy if exists "scene read"  on public.scene_aspects;
drop policy if exists "scene write" on public.scene_aspects;
create policy "scene read"  on public.scene_aspects for select to authenticated
  using (public.is_campaign_gm(campaign_id) or (public.is_campaign_member(campaign_id) and not hidden));
create policy "scene write" on public.scene_aspects for all to authenticated
  using (public.is_campaign_gm(campaign_id)) with check (public.is_campaign_gm(campaign_id));

drop policy if exists "gm state" on public.gm_state;
create policy "gm state" on public.gm_state for all to authenticated
  using (public.is_campaign_gm(campaign_id)) with check (public.is_campaign_gm(campaign_id));

drop policy if exists "events read"   on public.campaign_events;
drop policy if exists "events write"  on public.campaign_events;
drop policy if exists "events delete" on public.campaign_events;
create policy "events read"   on public.campaign_events for select to authenticated
  using (public.is_campaign_member(campaign_id) or public.is_campaign_gm(campaign_id));
create policy "events write"  on public.campaign_events for insert to authenticated
  with check (public.is_campaign_gm(campaign_id));
create policy "events delete" on public.campaign_events for delete to authenticated
  using (public.is_campaign_gm(campaign_id));

-- GM: change only fate points, stress and consequences on a player's character.
-- Each GM change bumps "gmrev" so the player's app knows to take the GM's values.
create or replace function public.gm_set_play(p_char uuid, p_patch jsonb)
returns jsonb language plpgsql security definer set search_path = public as $$
declare
  c   characters;
  v   jsonb := '{}'::jsonb;
  out jsonb;
begin
  select * into c from characters where id = p_char;
  if not found or c.campaign_id is null or not is_campaign_gm(c.campaign_id) then
    raise exception 'That character isn''t in a campaign you run';
  end if;
  if p_patch ? 'fp' then
    v := v || jsonb_build_object('fp', greatest(0, least(99, (p_patch->>'fp')::int)));
  end if;
  if jsonb_typeof(p_patch->'stress') = 'object' then
    v := v || jsonb_build_object('stress', p_patch->'stress');
  end if;
  if jsonb_typeof(p_patch->'cq') = 'object' then
    v := v || jsonb_build_object('cq', p_patch->'cq');
  end if;
  update characters
     set data = data || v || jsonb_build_object('gmrev', coalesce((data->>'gmrev')::int, 0) + 1),
         updated_at = now()
   where id = p_char
  returning data into out;
  return out;
end $$;

-- When a player's app saves with an older copy of the GM's changes,
-- keep the GM's fate points, stress and consequences instead of overwriting them.
create or replace function public.keep_gm_changes()
returns trigger language plpgsql as $$
begin
  if coalesce((old.data->>'gmrev')::int, 0) > coalesce((new.data->>'gmrev')::int, 0) then
    new.data := new.data || jsonb_build_object(
      'fp', old.data->'fp', 'stress', old.data->'stress', 'cq', old.data->'cq', 'gmrev', old.data->'gmrev');
  end if;
  return new;
end $$;

drop trigger if exists characters_keep_gm on public.characters;
create trigger characters_keep_gm before update on public.characters
  for each row execute function public.keep_gm_changes();

revoke execute on function public.gm_set_play(uuid, jsonb) from public, anon;
grant  execute on function public.gm_set_play(uuid, jsonb) to authenticated;

-- Shared dice log: rolls made by characters in a campaign and by the GM.
create table if not exists public.rolls (
  id          uuid primary key,
  campaign_id uuid not null references public.campaigns (id) on delete cascade,
  user_id     uuid not null references auth.users (id) on delete cascade,
  who         text not null default '',
  label       text not null default '',
  base        integer not null default 0,
  dice        jsonb not null default '[]'::jsonb,
  mods        jsonb not null default '[]'::jsonb,
  total       integer not null default 0,
  gm          boolean not null default false,
  hidden      boolean not null default false,
  created_at  timestamptz not null default now()
);
create index if not exists rolls_campaign_idx on public.rolls (campaign_id, created_at desc);
alter table public.rolls enable row level security;

drop policy if exists "rolls read"   on public.rolls;
drop policy if exists "rolls insert" on public.rolls;
drop policy if exists "rolls update" on public.rolls;
drop policy if exists "rolls delete" on public.rolls;
create policy "rolls read"   on public.rolls for select to authenticated
  using (public.is_campaign_gm(campaign_id) or (public.is_campaign_member(campaign_id) and not hidden));
create policy "rolls insert" on public.rolls for insert to authenticated
  with check (user_id = auth.uid() and public.is_campaign_member(campaign_id)
              and ((not gm and not hidden) or public.is_campaign_gm(campaign_id)));
create policy "rolls update" on public.rolls for update to authenticated
  using (user_id = auth.uid())
  with check (user_id = auth.uid() and public.is_campaign_member(campaign_id)
              and ((not gm and not hidden) or public.is_campaign_gm(campaign_id)));
create policy "rolls delete" on public.rolls for delete to authenticated
  using (user_id = auth.uid() or public.is_campaign_gm(campaign_id));

-- Keep only the newest 200 rolls per campaign.
create or replace function public.trim_rolls()
returns trigger language plpgsql security definer set search_path = public as $$
begin
  delete from rolls where id in (
    select id from rolls where campaign_id = new.campaign_id order by created_at desc offset 200);
  return null;
end $$;
drop trigger if exists rolls_trim on public.rolls;
create trigger rolls_trim after insert on public.rolls
  for each row execute function public.trim_rolls();

-- Live updates: let the apps hear about changes to these tables.
do $$
declare t text;
begin
  foreach t in array array['characters', 'campaigns', 'campaign_members', 'scene_aspects', 'campaign_events', 'rolls'] loop
    begin
      execute format('alter publication supabase_realtime add table public.%I', t);
    exception when duplicate_object or undefined_object then null;
    end;
  end loop;
end $$;

-- Keep-alive check used by the GitHub Action (stops the free project from pausing).
create or replace function public.ping()
returns integer language sql stable as $$ select 1 $$;

revoke execute on function public.create_campaign(text)  from public, anon;
revoke execute on function public.join_campaign(text)    from public, anon;
revoke execute on function public.leave_campaign(uuid)   from public, anon;
grant  execute on function public.create_campaign(text)  to authenticated;
grant  execute on function public.join_campaign(text)    to authenticated;
grant  execute on function public.leave_campaign(uuid)   to authenticated;
grant  execute on function public.ping()                 to anon, authenticated;
