-- Optional persistence for real weather snapshots. No synthetic telemetry table is created.
create table if not exists public.weather_snapshots (
  id bigint generated always as identity primary key,
  site_name text not null,
  observed_at timestamptz,
  retrieved_at timestamptz not null,
  payload jsonb not null,
  created_at timestamptz not null default now()
);
create index if not exists weather_snapshots_site_created_idx
  on public.weather_snapshots (site_name, created_at desc);

-- The API uses a server-side Supabase service-role key, so keep RLS enabled
-- and do not expose service-role credentials in frontend environment variables.
alter table public.weather_snapshots enable row level security;


-- Actual generation is imported from a source-backed CSV. It is not fabricated telemetry.
create table if not exists public.actual_generation_records (
  id bigint generated always as identity primary key,
  site_name text not null,
  generation_date date not null,
  generation_mwh numeric not null check (generation_mwh >= 0),
  original_value numeric,
  original_unit text,
  source_name text not null,
  source_url text,
  created_at timestamptz not null default now(),
  unique (site_name, generation_date, source_name)
);
create index if not exists actual_generation_site_date_idx
  on public.actual_generation_records (site_name, generation_date desc);
alter table public.actual_generation_records enable row level security;
