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
