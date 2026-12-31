create policy "Demo clients can receive refresh broadcasts"
on realtime.messages for select to anon, authenticated
using (extension = 'broadcast' and (select realtime.topic()) = 'tirupati-demo-refresh');

create function public.broadcast_demo_refresh() returns trigger
language plpgsql security definer
set search_path = ''
as $$
begin
    perform realtime.send('{}'::jsonb, 'refresh', 'tirupati-demo-refresh', true);
    return null;
end;
$$;

revoke execute on function public.broadcast_demo_refresh() from public, anon, authenticated;

create trigger refresh_daily_prices after insert or update or delete on public.daily_prices
for each statement execute function public.broadcast_demo_refresh();

create trigger refresh_bookings after insert or update or delete on public.bookings
for each statement execute function public.broadcast_demo_refresh();

create trigger refresh_audit after insert on public.audit_logs
for each statement execute function public.broadcast_demo_refresh();
