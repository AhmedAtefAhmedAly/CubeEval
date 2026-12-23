-- The CubeEval database on Supabase. Run this once in the project's SQL Editor.
--
-- The website reads with the publishable key, which can only do what the
-- policies below allow. The benchmark writes with the secret key, which
-- skips the policies. Running this file again changes nothing.

-- Every model the benchmark knows, as listed in models.toml.
create table if not exists models (
    name       text primary key,
    label      text not null,
    size       real,                        -- billions of parameters, when published
    open       boolean not null default false,
    price_in   real,                        -- US dollars per million tokens
    price_out  real,
    logo       text                         -- the maker's logo, an icon name from the lobe-icons set
);
alter table models add column if not exists logo text;

-- One row for each cube a model played.
create table if not exists model_runs (
    id             text primary key,        -- the run file's path under runs/, without .json
    model          text not null references models (name),
    rules_version  integer not null,
    ladder         text not null,           -- which climb of the ladder this cube belongs to
    cube           integer not null,        -- its place in that climb, from 1
    level          integer not null,        -- turns in the scramble
    started        timestamptz not null,
    solved         boolean not null,
    submitted      boolean not null,
    moves          integer not null,
    looks          integer not null,
    seconds        real not null,
    tokens_in      bigint,
    tokens_out     bigint,
    record         jsonb not null           -- the whole run file, for the replay
);
create index if not exists model_runs_by_model on model_runs (model, ladder, cube);

-- One row for each cube a person played. Only the owner of the project can read these.
create table if not exists human_runs (
    id         uuid primary key default gen_random_uuid(),
    played     timestamptz not null default now(),
    level      integer not null check (level in (1, 3, 6, 10, 20)),
    cube       integer not null check (cube between 0 and 9),   -- which of the level's ten cubes
    solved     boolean not null,
    submitted  boolean not null,
    moves      integer not null check (moves between 0 and 100000),
    seconds    real not null check (seconds >= 0),
    record     jsonb not null check (pg_column_size(record) < 500000)   -- every call the person made
);

alter table models enable row level security;
alter table model_runs enable row level security;
alter table human_runs enable row level security;

-- Anyone may read the models and their runs. Nobody but the benchmark may change them.
drop policy if exists "anyone reads models" on models;
create policy "anyone reads models" on models for select to anon, authenticated using (true);
drop policy if exists "anyone reads model runs" on model_runs;
create policy "anyone reads model runs" on model_runs for select to anon, authenticated using (true);

-- Anyone may add their own attempt. Nobody on the website may read, change or remove one.
drop policy if exists "anyone adds a human run" on human_runs;
create policy "anyone adds a human run" on human_runs for insert to anon, authenticated with check (true);

-- The benchmark, holding the secret key, may do anything to all three tables.
grant all on models, model_runs, human_runs to service_role;

grant select on models, model_runs to anon, authenticated;
revoke all on human_runs from anon, authenticated;
grant insert on human_runs to anon, authenticated;

-- What the website shows about people: the average of everyone, by level, and nothing else.
create or replace view human_levels as
select level,
       count(*)                                  as attempts,
       count(*) filter (where solved)            as solved,
       avg(moves) filter (where solved)          as moves_when_solved,
       avg(seconds) filter (where solved)        as seconds_when_solved
from human_runs
group by level;
grant select on human_levels to anon, authenticated;
