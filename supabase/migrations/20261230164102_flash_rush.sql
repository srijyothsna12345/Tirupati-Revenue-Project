create unique index audit_logs_flash_rush_request
    on public.audit_logs (correlation_id) where trigger_event = 'flash_rush';

create function public.simulate_flash_rush(
    p_tier text, p_stay_date date, p_version bigint, p_request_key uuid
) returns jsonb
language plpgsql security invoker
set search_path = ''
as $$
declare
    today date := (statement_timestamp() at time zone 'Asia/Kolkata')::date;
    tier public.room_tiers%rowtype;
    price public.daily_prices%rowtype;
    prior public.audit_logs%rowtype;
    booking jsonb;
    confirmed integer;
    requested integer;
    added integer;
    result jsonb;
begin
    if p_request_key is null then
        raise sqlstate 'PT422' using message = 'Provide a request key';
    end if;
    perform pg_advisory_xact_lock(hashtextextended('flash_rush:' || p_request_key::text, 0));
    select * into tier from public.room_tiers where name = p_tier for share;
    if tier.id is null then
        raise sqlstate 'PT422' using message = 'Unknown room tier';
    end if;

    select * into prior from public.audit_logs
    where correlation_id = p_request_key and trigger_event = 'flash_rush';
    if prior.id is not null then
        if prior.tier_id is distinct from tier.id or prior.stay_date is distinct from p_stay_date then
            raise sqlstate 'PT409' using message = 'Request key already used for another flash rush';
        end if;
        return prior.driver_summary;
    end if;
    if p_stay_date is null or p_stay_date < today or p_stay_date >= today + 30 then
        raise sqlstate 'PT422' using message = 'Choose a date in the 30-day IST window';
    end if;

    select * into price from public.daily_prices
    where tier_id = tier.id and stay_date = p_stay_date for update;
    if price.version is distinct from p_version then
        raise sqlstate 'PT409' using message = 'Inventory changed. Refresh pricing and try again';
    end if;
    if price.version is null then
        insert into public.daily_prices (tier_id, stay_date, capacity, live_rate, suggested_rate)
        values (tier.id, p_stay_date, tier.inventory, tier.base_rate, tier.base_rate)
        on conflict do nothing returning * into price;
        if not found then
            raise sqlstate 'PT409' using message = 'Inventory changed. Refresh pricing and try again';
        end if;
    end if;

    select count(*) into confirmed
    from public.booking_nights as nights
    join public.bookings as bookings on bookings.id = nights.booking_id
    where nights.tier_id = tier.id and nights.stay_date = p_stay_date and bookings.status = 'confirmed';
    requested := greatest(1, (confirmed + 3) / 4);
    added := least(requested, price.capacity - price.booked_rooms);

    for room in 1..added loop
        booking := public.quote_or_book(tier.name, p_stay_date, p_stay_date + 1, tier.included_guests,
            gen_random_uuid(), array[price.version + room - 1], price.live_rate);
        update public.bookings set simulated_rush = true where id = (booking->>'id')::uuid;
    end loop;

    result := jsonb_build_object(
        'tier', tier.name, 'date', p_stay_date, 'requested', requested, 'added', added,
        'booked_before', price.booked_rooms, 'booked_after', price.booked_rooms + added,
        'available', price.capacity - price.booked_rooms - added, 'live_rate', price.live_rate
    );
    insert into public.audit_logs (correlation_id, trigger_event, tier_id, stay_date, mode, driver_summary)
    values (p_request_key, 'flash_rush', tier.id, p_stay_date, 'co_pilot', result);
    return result;
end;
$$;

revoke execute on function public.simulate_flash_rush(text, date, bigint, uuid) from public, anon, authenticated;
grant execute on function public.simulate_flash_rush(text, date, bigint, uuid) to service_role;

create or replace function public.booking_roster(
    p_check_in date default null, p_limit integer default 50, p_offset integer default 0
) returns jsonb
language sql stable security invoker
set search_path = ''
as $$
    with matching as (
        select b.id, t.name as tier, b.check_in, b.check_out, b.guests,
               b.fee_total, b.total_amount, b.status, b.created_at, b.simulated_rush
        from public.bookings as b
        join public.room_tiers as t on t.id = b.tier_id
        where p_check_in is null or b.check_in = p_check_in
    ), page as (
        select * from matching
        order by check_in desc, created_at desc, id desc
        limit least(greatest(coalesce(p_limit, 50), 1), 100)
        offset greatest(coalesce(p_offset, 0), 0)
    )
    select jsonb_build_object(
        'business_date', (statement_timestamp() at time zone 'Asia/Kolkata')::date,
        'total', count(*),
        'arrivals', count(*) filter (where status <> 'cancelled'),
        'confirmed', count(*) filter (where status = 'confirmed'),
        'checked_in', count(*) filter (where status = 'checked_in'),
        'rows', (select coalesce(jsonb_agg(to_jsonb(page) order by check_in desc, created_at desc, id desc), '[]'::jsonb) from page)
    )
    from matching;
$$;
