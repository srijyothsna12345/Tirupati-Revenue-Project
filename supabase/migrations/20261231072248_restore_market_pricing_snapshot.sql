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
        from public.audit_logs as audit
        join dates using (stay_date)
        where trigger_event in ('booking', 'cancellation')
          and exists (select 1 from public.bookings where id = audit.correlation_id)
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
