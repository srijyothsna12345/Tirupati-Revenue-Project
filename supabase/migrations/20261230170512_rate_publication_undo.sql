alter table public.audit_logs add column published_version bigint;

create function public.capture_published_version() returns trigger
language plpgsql security invoker
set search_path = ''
as $$
begin
    select version into new.published_version from public.daily_prices
    where tier_id = new.tier_id and stay_date = new.stay_date and live_rate = new.new_rate;
    return new;
end;
$$;

revoke execute on function public.capture_published_version() from public, anon, authenticated;

create trigger capture_published_version before insert on public.audit_logs
for each row
when (new.trigger_event in ('manual_apply', 'sync_all', 'auto_pilot_apply'))
execute function public.capture_published_version();

create unique index audit_rate_undo_once on public.audit_logs (prior_action_id)
    where trigger_event = 'rate_undo';

create function public.undo_published_rate(p_audit_id uuid) returns jsonb
language plpgsql security invoker
set search_path = ''
as $$
declare
    today date := (statement_timestamp() at time zone 'Asia/Kolkata')::date;
    original public.audit_logs%rowtype;
    price public.daily_prices%rowtype;
    tier public.room_tiers%rowtype;
    reversal_id uuid;
begin
    select * into original from public.audit_logs where id = p_audit_id;
    if not found then
        raise sqlstate 'PT404' using message = 'Audit entry not found';
    end if;
    if original.published_version is null or original.old_rate is null
        or original.trigger_event not in ('manual_apply', 'sync_all', 'auto_pilot_apply') then
        raise sqlstate 'PT422' using message = 'This audit entry cannot be undone';
    end if;
    select * into tier from public.room_tiers where id = original.tier_id for share;
    select * into price from public.daily_prices
    where tier_id = original.tier_id and stay_date = original.stay_date for update;

    select id into reversal_id from public.audit_logs
    where prior_action_id = original.id and trigger_event = 'rate_undo';
    if found then
        return jsonb_build_object('audit_id', reversal_id, 'already_undone', true);
    end if;
    if price.version is distinct from original.published_version or price.live_rate is distinct from original.new_rate
        or price.locked or original.stay_date < today or original.stay_date >= today + 30
        or original.old_rate not between tier.floor_rate and tier.ceiling_rate then
        raise sqlstate 'PT409' using message = 'Pricing changed since publication. This rate can no longer be undone';
    end if;

    update public.daily_prices set live_rate = original.old_rate, version = version + 1, updated_at = now()
    where tier_id = original.tier_id and stay_date = original.stay_date;
    insert into public.audit_logs (correlation_id, trigger_event, tier_id, stay_date, old_rate, new_rate, mode, prior_action_id)
    values (gen_random_uuid(), 'rate_undo', original.tier_id, original.stay_date,
        original.new_rate, original.old_rate, 'co_pilot', original.id)
    returning id into reversal_id;
    return jsonb_build_object('audit_id', reversal_id, 'already_undone', false, 'live_rate', original.old_rate);
end;
$$;

revoke execute on function public.undo_published_rate(uuid) from public, anon, authenticated;
grant execute on function public.undo_published_rate(uuid) to service_role;

create or replace function public.recent_pricing_audit(
    p_limit integer default 50, p_offset integer default 0
) returns jsonb
language sql stable security invoker
set search_path = ''
as $$
    select coalesce(jsonb_agg(to_jsonb(entries) order by created_at desc, id desc), '[]'::jsonb)
    from (
        select a.id, a.created_at, a.trigger_event, t.name as tier, a.stay_date,
               a.old_rate, a.new_rate, a.mode, a.driver_summary, a.prior_action_id,
               coalesce(a.published_version = p.version and a.new_rate = p.live_rate and not p.locked
                   and a.old_rate between t.floor_rate and t.ceiling_rate
                   and a.stay_date >= (statement_timestamp() at time zone 'Asia/Kolkata')::date
                   and a.stay_date < (statement_timestamp() at time zone 'Asia/Kolkata')::date + 30, false) as can_undo
        from public.audit_logs as a
        left join public.room_tiers as t on t.id = a.tier_id
        left join public.daily_prices as p on p.tier_id = a.tier_id and p.stay_date = a.stay_date
            and a.published_version is not null
        order by a.created_at desc, a.id desc
        limit least(greatest(coalesce(p_limit, 50), 1), 100)
        offset greatest(coalesce(p_offset, 0), 0)
    ) as entries;
$$;
