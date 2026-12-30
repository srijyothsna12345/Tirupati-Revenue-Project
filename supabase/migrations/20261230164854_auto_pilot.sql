create table public.pricing_automation (
    singleton boolean primary key default true check (singleton),
    mode text not null default 'co_pilot' check (mode in ('co_pilot', 'auto_pilot')),
    epoch uuid not null default gen_random_uuid()
);
insert into public.pricing_automation default values;
alter table public.pricing_automation enable row level security;
revoke all on public.pricing_automation from anon, authenticated;
grant select, update on public.pricing_automation to service_role;

alter table public.daily_prices add column auto_event_id uuid, add column auto_epoch uuid;
create index daily_prices_auto_work on public.daily_prices (auto_epoch, stay_date)
    where auto_event_id is not null;

create function public.track_pricing_input() returns trigger
language plpgsql security invoker
set search_path = ''
as $$
declare
    active_epoch uuid;
begin
    if tg_op = 'INSERT' then
        if new.booked_rooms = 0 and new.version = 1 then return new; end if;
    elsif new.live_rate <> old.live_rate or (new.locked and not old.locked) then
        new.auto_event_id := null;
        new.auto_epoch := null;
        return new;
    elsif new.booked_rooms = old.booked_rooms and new.version = old.version then
        return new;
    end if;

    select epoch into active_epoch from public.pricing_automation where mode = 'auto_pilot';
    new.auto_event_id := case when active_epoch is not null then gen_random_uuid() end;
    new.auto_epoch := active_epoch;
    return new;
end;
$$;

create trigger daily_prices_auto_input before insert or update on public.daily_prices
for each row execute function public.track_pricing_input();

create or replace function public.invalidate_market_rates(p_start date, p_end date, p_tier uuid) returns void
language sql security invoker
set search_path = ''
as $$
    insert into public.daily_prices (tier_id, stay_date, capacity, live_rate, suggested_rate, version)
    select tiers.id, p_start + days.offset_days, tiers.inventory, tiers.base_rate, tiers.base_rate, 2
    from public.room_tiers as tiers
    cross join generate_series(0, p_end - p_start) as days(offset_days)
    where p_tier is null or tiers.id = p_tier
    order by days.offset_days, tiers.name
    on conflict (tier_id, stay_date) do update
      set version = public.daily_prices.version + 1, updated_at = now();
$$;

create function public.auto_pricing_state() returns jsonb
language sql stable security invoker
set search_path = ''
as $$
    select jsonb_build_object('mode', settings.mode, 'epoch', settings.epoch,
        'rows', case when settings.mode = 'auto_pilot' then (
            select coalesce(jsonb_agg(jsonb_build_object(
                'tier', tiers.name, 'date', prices.stay_date, 'event_id', prices.auto_event_id, 'version', prices.version
            ) order by prices.stay_date, tiers.name), '[]'::jsonb)
            from public.daily_prices as prices
            join public.room_tiers as tiers on tiers.id = prices.tier_id
            where prices.auto_epoch = settings.epoch and prices.auto_event_id is not null
                and prices.stay_date >= (statement_timestamp() at time zone 'Asia/Kolkata')::date
                and prices.stay_date < (statement_timestamp() at time zone 'Asia/Kolkata')::date + 30
        ) else '[]'::jsonb end)
    from public.pricing_automation as settings;
$$;

create function public.set_pricing_mode(p_mode text, p_epoch uuid) returns jsonb
language plpgsql security invoker
set search_path = ''
as $$
declare
    settings public.pricing_automation%rowtype;
begin
    if p_mode is null or p_mode not in ('co_pilot', 'auto_pilot') then
        raise sqlstate 'PT422' using message = 'Choose Co-Pilot or Auto-Pilot';
    end if;
    select * into strict settings from public.pricing_automation for update;
    if settings.epoch is distinct from p_epoch then
        raise sqlstate 'PT409' using message = 'Pricing mode changed. Refresh and try again';
    end if;
    if settings.mode <> p_mode then
        update public.pricing_automation set mode = p_mode, epoch = gen_random_uuid()
        returning * into settings;
        insert into public.audit_logs (correlation_id, trigger_event, mode, driver_summary)
        values (settings.epoch, 'pricing_mode_changed', settings.mode, jsonb_build_object('mode', settings.mode));
    end if;
    return jsonb_build_object('mode', settings.mode, 'epoch', settings.epoch);
end;
$$;

revoke execute on function public.track_pricing_input(), public.auto_pricing_state(), public.set_pricing_mode(text, uuid)
    from public, anon, authenticated;
grant execute on function public.track_pricing_input(), public.auto_pricing_state(), public.set_pricing_mode(text, uuid)
    to service_role;

create function public.publish_price_batch(p_rows jsonb, p_epoch uuid) returns jsonb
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
    if p_epoch is not null then
        perform 1 from public.pricing_automation
        where mode = 'auto_pilot' and epoch = p_epoch for share;
        if not found then return jsonb_build_object('correlation_id', null, 'rows', '[]'::jsonb); end if;
    end if;

    if p_rows is null or jsonb_typeof(p_rows) <> 'array' then
        raise sqlstate 'PT422' using message = 'Provide a pricing batch';
    end if;
    if jsonb_array_length(p_rows) not between 1 and 120 or exists (
        select 1 from jsonb_to_recordset(p_rows) as items(tier text, stay_date date)
        group by items.tier, items.stay_date having count(*) > 1
    ) then
        raise sqlstate 'PT422' using message = 'Provide 1 to 120 distinct pricing rows';
    end if;

    for candidate in
        select * from jsonb_to_recordset(p_rows) as items(
            tier text, stay_date date, version bigint, recommended_rate integer, drivers jsonb, event_id uuid
        )
        order by items.stay_date, items.tier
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

            if p_epoch is not null and (candidate.event_id is null
                or price.auto_event_id is distinct from candidate.event_id
                or price.auto_epoch is distinct from p_epoch) then
                reason := 'superseded';
            elsif price.locked then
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
                values (correlation, case when p_epoch is null then 'sync_all' else 'auto_pilot_apply' end, tier.id, candidate.stay_date, published_rate, target_rate,
                        case when p_epoch is null then 'co_pilot' else 'auto_pilot' end, coalesce(candidate.drivers, '{}'::jsonb)
                            || jsonb_build_object('recommended_rate', candidate.recommended_rate)
                            || case when p_epoch is null then '{}'::jsonb else jsonb_build_object('event_id', candidate.event_id) end)
                returning id into audit_id;
            elsif p_epoch is not null and reason in ('locked', 'unchanged', 'below_threshold') then
                update public.daily_prices set auto_event_id = null, auto_epoch = null
                where tier_id = tier.id and stay_date = candidate.stay_date;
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

revoke execute on function public.publish_price_batch(jsonb, uuid) from public, anon, authenticated;
grant execute on function public.publish_price_batch(jsonb, uuid) to service_role;

create or replace function public.sync_published_prices(p_rows jsonb) returns jsonb
language sql security invoker
set search_path = ''
as $$
    select public.publish_price_batch(p_rows, null);
$$;
