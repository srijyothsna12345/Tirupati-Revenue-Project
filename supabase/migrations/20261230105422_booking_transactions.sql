create function public.quote_or_book(
    p_tier text, p_check_in date, p_check_out date, p_guests integer,
    p_request_key uuid default null, p_versions bigint[] default null,
    p_total integer default null
) returns jsonb
language plpgsql
security invoker
set search_path = ''
as $$
declare
    business_date date := (statement_timestamp() at time zone 'Asia/Kolkata')::date;
    tier public.room_tiers%rowtype;
    booking public.bookings%rowtype;
    fee integer;
    room_total integer;
    versions bigint[];
    nights jsonb;
    available integer;
begin
    if p_request_key is not null then
        perform pg_advisory_xact_lock(hashtextextended(p_request_key::text, 0));
        select * into booking from public.bookings where request_key = p_request_key;
    end if;

    select * into tier from public.room_tiers where name = p_tier for share;
    if tier.id is null then
        raise sqlstate 'PT422' using message = 'Unknown room tier';
    end if;

    if booking.id is not null then
        if row(booking.tier_id, booking.check_in, booking.check_out, booking.guests, booking.total_amount)
            is distinct from row(tier.id, p_check_in, p_check_out, p_guests, p_total) then
            raise sqlstate 'PT409' using message = 'Request key already used for another booking';
        end if;
    else
        if p_guests is null or p_guests not between 1 and tier.max_guests
            or p_check_in is null or p_check_out is null or p_check_in < business_date
            or p_check_out <= p_check_in or p_check_out > business_date + 30 then
            raise sqlstate 'PT422' using message = 'Invalid guests or dates for the 30-day IST booking window';
        end if;

        insert into public.daily_prices (tier_id, stay_date, capacity, live_rate, suggested_rate)
        select tier.id, p_check_in + day_offset, tier.inventory, tier.base_rate, tier.base_rate
        from generate_series(0, p_check_out - p_check_in - 1) as days(day_offset)
        order by day_offset
        on conflict (tier_id, stay_date) do nothing;

        perform 1 from public.daily_prices
        where tier_id = tier.id and stay_date >= p_check_in and stay_date < p_check_out
        order by stay_date for update;

        fee := greatest(0, p_guests - tier.included_guests) * tier.extra_person_fee;
        select sum(live_rate), min(capacity - booked_rooms),
               array_agg(version order by stay_date),
               jsonb_agg(jsonb_build_object('date', stay_date, 'room_rate', live_rate,
                                          'extra_fee', fee) order by stay_date)
        into room_total, available, versions, nights
        from public.daily_prices
        where tier_id = tier.id and stay_date >= p_check_in and stay_date < p_check_out;

        if available < 1 then
            raise sqlstate 'PT409' using message = 'A night in this stay has sold out';
        end if;
        if p_request_key is null then
            return jsonb_build_object('tier', tier.name, 'check_in', p_check_in, 'check_out', p_check_out,
                'guests', p_guests, 'nights', nights, 'versions', versions, 'available', available,
                'room_total', room_total, 'extra_fee', fee * (p_check_out - p_check_in),
                'total', room_total + fee * (p_check_out - p_check_in), 'business_date', business_date);
        end if;
        if versions is distinct from p_versions
            or room_total + fee * (p_check_out - p_check_in) is distinct from p_total then
            raise sqlstate 'PT409' using message = 'Quote changed. Request a new quote';
        end if;

        insert into public.bookings (tier_id, request_key, check_in, check_out, guests, fee_total, total_amount)
        values (tier.id, p_request_key, p_check_in, p_check_out, p_guests,
                fee * (p_check_out - p_check_in), p_total)
        returning * into booking;

        insert into public.booking_nights (booking_id, tier_id, stay_date, booked_rate, fee_snapshot)
        select booking.id, tier.id, stay_date, live_rate, fee
        from public.daily_prices
        where tier_id = tier.id and stay_date >= p_check_in and stay_date < p_check_out;

        update public.daily_prices set booked_rooms = booked_rooms + 1,
            version = version + 1, updated_at = now()
        where tier_id = tier.id and stay_date >= p_check_in and stay_date < p_check_out;

        insert into public.audit_logs (correlation_id, trigger_event, tier_id, stay_date, driver_summary)
        select booking.id, 'booking', tier.id, stay_date,
               jsonb_build_object('booking_id', booking.id, 'inventory_delta', -1)
        from public.booking_nights where booking_id = booking.id;
    end if;

    select jsonb_agg(jsonb_build_object('date', stay_date, 'room_rate', booked_rate,
                                       'extra_fee', fee_snapshot) order by stay_date)
    into nights from public.booking_nights where booking_id = booking.id;
    return jsonb_build_object('id', booking.id, 'tier', tier.name,
        'check_in', booking.check_in, 'check_out', booking.check_out, 'guests', booking.guests,
        'status', booking.status, 'nights', nights, 'room_total', booking.total_amount - booking.fee_total,
        'extra_fee', booking.fee_total, 'total', booking.total_amount);
end;
$$;

create function public.cancel_booking(p_booking_id uuid) returns jsonb
language plpgsql
security invoker
set search_path = ''
as $$
declare
    booking public.bookings%rowtype;
begin
    select * into booking from public.bookings where id = p_booking_id for update;
    if booking.id is null then
        raise sqlstate 'PT404' using message = 'Booking not found';
    end if;
    if booking.status = 'cancelled' then
        return jsonb_build_object('id', booking.id, 'status', 'cancelled');
    end if;
    if booking.status <> 'confirmed' then
        raise sqlstate 'PT409' using message = 'Only confirmed bookings can be cancelled';
    end if;

    perform 1 from public.daily_prices as prices
    join public.booking_nights as nights using (tier_id, stay_date)
    where nights.booking_id = booking.id order by prices.stay_date for update of prices;

    update public.daily_prices as prices set booked_rooms = booked_rooms - 1,
        version = version + 1, updated_at = now()
    from public.booking_nights as nights
    where nights.booking_id = booking.id and prices.tier_id = nights.tier_id
        and prices.stay_date = nights.stay_date;

    update public.bookings set status = 'cancelled' where id = booking.id;
    insert into public.audit_logs (correlation_id, trigger_event, tier_id, stay_date, driver_summary)
    select booking.id, 'cancellation', tier_id, stay_date,
           jsonb_build_object('booking_id', booking.id, 'inventory_delta', 1)
    from public.booking_nights where booking_id = booking.id;
    return jsonb_build_object('id', booking.id, 'status', 'cancelled');
end;
$$;

revoke execute on function public.quote_or_book(text, date, date, integer, uuid, bigint[], integer),
    public.cancel_booking(uuid) from public, anon, authenticated;
grant execute on function public.quote_or_book(text, date, date, integer, uuid, bigint[], integer),
    public.cancel_booking(uuid) to service_role;
grant select on public.room_tiers, public.daily_prices, public.bookings, public.booking_nights to service_role;
grant insert on public.daily_prices, public.bookings, public.booking_nights, public.audit_logs to service_role;
grant update on public.daily_prices, public.bookings, public.room_tiers to service_role;
