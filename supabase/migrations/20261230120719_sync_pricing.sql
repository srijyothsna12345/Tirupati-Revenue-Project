create function public.sync_published_prices(p_rows jsonb) returns jsonb
language plpgsql security invoker
set search_path = ''
as $$
declare
    business_date date := (statement_timestamp() at time zone 'Asia/Kolkata')::date;
    correlation uuid := gen_random_uuid();
    candidate record;
    tier public.room_tiers%rowtype;
    price public.daily_prices%rowtype;
    published_rate integer;
    target_rate integer;
    maximum_step integer;
    audit_id uuid;
    reason text;
    outcomes jsonb := '[]'::jsonb;
begin
    if p_rows is null or jsonb_typeof(p_rows) <> 'array' then
        raise sqlstate 'PT422' using message = 'Provide a pricing batch';
    end if;
    if jsonb_array_length(p_rows) not between 1 and 120 or exists (
        select 1 from jsonb_to_recordset(p_rows) as items(tier text, stay_date date)
        group by tier, stay_date having count(*) > 1
    ) then
        raise sqlstate 'PT422' using message = 'Provide 1 to 120 distinct pricing rows';
    end if;

    for candidate in
        select * from jsonb_to_recordset(p_rows) as items(
            tier text, stay_date date, version bigint, recommended_rate integer, drivers jsonb
        )
        order by stay_date, tier
    loop
        reason := null;
        audit_id := null;
        target_rate := null;
        select * into tier from public.room_tiers where name = candidate.tier for share;
        if tier.id is null then
            reason := 'unknown_tier';
        elsif candidate.stay_date is null or candidate.stay_date < business_date
            or candidate.stay_date >= business_date + 30 then
            reason := 'outside_window';
        elsif candidate.recommended_rate is null
            or candidate.recommended_rate not between tier.floor_rate and tier.ceiling_rate then
            reason := 'outside_bounds';
        else
            select * into price from public.daily_prices
            where tier_id = tier.id and stay_date = candidate.stay_date for update;
            published_rate := coalesce(price.live_rate, tier.base_rate);
            maximum_step := (published_rate::bigint * 15 / 100)::integer;
            target_rate := greatest(tier.floor_rate, least(tier.ceiling_rate,
                case when abs(candidate.recommended_rate::bigint - published_rate) < 50 then published_rate
                    else published_rate::bigint + greatest(-maximum_step, least(maximum_step,
                        candidate.recommended_rate::bigint - published_rate)) end))::integer;

            if price.locked then
                reason := 'locked';
            elsif price.version is distinct from candidate.version then
                reason := 'stale';
            elsif target_rate = published_rate then
                reason := case when candidate.recommended_rate = published_rate then 'unchanged' else 'below_threshold' end;
            elsif price.version is null then
                insert into public.daily_prices (tier_id, stay_date, capacity, live_rate, suggested_rate)
                values (tier.id, candidate.stay_date, tier.inventory, tier.base_rate, tier.base_rate)
                on conflict (tier_id, stay_date) do nothing
                returning * into price;
                if not found then
                    reason := 'stale';
                end if;
            end if;
            if reason is null then
                update public.daily_prices set live_rate = target_rate,
                    suggested_rate = candidate.recommended_rate, drivers = coalesce(candidate.drivers, '{}'::jsonb),
                    version = version + 1, updated_at = now()
                where tier_id = tier.id and stay_date = candidate.stay_date;

                insert into public.audit_logs (correlation_id, trigger_event, tier_id, stay_date,
                                               old_rate, new_rate, mode, driver_summary)
                values (correlation, 'sync_all', tier.id, candidate.stay_date, published_rate, target_rate,
                        'co_pilot', coalesce(candidate.drivers, '{}'::jsonb)
                            || jsonb_build_object('recommended_rate', candidate.recommended_rate))
                returning id into audit_id;
            end if;
        end if;

        outcomes := outcomes || jsonb_build_array(jsonb_build_object(
            'tier', candidate.tier, 'date', candidate.stay_date, 'status', coalesce(reason, 'published'),
            'live_rate', case when audit_id is not null then target_rate end,
            'capped', audit_id is not null and target_rate <> candidate.recommended_rate, 'audit_id', audit_id
        ));
    end loop;

    return jsonb_build_object('correlation_id', correlation, 'rows', outcomes);
end;
$$;

revoke execute on function public.sync_published_prices(jsonb) from public, anon, authenticated;
grant execute on function public.sync_published_prices(jsonb) to service_role;
