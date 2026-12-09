-- Bastet schema (server module, Postgres dialect).
-- Device-local module uses the same logical schema in SQLite (state/).
-- Rules: uuid PK, owner column, explicit FK on delete, timestamptz UTC,
-- money as integer minor units + currency, status check constraints.

create extension if not exists pgcrypto;

create table users (
  id uuid primary key default gen_random_uuid(),
  display_name text not null,
  lang text not null default 'ru',
  timezone text not null default 'Europe/Moscow',
  currency text not null default 'USD',
  master_secret_ref text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table devices (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id) on delete cascade,
  platform text not null check (platform in ('windows','linux','android','web','server')),
  name text not null,
  profile text not null default 'pc'
    check (profile in ('compact','pc','offline','server24')),
  sync_mode text not null default 'server'
    check (sync_mode in ('server','github','lan','local')),
  last_seen_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index on devices (user_id, last_seen_at);

create table characters (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references users(id) on delete cascade,
  name text not null,
  voice_id text not null,
  speed real not null default 1.0 check (speed > 0),
  style_id text,
  avatar_refs jsonb not null default '{}',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index on characters (user_id);

create table memory_notes (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id) on delete cascade,
  text text not null,
  kind text not null default 'fact'
    check (kind in ('fact','preference','context')),
  source text not null default 'voice'
    check (source in ('voice','chat','manual')),
  supersedes_id uuid references memory_notes(id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index on memory_notes (user_id, created_at desc);
create index on memory_notes (supersedes_id);

create table events (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id) on delete cascade,
  title text not null,
  start_at timestamptz not null,
  end_at timestamptz,
  date_only date,
  reminder_min int not null default 15 check (reminder_min >= 0),
  source text not null default 'manual'
    check (source in ('manual','voice','google','yandex','other')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint events_span check (
    (date_only is not null and end_at is null)
    or (date_only is null and (end_at is null or end_at > start_at))
  )
);
create index on events (user_id, start_at);

create table money_records (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id) on delete cascade,
  kind text not null check (kind in ('income','expense','plan')),
  amount_minor bigint not null check (amount_minor >= 0),
  currency text not null default 'USD',
  category text not null default 'other',
  note text,
  occurred_on date not null default current_date,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index on money_records (user_id, occurred_on desc);
create index on money_records (user_id, kind, category);

create table reminders (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id) on delete cascade,
  fire_at timestamptz not null,
  text text not null,
  repeat_rule text,
  fired_at timestamptz,
  status text not null default 'scheduled'
    check (status in ('scheduled','fired','snoozed','done')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index on reminders (user_id, fire_at);
create index on reminders (status, fire_at);

create table tasks (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id) on delete cascade,
  title text not null,
  plan_steps jsonb not null default '[]',
  status text not null default 'queued'
    check (status in ('queued','running','waiting','done','failed')),
  current_step int not null default 0,
  confirmations jsonb not null default '[]',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index on tasks (user_id, status, created_at desc);

create table task_journal (
  id uuid primary key default gen_random_uuid(),
  task_id uuid not null references tasks(id) on delete cascade,
  step int not null default 0,
  message text not null,
  created_at timestamptz not null default now()
);
create index on task_journal (task_id, created_at);

create table contacts (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id) on delete cascade,
  name text not null,
  relation text,
  channels jsonb not null default '{}',
  invite_status text not null default 'pending'
    check (invite_status in ('pending','invited','connected')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index on contacts (user_id);

create table invites (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id) on delete cascade,
  target text not null check (target in ('device','contact')),
  code text not null unique,
  expires_at timestamptz not null,
  created_at timestamptz not null default now()
);
create index on invites (user_id, expires_at);

create table client_deals (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id) on delete cascade,
  name text not null,
  agreements text,
  next_step text,
  amount_minor bigint,
  who_owes text,
  status text not null default 'open'
    check (status in ('open','won','lost','paused')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index on client_deals (user_id, status);

create table plugin_skills (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references users(id) on delete cascade,
  name text not null,
  description text,
  permissions jsonb not null default '{}',
  enabled boolean not null default true,
  kind text not null default 'skill' check (kind in ('skill','plugin','mcp')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index on plugin_skills (user_id, enabled);

create table doc_scans (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id) on delete cascade,
  image_ref text not null,
  extracted_fields jsonb not null default '{}',
  confirmed boolean not null default false,
  linked_money_id uuid references money_records(id) on delete set null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index on doc_scans (user_id, created_at desc);

create table route_requests (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id) on delete cascade,
  destination text not null,
  mode text not null default 'walk'
    check (mode in ('walk','transit','car','bike')),
  opened_map_url text,
  created_at timestamptz not null default now()
);
create index on route_requests (user_id, created_at desc);

create table vault_items (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id) on delete cascade,
  label text not null,
  ciphertext text not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index on vault_items (user_id);

create table mail_accounts (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id) on delete cascade,
  provider text not null,
  address text not null,
  connected boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index on mail_accounts (user_id);

create table smart_devices (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id) on delete cascade,
  name text not null,
  type text not null,
  state jsonb not null default '{}',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index on smart_devices (user_id, name);

create table sync_log (
  id uuid primary key default gen_random_uuid(),
  device_id uuid references devices(id) on delete set null,
  user_id uuid references users(id) on delete cascade,
  transport text not null check (transport in ('server','github','lan','local')),
  direction text not null check (direction in ('push','pull','conflict')),
  payload_ref text,
  created_at timestamptz not null default now()
);
create index on sync_log (user_id, created_at desc);
create index on sync_log (device_id, created_at desc);


