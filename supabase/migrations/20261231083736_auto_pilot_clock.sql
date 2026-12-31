alter table public.pricing_automation
    add column clock_processed_at timestamptz not null default statement_timestamp();

create index audit_pickup_expiry on public.audit_logs (created_at)
    where trigger_event in ('booking', 'cancellation');

create function public.restart_pricing_clock() returns trigger
language plpgsql security invoker
set search_path = ''
as $$
begin
    new.clock_processed_at := statement_timestamp();
    return new;
end;
$$;

create trigger restart_pricing_clock before update of epoch on public.pricing_automation
for each row when (old.epoch is distinct from new.epoch)
execute function public.restart_pricing_clock();

create function public.poll_auto_pricing() returns jsonb
language plpgsql security invoker
set search_path = ''
as $$
declare
    tick timestamptz := statement_timestamp();
    today date := (tick at time zone 'Asia/Kolkata')::date;
    previous_tick timestamptz;
    due record;
begin
    -- An epoch change starts the clock fresh. Serialize due ticks across workers.
    select clock_processed_at into previous_tick
    from public.pricing_automation
    where mode = 'auto_pilot'
      and (clock_processed_at <= tick - interval '1 minute'
           or (clock_processed_at at time zone 'Asia/Kolkata')::date < today)
    for no key update;

    if found then
        if (previous_tick at time zone 'Asia/Kolkata')::date < today then
            perform public.invalidate_market_rates(today, today + 29, null);
        else
            for due in
                select distinct audit.stay_date, audit.tier_id, tiers.name
                from (values (interval '1 hour'), (interval '24 hours'), (interval '7 days')) as windows(age)
                join public.audit_logs as audit
                  on audit.created_at >= previous_tick - windows.age
                 and audit.created_at < tick - windows.age
                join public.room_tiers as tiers on tiers.id = audit.tier_id
                where audit.trigger_event in ('booking', 'cancellation')
                  and audit.stay_date >= today and audit.stay_date < today + 30
                  and exists (select 1 from public.bookings where id = audit.correlation_id)
                order by audit.stay_date, tiers.name
            loop
                perform public.invalidate_market_rates(due.stay_date, due.stay_date, due.tier_id);
            end loop;
        end if;
        update public.pricing_automation set clock_processed_at = tick;
    end if;

    return public.auto_pricing_state();
end;
$$;

revoke execute on function public.restart_pricing_clock(), public.poll_auto_pricing()
    from public, anon, authenticated;
grant execute on function public.poll_auto_pricing() to service_role;
