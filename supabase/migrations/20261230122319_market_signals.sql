grant select, insert, delete on public.local_events to service_role;
grant select, insert, update on public.competitor_rates to service_role;

create unique index local_events_manual_identity
    on public.local_events (lower(title), start_date, end_date) where source = 'manual';

create function public.invalidate_market_rates(p_start date, p_end date, p_tier uuid) returns void
language sql security invoker
set search_path = ''
as $$
    insert into public.daily_prices (tier_id, stay_date, capacity, live_rate, suggested_rate)
    select tiers.id, p_start + days.offset_days, tiers.inventory, tiers.base_rate, tiers.base_rate
    from public.room_tiers as tiers
    cross join generate_series(0, p_end - p_start) as days(offset_days)
    where p_tier is null or tiers.id = p_tier
    order by days.offset_days, tiers.name
    on conflict (tier_id, stay_date) do update
      set version = public.daily_prices.version + 1, updated_at = now();
$$;

create function public.market_events() returns jsonb
language sql stable security invoker
set search_path = ''
as $$
    select coalesce(jsonb_agg(to_jsonb(events) order by start_date, id), '[]'::jsonb)
    from public.local_events as events
    where events.end_date >= (statement_timestamp() at time zone 'Asia/Kolkata')::date;
$$;

create function public.update_market_event(
    p_id uuid default null, p_title text default null, p_start date default null,
    p_end date default null, p_boost integer default null
) returns jsonb
language plpgsql security invoker
set search_path = ''
as $$
declare
    today date := (statement_timestamp() at time zone 'Asia/Kolkata')::date;
    event public.local_events%rowtype;
    action text;
begin
    if p_id is null then
        if p_title is null or char_length(btrim(p_title)) not between 1 and 80
            or p_start is null or p_end is null or p_boost is null
            or p_start < today or p_end < p_start or p_end >= today + 30
            or p_boost not between 1 and 100 then
            raise sqlstate 'PT422' using message = 'Provide an event with a title, dates in the IST window and a 1–100% boost';
        end if;
        insert into public.local_events (title, event_type, start_date, end_date, demand_boost_pct, source)
        values (btrim(p_title), 'local_event', p_start, p_end, p_boost, 'manual')
        on conflict (lower(title), start_date, end_date) where source = 'manual' do nothing
        returning * into event;
        if not found then
            select * into event from public.local_events
            where lower(title) = lower(btrim(p_title)) and start_date = p_start
                and end_date = p_end and source = 'manual';
            if event.demand_boost_pct is distinct from p_boost then
                raise sqlstate 'PT409' using message = 'An event with this title and date range already exists';
            end if;
            return to_jsonb(event);
        end if;
        action := 'event_added';
    else
        delete from public.local_events where id = p_id returning * into event;
        if event.id is null then raise sqlstate 'PT404' using message = 'Event not found'; end if;
        action := 'event_removed';
    end if;

    perform public.invalidate_market_rates(greatest(today, event.start_date), least(today + 29, event.end_date), null);
    insert into public.audit_logs (correlation_id, trigger_event, stay_date, mode, driver_summary)
    values (event.id, action, event.start_date, 'co_pilot',
            jsonb_build_object('event', event.title, 'end_date', event.end_date, 'boost_pct', event.demand_boost_pct));
    return to_jsonb(event);
end;
$$;

create function public.market_competitor_rates(p_tier text, p_stay_date date) returns jsonb
language sql stable security invoker
set search_path = ''
as $$
    select coalesce(jsonb_agg(to_jsonb(rates) - 'tier_id' order by competitor), '[]'::jsonb)
    from public.competitor_rates as rates
    join public.room_tiers as tiers on tiers.id = rates.tier_id
    where tiers.name = p_tier and rates.stay_date = p_stay_date;
$$;

create function public.update_market_competitor(
    p_tier text, p_stay_date date, p_competitor text, p_rate integer, p_observed_at timestamptz
) returns jsonb
language plpgsql security invoker
set search_path = ''
as $$
declare
    today date := (statement_timestamp() at time zone 'Asia/Kolkata')::date;
    tier uuid;
    observation public.competitor_rates%rowtype;
    previous_rate integer;
begin
    select id into tier from public.room_tiers where name = p_tier;
    if tier is null or p_stay_date is null or p_stay_date < today or p_stay_date >= today + 30
        or p_competitor is null
        or p_competitor not in ('Marasa Sarovar Premiere', 'Fortune Select Grand Ridge', 'Taj Tirupati')
        or p_rate is null or p_rate not between 1 and 100000 then
        raise sqlstate 'PT422' using message = 'Provide a known competitor, room tier, stay date and rate';
    end if;

    select * into observation from public.competitor_rates
    where tier_id = tier and stay_date = p_stay_date and competitor = p_competitor for update;
    if observation.observed_at is distinct from p_observed_at then
        raise sqlstate 'PT409' using message = 'Competitor observation changed. Refresh and try again';
    end if;
    previous_rate := observation.rate;
    if previous_rate = p_rate then return to_jsonb(observation) - 'tier_id'; end if;
    if previous_rate is null then
        insert into public.competitor_rates(tier_id, stay_date, competitor, rate)
        values (tier, p_stay_date, p_competitor, p_rate)
        on conflict do nothing returning * into observation;
        if not found then
            raise sqlstate 'PT409' using message = 'Competitor observation changed. Refresh and try again';
        end if;
    else
        update public.competitor_rates set rate = p_rate, observed_at = clock_timestamp()
        where tier_id = tier and stay_date = p_stay_date and competitor = p_competitor
        returning * into observation;
    end if;

    perform public.invalidate_market_rates(p_stay_date, p_stay_date, tier);
    insert into public.audit_logs (correlation_id, trigger_event, tier_id, stay_date, mode, driver_summary)
    values (gen_random_uuid(), 'competitor_change', tier, p_stay_date, 'co_pilot',
            jsonb_build_object('competitor', p_competitor, 'previous_observation', previous_rate, 'new_observation', p_rate));
    return to_jsonb(observation) - 'tier_id';
end;
$$;

revoke execute on function public.invalidate_market_rates(date, date, uuid), public.market_events(),
    public.update_market_event(uuid, text, date, date, integer), public.market_competitor_rates(text, date),
    public.update_market_competitor(text, date, text, integer, timestamptz)
    from public, anon, authenticated;
grant execute on function public.invalidate_market_rates(date, date, uuid), public.market_events(),
    public.update_market_event(uuid, text, date, date, integer), public.market_competitor_rates(text, date),
    public.update_market_competitor(text, date, text, integer, timestamptz)
    to service_role;

create or replace function public.pricing_snapshot(p_business_date date) returns jsonb
language sql stable security invoker
set search_path = ''
as $$
    with dates as (
        select p_business_date + offset_days as stay_date
        from generate_series(0, 29) as days(offset_days)
    ), contracted as (
        select nights.tier_id, nights.stay_date, sum(nights.booked_rate) as room_revenue
        from public.booking_nights as nights
        join public.bookings as bookings on bookings.id = nights.booking_id
        join dates using (stay_date)
        where bookings.status in ('confirmed', 'checked_in')
        group by nights.tier_id, nights.stay_date
    ), pickup as (
        select tier_id, stay_date,
               sum(case trigger_event when 'booking' then 1 else -1 end)
                   filter (where created_at >= statement_timestamp() - interval '1 hour') as net_rooms,
               sum(case trigger_event when 'booking' then 1 else -1 end)
                   filter (where created_at >= statement_timestamp() - interval '24 hours') as net_rooms_24h,
               sum(case trigger_event when 'booking' then 1 else -1 end) as net_rooms_7d
        from public.audit_logs
        join dates using (stay_date)
        where trigger_event in ('booking', 'cancellation')
          and created_at >= statement_timestamp() - interval '7 days'
        group by tier_id, stay_date
    ), competition as (
        select tier_id, stay_date,
            percentile_cont(0.5) within group (order by rate) as median_rate
        from public.competitor_rates
        join dates using (stay_date)
        group by tier_id, stay_date
    ), events as (
        select dates.stay_date, least(100, sum(demand_boost_pct)) as boost_pct
        from dates
        join public.local_events on dates.stay_date between start_date and end_date
        group by dates.stay_date
    )
    select coalesce(jsonb_agg(jsonb_build_object(
        'tier', tiers.name, 'date', dates.stay_date,
        'capacity', coalesce(prices.capacity, tiers.inventory),
        'booked_rooms', coalesce(prices.booked_rooms, 0),
        'live_rate', coalesce(prices.live_rate, tiers.base_rate),
        'locked', coalesce(prices.locked, false), 'version', prices.version,
        'contracted_room_revenue', coalesce(contracted.room_revenue, 0),
        'net_pickup', coalesce(pickup.net_rooms, 0),
        'net_pickup_24h', coalesce(pickup.net_rooms_24h, 0),
        'net_pickup_7d', coalesce(pickup.net_rooms_7d, 0),
        'competitor_rate', competition.median_rate,
        'event_boost_pct', coalesce(events.boost_pct, 0)
    ) order by dates.stay_date, tiers.name), '[]'::jsonb)
    from public.room_tiers as tiers
    cross join dates
    left join public.daily_prices as prices on prices.tier_id = tiers.id and prices.stay_date = dates.stay_date
    left join contracted on contracted.tier_id = tiers.id and contracted.stay_date = dates.stay_date
    left join pickup on pickup.tier_id = tiers.id and pickup.stay_date = dates.stay_date
    left join competition on competition.tier_id = tiers.id and competition.stay_date = dates.stay_date
    left join events on events.stay_date = dates.stay_date;
$$;
