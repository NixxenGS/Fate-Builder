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

-- ═════════════════════════════════════════════════════════════
-- Audit hardening (2026-12-12). Safe to re-run. Neftali: run this
-- whole file again in Supabase SQL Editor to apply.
-- ═════════════════════════════════════════════════════════════

-- Size/shape caps so one account cannot store unbounded or malformed JSON.
alter table public.characters drop constraint if exists characters_data_size;
alter table public.characters add constraint characters_data_size
  check (pg_column_size(data) <= 524288 and char_length(name) <= 200);
alter table public.gm_state drop constraint if exists gm_state_data_size;
alter table public.gm_state add constraint gm_state_data_size
  check (pg_column_size(data) <= 1048576);
alter table public.campaign_events drop constraint if exists campaign_events_payload_size;
alter table public.campaign_events add constraint campaign_events_payload_size
  check (pg_column_size(payload) <= 8192);
alter table public.profiles drop constraint if exists profiles_lengths;
alter table public.profiles add constraint profiles_lengths
  check (char_length(coalesce(display_name,'')) <= 80 and char_length(coalesce(avatar_url,'')) <= 500);
alter table public.campaigns drop constraint if exists campaigns_scene_name_len;
alter table public.campaigns add constraint campaigns_scene_name_len
  check (char_length(scene_name) <= 120);
alter table public.rolls drop constraint if exists rolls_shape;
alter table public.rolls add constraint rolls_shape check (
  char_length(who) <= 120 and char_length(label) <= 200
  and base between -9 and 20 and total between -20 and 40
  and jsonb_typeof(dice) = 'array' and jsonb_array_length(dice) <= 4
  and jsonb_typeof(mods) = 'array' and jsonb_array_length(mods) <= 40
  and pg_column_size(dice) + pg_column_size(mods) <= 8192);

-- Rolls get a server timestamp; clients cannot back/forward-date the log.
create or replace function public.rolls_stamp()
returns trigger language plpgsql as $$
begin
  if tg_op = 'INSERT' then new.created_at := now(); end if;
  return new;
end $$;
drop trigger if exists rolls_stamp on public.rolls;
create trigger rolls_stamp before insert on public.rolls
  for each row execute function public.rolls_stamp();

-- Safe gmrev handling: a poisoned non-integer gmrev can no longer break edits.
create or replace function public.gmrev_of(d jsonb)
returns integer language sql immutable as $$
  select case when (d->>'gmrev') ~ '^[0-9]{1,9}$' then (d->>'gmrev')::int else 0 end
$$;
create or replace function public.keep_gm_changes()
returns trigger language plpgsql as $$
begin
  if public.gmrev_of(old.data) > public.gmrev_of(new.data) then
    new.data := new.data || jsonb_build_object(
      'fp', old.data->'fp', 'stress', old.data->'stress', 'cq', old.data->'cq', 'gmrev', old.data->'gmrev');
  end if;
  return new;
end $$;
-- gm_set_play: validate fp numeric, cap stress/cq size, allow confAt, safe gmrev.
create or replace function public.gm_set_play(p_char uuid, p_patch jsonb)
returns jsonb language plpgsql security definer set search_path = public as $$
declare c characters; v jsonb := '{}'::jsonb; out jsonb;
begin
  select * into c from characters where id = p_char;
  if not found or c.campaign_id is null or not is_campaign_gm(c.campaign_id) then
    raise exception 'That character isn''t in a campaign you run';
  end if;
  if (p_patch->>'fp') ~ '^-?[0-9]{1,3}$' then
    v := v || jsonb_build_object('fp', greatest(0, least(99, (p_patch->>'fp')::int)));
  end if;
  if jsonb_typeof(p_patch->'stress') = 'object' and pg_column_size(p_patch->'stress') <= 4096 then
    v := v || jsonb_build_object('stress', p_patch->'stress');
  end if;
  if jsonb_typeof(p_patch->'cq') = 'object' and pg_column_size(p_patch->'cq') <= 8192 then
    v := v || jsonb_build_object('cq', p_patch->'cq');
  end if;
  if (p_patch->>'confAt') ~ '^[0-9]{1,15}$' then
    v := v || jsonb_build_object('confAt', (p_patch->>'confAt')::bigint);
  end if;
  update characters
     set data = data || v || jsonb_build_object('gmrev', public.gmrev_of(data) + 1),
         updated_at = now()
   where id = p_char returning data into out;
  return out;
end $$;
revoke execute on function public.gm_set_play(uuid, jsonb) from public, anon;
grant  execute on function public.gm_set_play(uuid, jsonb) to authenticated;

-- Join codes: CSPRNG generation + GM rotation (removing a player + rotating
-- the code makes removal effective; the old code stops working).
create or replace function public.new_join_code()
returns text language plpgsql volatile as $$
declare v_alpha text := 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'; v_code text;
begin
  loop
    v_code := '';
    for i in 1..6 loop
      v_code := v_code || substr(v_alpha, 1 + (get_byte(gen_random_bytes(1),0) % length(v_alpha)), 1);
    end loop;
    exit when not exists (select 1 from campaigns where code = v_code);
  end loop;
  return v_code;
end $$;
create or replace function public.create_campaign(p_name text)
returns json language plpgsql security definer set search_path = public as $$
declare v_id uuid; v_name text := trim(coalesce(p_name, '')); v_code text;
begin
  if auth.uid() is null then raise exception 'Sign in first'; end if;
  if v_name = '' then raise exception 'Give the campaign a name'; end if;
  v_code := public.new_join_code();
  insert into campaigns (name, code, gm_id) values (left(v_name, 80), v_code, auth.uid()) returning id into v_id;
  insert into campaign_members (campaign_id, user_id, role) values (v_id, auth.uid(), 'gm');
  return json_build_object('id', v_id, 'name', left(v_name, 80), 'code', v_code, 'role', 'gm');
end $$;
create or replace function public.rotate_campaign_code(p_campaign uuid)
returns text language plpgsql security definer set search_path = public as $$
declare v_code text;
begin
  if not is_campaign_gm(p_campaign) then raise exception 'Only the GM can rotate the join code'; end if;
  v_code := public.new_join_code();
  update campaigns set code = v_code where id = p_campaign;
  return v_code;
end $$;
revoke execute on function public.create_campaign(text) from public, anon;
revoke execute on function public.rotate_campaign_code(uuid) from public, anon;
grant  execute on function public.create_campaign(text) to authenticated;
grant  execute on function public.rotate_campaign_code(uuid) to authenticated;

-- ═════════════════════════════════════════════════════════════
-- Upgrades (2026-12-12): compel offers, player scene invokes, clocks.
-- Safe to re-run. Run this whole file again in Supabase SQL Editor.
-- Until then the apps degrade gracefully (clear toasts, nothing breaks).
-- ═════════════════════════════════════════════════════════════

-- Clocks live in scene_aspects with kind 'clock': text = name,
-- free_invokes = filled segments, segments = total (4/6/8).
-- Hidden clocks never leave gm_state, so they cannot leak to players.
alter table public.scene_aspects add column if not exists segments integer not null default 0;
alter table public.scene_aspects drop constraint if exists scene_aspects_segments_range;
alter table public.scene_aspects add constraint scene_aspects_segments_range
  check (segments between 0 and 12);
alter table public.scene_aspects drop constraint if exists scene_aspects_kind_check;
alter table public.scene_aspects add constraint scene_aspects_kind_check
  check (kind in ('situation', 'boost', 'zone', 'clock'));

-- Compel results are logged as campaign events.
alter table public.campaign_events drop constraint if exists campaign_events_kind_check;
alter table public.campaign_events add constraint campaign_events_kind_check
  check (kind in ('milestone', 'compel'));

-- Player: spend one free invoke on a visible scene aspect/boost, atomically.
-- (scene_aspects writes are GM-only; this is the one player write, checked here.)
create or replace function public.spend_scene_invoke(p_aspect uuid)
returns jsonb language plpgsql security definer set search_path = public as $$
declare a scene_aspects;
begin
  update scene_aspects
     set free_invokes = free_invokes - 1
   where id = p_aspect
     and free_invokes > 0
     and not hidden
     and kind <> 'clock'
     and public.is_campaign_member(campaign_id)
  returning * into a;
  if not found then
    raise exception 'No free invoke left on that aspect';
  end if;
  if a.kind = 'boost' and a.free_invokes = 0 then
    delete from scene_aspects where id = a.id;
    return jsonb_build_object('free_invokes', 0, 'gone', true);
  end if;
  return jsonb_build_object('free_invokes', a.free_invokes, 'gone', false);
end $$;
revoke execute on function public.spend_scene_invoke(uuid) from public, anon;
grant  execute on function public.spend_scene_invoke(uuid) to authenticated;

-- Compel offers: GM offers, the target player accepts (+1 FP) or refuses (-1 FP).
-- Only the GM and the target player can see an offer. All writes go through
-- the functions below, so an offer can only be answered once.
create table if not exists public.compel_offers (
  id           uuid primary key default gen_random_uuid(),
  campaign_id  uuid not null references public.campaigns (id) on delete cascade,
  character_id uuid not null references public.characters (id) on delete cascade,
  player_id    uuid not null references auth.users (id) on delete cascade,
  gm_id        uuid not null references auth.users (id) on delete cascade,
  aspect       text not null check (char_length(aspect) between 1 and 200),
  note         text not null default '' check (char_length(note) <= 500),
  status       text not null default 'pending'
               check (status in ('pending', 'accepted', 'refused', 'cancelled')),
  created_at   timestamptz not null default now(),
  responded_at timestamptz
);
create index if not exists compel_offers_campaign_idx on public.compel_offers (campaign_id, created_at desc);
create index if not exists compel_offers_player_idx   on public.compel_offers (player_id, status);
alter table public.compel_offers enable row level security;
grant select on public.compel_offers to authenticated;
drop policy if exists "compels read" on public.compel_offers;
create policy "compels read" on public.compel_offers for select to authenticated
  using (gm_id = auth.uid() or player_id = auth.uid());
-- (No insert/update/delete policies: writes only via the functions below.)

create or replace function public.create_compel_offer(p_char uuid, p_aspect text, p_note text)
returns jsonb language plpgsql security definer set search_path = public as $$
declare c characters; o compel_offers; v_aspect text := trim(coalesce(p_aspect, ''));
begin
  select * into c from characters where id = p_char;
  if not found or c.campaign_id is null or not is_campaign_gm(c.campaign_id) then
    raise exception 'That character isn''t in a campaign you run';
  end if;
  if v_aspect = '' then raise exception 'Name the aspect being compelled'; end if;
  if exists (select 1 from compel_offers where character_id = p_char and status = 'pending') then
    raise exception 'That character already has a compel waiting for an answer';
  end if;
  insert into compel_offers (campaign_id, character_id, player_id, gm_id, aspect, note)
  values (c.campaign_id, c.id, c.owner_id, auth.uid(), left(v_aspect, 200), left(coalesce(p_note, ''), 500))
  returning * into o;
  return to_jsonb(o);
end $$;

create or replace function public.respond_compel(p_offer uuid, p_accept boolean)
returns jsonb language plpgsql security definer set search_path = public as $$
declare o compel_offers; c characters; v_fp integer;
begin
  select * into o from compel_offers
   where id = p_offer and player_id = auth.uid() and status = 'pending'
   for update;
  if not found then raise exception 'That compel was already answered or cancelled'; end if;
  select * into c from characters where id = o.character_id for update;
  if not found then raise exception 'That character no longer exists'; end if;
  v_fp := case when (c.data->>'fp') ~ '^[0-9]{1,3}$' then (c.data->>'fp')::int else 0 end;
  if not p_accept and v_fp < 1 then
    raise exception 'You need a fate point to refuse a compel — accept it instead';
  end if;
  v_fp := greatest(0, least(99, v_fp + case when p_accept then 1 else -1 end));
  update compel_offers
     set status = case when p_accept then 'accepted' else 'refused' end,
         responded_at = now()
   where id = o.id;
  update characters
     set data = data || jsonb_build_object('fp', v_fp, 'gmrev', public.gmrev_of(data) + 1),
         updated_at = now()
   where id = c.id;
  insert into campaign_events (campaign_id, kind, payload)
  values (o.campaign_id, 'compel', jsonb_build_object(
    'character_id', o.character_id, 'aspect', o.aspect,
    'result', case when p_accept then 'accepted' else 'refused' end));
  return jsonb_build_object(
    'status', case when p_accept then 'accepted' else 'refused' end,
    'fp', v_fp, 'character_id', o.character_id);
end $$;

create or replace function public.cancel_compel(p_offer uuid)
returns void language plpgsql security definer set search_path = public as $$
begin
  update compel_offers set status = 'cancelled', responded_at = now()
   where id = p_offer and gm_id = auth.uid() and status = 'pending';
  if not found then raise exception 'That compel is no longer pending'; end if;
end $$;

revoke execute on function public.create_compel_offer(uuid, text, text) from public, anon;
revoke execute on function public.respond_compel(uuid, boolean)          from public, anon;
revoke execute on function public.cancel_compel(uuid)                   from public, anon;
grant  execute on function public.create_compel_offer(uuid, text, text) to authenticated;
grant  execute on function public.respond_compel(uuid, boolean)          to authenticated;
grant  execute on function public.cancel_compel(uuid)                   to authenticated;

-- Live updates for compel offers.
do $$
begin
  begin
    alter publication supabase_realtime add table public.compel_offers;
  exception when duplicate_object or undefined_object then null;
  end;
end $$;

-- ═════════════════════════════════════════════════════════════
-- Permanent character assignment (2026-12-13). Safe to re-run.
-- GM transfers a campaign character's ownership to a joined player;
-- it stays in the campaign and the GM keeps visibility. Pending
-- compel offers follow the character. Also in assign-character.sql.
-- ═════════════════════════════════════════════════════════════

create or replace function public.assign_character(p_campaign uuid, p_character uuid, p_new_owner uuid)
returns jsonb language plpgsql security definer set search_path = public as $$
declare
  c characters;
  v_prev uuid;
begin
  if auth.uid() is null then raise exception 'Sign in first'; end if;
  if not is_campaign_gm(p_campaign) then
    raise exception 'Only the GM of this campaign can assign its characters';
  end if;
  select * into c from characters
   where id = p_character and campaign_id = p_campaign
   for update;
  if not found then
    raise exception 'That character isn''t in this campaign';
  end if;
  if not exists (
    select 1 from campaign_members
     where campaign_id = p_campaign and user_id = p_new_owner and role = 'player'
  ) then
    raise exception 'That player has not joined this campaign yet — they must join with the campaign code first';
  end if;
  if c.owner_id = p_new_owner then
    raise exception 'That player already owns this character';
  end if;
  v_prev := c.owner_id;
  update characters
     set owner_id = p_new_owner,
         updated_at = now()
   where id = p_character;
  update compel_offers
     set player_id = p_new_owner
   where character_id = p_character and status = 'pending';
  return jsonb_build_object(
    'character_id', p_character,
    'campaign_id', p_campaign,
    'owner_id', p_new_owner,
    'previous_owner_id', v_prev,
    'name', c.name);
end $$;

revoke execute on function public.assign_character(uuid, uuid, uuid) from public, anon;
grant  execute on function public.assign_character(uuid, uuid, uuid) to authenticated;
