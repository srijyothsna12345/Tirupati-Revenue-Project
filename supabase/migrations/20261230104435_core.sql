begin;

create table public.room_tiers (
    id uuid primary key default gen_random_uuid(),
    name text not null unique,
    floor_rate integer not null check (floor_rate > 0),
    base_rate integer not null,
    ceiling_rate integer not null,
    inventory integer not null check (inventory > 0),
    included_guests integer not null check (included_guests > 0),
    max_guests integer not null,
    extra_person_fee integer not null check (extra_person_fee >= 0),
    cancellation_pct integer not null check (cancellation_pct between 5 and 10),
    check (floor_rate <= base_rate and base_rate <= ceiling_rate and ceiling_rate <= 2 * base_rate),
    check (included_guests <= max_guests)
);

insert into public.room_tiers
    (name, floor_rate, base_rate, ceiling_rate, inventory, included_guests, max_guests, extra_person_fee, cancellation_pct)
values
    ('Standard', 1950, 2800, 5600, 20, 2, 3, 600, 8),
    ('Deluxe', 2950, 4200, 8400, 16, 2, 3, 800, 7),
    ('Executive Family', 4500, 6400, 12800, 10, 4, 6, 1000, 6),
    ('Temple-View Suite', 6800, 9500, 19000, 4, 2, 4, 1500, 5);

create table public.daily_prices (
    tier_id uuid references public.room_tiers(id),
    stay_date date not null,
    capacity integer not null check (capacity > 0),
    booked_rooms integer not null default 0 check (booked_rooms between 0 and capacity),
    forecast_rooms numeric check (forecast_rooms between 0 and capacity),
    live_rate integer not null check (live_rate > 0),
    suggested_rate integer not null check (suggested_rate > 0),
    locked boolean not null default false,
    drivers jsonb not null default '{}'::jsonb,
    model_version text,
    version bigint not null default 1,
    updated_at timestamptz not null default now(),
    primary key (tier_id, stay_date)
);

create table public.bookings (
    id uuid primary key default gen_random_uuid(),
    tier_id uuid not null references public.room_tiers(id),
    request_key uuid not null unique,
    check_in date not null,
    check_out date not null check (check_out > check_in),
    guests integer not null check (guests > 0),
    fee_total integer not null check (fee_total >= 0),
    total_amount integer not null check (total_amount >= fee_total),
    status text not null default 'confirmed' check (status in ('confirmed','cancelled','checked_in')),
    simulated_rush boolean not null default false,
    created_at timestamptz not null default now(),
    unique (id, tier_id)
);
create index bookings_arrivals on public.bookings (check_in, status);

create table public.booking_nights (
    booking_id uuid,
    tier_id uuid not null,
    stay_date date,
    booked_rate integer not null check (booked_rate > 0),
    fee_snapshot integer not null check (fee_snapshot >= 0),
    primary key (booking_id, stay_date),
    foreign key (booking_id, tier_id) references public.bookings (id, tier_id),
    foreign key (tier_id, stay_date) references public.daily_prices (tier_id, stay_date)
);

create table public.local_events (
    id uuid primary key default gen_random_uuid(),
    title text not null,
    event_type text not null,
    start_date date not null,
    end_date date not null check (end_date >= start_date),
    demand_boost_pct numeric not null check (demand_boost_pct between 0 and 100),
    source text not null default 'demo'
);

create table public.competitor_rates (
    tier_id uuid references public.room_tiers(id),
    stay_date date,
    competitor text,
    rate integer not null check (rate > 0),
    observed_at timestamptz not null default now(),
    primary key (tier_id, stay_date, competitor)
);

create table public.audit_logs (
    id uuid primary key default gen_random_uuid(),
    correlation_id uuid not null,
    created_at timestamptz not null default now(),
    trigger_event text not null,
    tier_id uuid references public.room_tiers(id),
    stay_date date,
    old_rate integer,
    new_rate integer,
    mode text check (mode in ('co_pilot','auto_pilot')),
    driver_summary jsonb not null default '{}'::jsonb,
    prior_action_id uuid references public.audit_logs(id)
);

alter table public.room_tiers enable row level security;
alter table public.daily_prices enable row level security;
alter table public.bookings enable row level security;
alter table public.booking_nights enable row level security;
alter table public.local_events enable row level security;
alter table public.competitor_rates enable row level security;
alter table public.audit_logs enable row level security;

revoke all on public.room_tiers, public.daily_prices, public.bookings,
    public.booking_nights, public.local_events, public.competitor_rates,
    public.audit_logs from anon, authenticated;
revoke update, delete, truncate on public.audit_logs from service_role;

commit;
