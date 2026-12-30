create function public.update_published_price(
    p_tier text, p_stay_date date, p_version bigint, p_rate integer default null,
    p_locked boolean default null, p_drivers jsonb default '{}'::jsonb
) returns jsonb
language plpgsql security invoker
set search_path = ''
as $$
declare
    business_date date := (statement_timestamp() at time zone 'Asia/Kolkata')::date;
    tier public.room_tiers%rowtype;
    price public.daily_prices%rowtype;
    created boolean;
    old_rate integer;
    audit_id uuid;
begin
    if (p_rate is null) = (p_locked is null) or p_stay_date is null
        or p_stay_date < business_date or p_stay_date >= business_date + 30 then
        raise sqlstate 'PT422' using message = 'Provide one pricing action within the 30-day IST window';
    end if;

    select * into tier from public.room_tiers where name = p_tier for share;
    if tier.id is null then
        raise sqlstate 'PT422' using message = 'Unknown room tier';
    end if;
    if p_rate is not null and p_rate not between tier.floor_rate and tier.ceiling_rate then
        raise sqlstate 'PT422' using message = 'Rate is outside tier bounds';
    end if;

    insert into public.daily_prices (tier_id, stay_date, capacity, live_rate, suggested_rate)
    values (tier.id, p_stay_date, tier.inventory, tier.base_rate, tier.base_rate)
    on conflict (tier_id, stay_date) do nothing
    returning * into price;
    created := found;
    if not created then
        select * into strict price from public.daily_prices
        where tier_id = tier.id and stay_date = p_stay_date for update;
    end if;
    if p_version is distinct from (case when created then null else price.version end) then
        raise sqlstate 'PT409' using message = 'Pricing row changed. Refresh pricing and try again';
    end if;
    if p_rate is not null and price.locked then
        raise sqlstate 'PT409' using message = 'The selected date is locked';
    end if;

    if coalesce(p_rate, price.live_rate) <> price.live_rate
        or coalesce(p_locked, price.locked) <> price.locked then
        old_rate := price.live_rate;
        update public.daily_prices
        set live_rate = coalesce(p_rate, live_rate),
            suggested_rate = coalesce(p_rate, suggested_rate),
            locked = coalesce(p_locked, locked),
            drivers = case when p_rate is null then drivers else p_drivers end,
            version = version + 1, updated_at = now()
        where tier_id = tier.id and stay_date = p_stay_date
        returning * into price;

        insert into public.audit_logs (correlation_id, trigger_event, tier_id, stay_date,
                                       old_rate, new_rate, mode, driver_summary)
        values (gen_random_uuid(),
                case when p_rate is not null then 'manual_apply'
                     when p_locked then 'rate_lock' else 'rate_unlock' end,
                tier.id, p_stay_date, old_rate, price.live_rate, 'co_pilot',
                case when p_rate is not null then p_drivers
                     else jsonb_build_object('locked', price.locked) end)
        returning id into audit_id;
    end if;

    return jsonb_build_object('tier', tier.name, 'date', p_stay_date, 'live_rate', price.live_rate,
        'locked', price.locked, 'version', price.version, 'audit_id', audit_id);
end;
$$;

revoke execute on function public.update_published_price(text, date, bigint, integer, boolean, jsonb)
    from public, anon, authenticated;
grant execute on function public.update_published_price(text, date, bigint, integer, boolean, jsonb)
    to service_role;
