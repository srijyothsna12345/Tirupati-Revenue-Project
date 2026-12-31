create function public.seed_demo() returns jsonb
language plpgsql security definer
set search_path = ''
as $$
declare
    seed_result jsonb;
    current_epoch uuid;
begin
    -- Use the reset lock order so initialization and its empty-state check are atomic.
    lock table public.pricing_automation, public.daily_prices, public.bookings, public.booking_nights,
        public.local_events, public.competitor_rates, public.audit_logs in access exclusive mode nowait;

    select driver_summary into seed_result
    from public.audit_logs where trigger_event = 'demo_seed';
    if found then
        return seed_result;
    end if;

    if exists (select 1 from public.daily_prices)
        or exists (select 1 from public.bookings)
        or exists (select 1 from public.local_events)
        or exists (select 1 from public.competitor_rates)
        or exists (select 1 from public.audit_logs) then
        raise sqlstate 'PT409' using message = 'Seed requires an empty demo database. Existing demo data was preserved';
    end if;

    select epoch into strict current_epoch from public.pricing_automation;
    seed_result := public.reset_demo(gen_random_uuid(), current_epoch);
    insert into public.audit_logs (correlation_id, trigger_event, mode, driver_summary)
    values ((seed_result->>'generation')::uuid, 'demo_seed', 'co_pilot', seed_result);
    return seed_result;
exception when lock_not_available then
    raise sqlstate 'PT409' using message = 'Demo data is in use. Retry the seed command';
end;
$$;

revoke execute on function public.seed_demo() from public, anon, authenticated;
grant execute on function public.seed_demo() to service_role;
