create index audit_logs_recent on public.audit_logs (created_at desc, id desc);

create function public.booking_roster(
    p_check_in date default null, p_limit integer default 50, p_offset integer default 0
) returns jsonb
language sql stable security invoker
set search_path = ''
as $$
    with matching as (
        select b.id, t.name as tier, b.check_in, b.check_out, b.guests,
               b.fee_total, b.total_amount, b.status, b.created_at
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

create function public.recent_pricing_audit(
    p_limit integer default 50, p_offset integer default 0
) returns jsonb
language sql stable security invoker
set search_path = ''
as $$
    select coalesce(jsonb_agg(to_jsonb(entries) order by created_at desc, id desc), '[]'::jsonb)
    from (
        select a.id, a.created_at, a.trigger_event, t.name as tier, a.stay_date,
               a.old_rate, a.new_rate, a.mode, a.driver_summary
        from public.audit_logs as a
        left join public.room_tiers as t on t.id = a.tier_id
        order by a.created_at desc, a.id desc
        limit least(greatest(coalesce(p_limit, 50), 1), 100)
        offset greatest(coalesce(p_offset, 0), 0)
    ) as entries;
$$;

create function public.check_in_booking(p_booking_id uuid) returns jsonb
language plpgsql security invoker
set search_path = ''
as $$
declare
    booking public.bookings%rowtype;
    business_date date := (statement_timestamp() at time zone 'Asia/Kolkata')::date;
begin
    select * into booking from public.bookings where id = p_booking_id for update;
    if booking.id is null then
        raise sqlstate 'PT404' using message = 'Booking not found';
    end if;
    if booking.status = 'checked_in' then
        return jsonb_build_object('id', booking.id, 'status', booking.status);
    end if;
    if booking.status <> 'confirmed' or booking.check_in <> business_date then
        raise sqlstate 'PT409' using message = 'Only confirmed bookings arriving today (IST) can check in';
    end if;

    update public.bookings set status = 'checked_in' where id = booking.id;
    insert into public.audit_logs (correlation_id, trigger_event, tier_id, stay_date, driver_summary)
    values (booking.id, 'check_in', booking.tier_id, booking.check_in,
            jsonb_build_object('booking_id', booking.id));
    return jsonb_build_object('id', booking.id, 'status', 'checked_in');
end;
$$;

revoke execute on function public.booking_roster(date, integer, integer),
    public.recent_pricing_audit(integer, integer), public.check_in_booking(uuid)
    from public, anon, authenticated;
grant execute on function public.booking_roster(date, integer, integer),
    public.recent_pricing_audit(integer, integer), public.check_in_booking(uuid)
    to service_role;
