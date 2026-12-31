create table public.demo_reset_archive (
    generation uuid primary key,
    business_date date not null,
    state jsonb not null
);

alter table public.demo_reset_archive enable row level security;
revoke all on public.demo_reset_archive from anon, authenticated, service_role;
grant select, insert on public.demo_reset_archive to service_role;

create function public.reset_demo(p_generation uuid, p_epoch uuid) returns jsonb
language plpgsql security definer
set search_path = ''
as $$
declare
    today date := (statement_timestamp() at time zone 'Asia/Kolkata')::date;
    reset_time timestamptz := statement_timestamp();
    previous public.pricing_automation%rowtype;
    previous_date date;
    next_version bigint;
    fixture_date date := today + 21;
    seeded_tier public.room_tiers%rowtype;
begin
    if p_generation is null or p_epoch is null then
        raise sqlstate 'PT422' using message = 'Provide a confirmed reset request';
    end if;
    -- Fail promptly if a booking, publication, or market edit is in progress.
    lock table public.pricing_automation, public.daily_prices, public.bookings, public.booking_nights,
        public.local_events, public.competitor_rates, public.audit_logs in access exclusive mode nowait;

    select business_date into previous_date from public.demo_reset_archive where generation = p_generation;
    if found then
        return jsonb_build_object('generation', p_generation, 'business_date', previous_date,
            'flash_rush_date', previous_date + 21);
    end if;
    select * into strict previous from public.pricing_automation;
    if previous.epoch is distinct from p_epoch then
        raise sqlstate 'PT409' using message = 'Demo state changed. Refresh and confirm the reset again';
    end if;

    select coalesce(max(version), 1) + 1 into next_version from public.daily_prices;
    insert into public.demo_reset_archive (generation, business_date, state)
    values (p_generation, today, jsonb_build_object(
        'pricing_automation', to_jsonb(previous),
        'daily_prices', (select coalesce(jsonb_agg(prices), '[]'::jsonb) from public.daily_prices prices),
        'bookings', (select coalesce(jsonb_agg(bookings), '[]'::jsonb) from public.bookings bookings),
        'booking_nights', (select coalesce(jsonb_agg(nights), '[]'::jsonb) from public.booking_nights nights),
        'local_events', (select coalesce(jsonb_agg(events), '[]'::jsonb) from public.local_events events),
        'competitor_rates', (select coalesce(jsonb_agg(rates), '[]'::jsonb) from public.competitor_rates rates)
    ));
    update public.pricing_automation set mode = 'co_pilot', epoch = gen_random_uuid();
    delete from public.booking_nights;
    delete from public.bookings;
    delete from public.daily_prices;
    delete from public.local_events;
    delete from public.competitor_rates;

    insert into public.daily_prices (tier_id, stay_date, capacity, live_rate, suggested_rate, version)
    select tiers.id, today + days.offset_days, tiers.inventory, tiers.base_rate, tiers.base_rate, next_version
    from public.room_tiers as tiers cross join generate_series(0, 29) as days(offset_days);

    select * into strict seeded_tier from public.room_tiers where name = 'Standard';
    with seeded as (
        insert into public.bookings (tier_id, request_key, check_in, check_out, guests,
            fee_total, total_amount, created_at)
        select seeded_tier.id, gen_random_uuid(), fixture_date, fixture_date + 1, seeded_tier.included_guests,
            0, seeded_tier.base_rate, reset_time - age
        from unnest(array[interval '3 hours', interval '2 hours', interval '5 minutes']) as offsets(age)
        returning id, created_at
    ), nights as (
        insert into public.booking_nights (booking_id, tier_id, stay_date, booked_rate, fee_snapshot)
        select id, seeded_tier.id, fixture_date, seeded_tier.base_rate, 0 from seeded
    )
    insert into public.audit_logs (correlation_id, trigger_event, tier_id, stay_date, created_at, driver_summary)
    select id, 'booking', seeded_tier.id, fixture_date, created_at,
        jsonb_build_object('booking_id', id, 'inventory_delta', -1, 'demo_generation', p_generation)
    from seeded;
    update public.daily_prices set booked_rooms = 3
    where tier_id = seeded_tier.id and stay_date = fixture_date;

    insert into public.audit_logs (correlation_id, trigger_event, mode, driver_summary)
    values (p_generation, 'demo_reset', 'co_pilot',
        jsonb_build_object('generation', p_generation, 'business_date', today, 'flash_rush_date', fixture_date));
    return jsonb_build_object('generation', p_generation, 'business_date', today,
        'flash_rush_date', fixture_date);
exception when lock_not_available then
    raise sqlstate 'PT409' using message = 'Demo data is in use. Try the reset again';
end;
$$;

revoke execute on function public.reset_demo(uuid, uuid) from public, anon, authenticated;
grant execute on function public.reset_demo(uuid, uuid) to service_role;

create or replace function public.pricing_snapshot(p_business_date date) returns jsonb
language sql stable security invoker
set search_path = ''
as $$
    with contracted as (
        select nights.tier_id, nights.stay_date, sum(nights.booked_rate) as room_revenue
        from public.booking_nights as nights
        join public.bookings as bookings on bookings.id = nights.booking_id
        where bookings.status in ('confirmed', 'checked_in')
          and nights.stay_date >= p_business_date and nights.stay_date < p_business_date + 30
        group by nights.tier_id, nights.stay_date
    ), pickup as (
        select tier_id, stay_date,
               sum(case trigger_event when 'booking' then 1 else -1 end)
                   filter (where created_at >= statement_timestamp() - interval '1 hour') as net_rooms,
               sum(case trigger_event when 'booking' then 1 else -1 end)
                   filter (where created_at >= statement_timestamp() - interval '24 hours') as net_rooms_24h,
               sum(case trigger_event when 'booking' then 1 else -1 end) as net_rooms_7d
        from public.audit_logs
        where trigger_event in ('booking', 'cancellation')
          and exists (select 1 from public.bookings where id = audit_logs.correlation_id)
          and created_at >= statement_timestamp() - interval '7 days'
          and stay_date >= p_business_date and stay_date < p_business_date + 30
        group by tier_id, stay_date
    )
    select coalesce(jsonb_agg(jsonb_build_object(
        'tier', tiers.name, 'date', p_business_date + days.offset_days,
        'capacity', coalesce(prices.capacity, tiers.inventory),
        'booked_rooms', coalesce(prices.booked_rooms, 0),
        'live_rate', coalesce(prices.live_rate, tiers.base_rate),
        'locked', coalesce(prices.locked, false), 'version', prices.version,
        'contracted_room_revenue', coalesce(contracted.room_revenue, 0),
        'net_pickup', coalesce(pickup.net_rooms, 0), 'net_pickup_24h', coalesce(pickup.net_rooms_24h, 0), 'net_pickup_7d', coalesce(pickup.net_rooms_7d, 0)
    ) order by days.offset_days, tiers.name), '[]'::jsonb)
    from public.room_tiers as tiers
    cross join generate_series(0, 29) as days(offset_days)
    left join public.daily_prices as prices
        on prices.tier_id = tiers.id and prices.stay_date = p_business_date + days.offset_days
    left join contracted
        on contracted.tier_id = tiers.id and contracted.stay_date = p_business_date + days.offset_days
    left join pickup
        on pickup.tier_id = tiers.id and pickup.stay_date = p_business_date + days.offset_days;
$$;

revoke execute on function public.pricing_snapshot(date) from public, anon, authenticated;
grant execute on function public.pricing_snapshot(date) to service_role;
grant select on public.audit_logs to service_role;

