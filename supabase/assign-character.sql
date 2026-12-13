-- Fate Builder: permanent character assignment (2026-12-13)
-- Paste into Supabase > SQL Editor > New query, then press Run.
-- Idempotent: safe to run more than once. Also included at the end of
-- supabase/schema.sql, so running the whole schema applies it too.
--
-- The GM of a campaign can permanently transfer a character in that
-- campaign to a player who has already joined it. The character stays
-- in the campaign; owner_id changes, so the player owns and edits it in
-- the player app while the GM keeps campaign visibility (characters
-- read policy). Pending compel offers follow the character to its new
-- owner. There is no undo in the app: the GM can assign it again to
-- another joined player if it was sent to the wrong person.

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
