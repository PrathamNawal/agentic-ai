-- Content Studio creates these tables itself on first start (SQLAlchemy create_all)
-- and turns on row level security. You only need this file to create them by hand
-- in the Supabase SQL editor. RLS with no policies keeps the tables private to the
-- app's own database connection; the public Data API cannot read them.
create table if not exists cs_runs (id varchar(32) primary key, topic text not null, angle text default '', domain varchar(32) default 'civic',
  source_urls json, state varchar(32) not null, harness_version varchar(32) default '', sources json, brief json, draft json, edited json,
  guardrails json, acks json, decision json, rework json, rework_count integer default 0, cost_usd double precision default 0,
  seconds double precision default 0, trace_id varchar(64) default '', ready_at timestamptz, mock boolean default false, error text default '',
  created_at timestamptz default now(), updated_at timestamptz default now());
create table if not exists cs_spans (id varchar(32) primary key, run_id varchar(32), agent varchar(32), model varchar(64) default '',
  started_at timestamptz default now(), seconds double precision default 0, tokens_in integer default 0, tokens_out integer default 0,
  cost_usd double precision default 0, harness_files json, summary text default '', guardrails json);
create index if not exists ix_cs_spans_run_id on cs_spans (run_id);
create table if not exists cs_failures (id varchar(32) primary key, kind varchar(32), run_id varchar(32) default '', story_id varchar(64) default '',
  title text, domain varchar(32) default 'civic', agent varchar(32) default '', evidence text, status varchar(32) default 'new',
  created_at timestamptz default now());
create table if not exists cs_proposals (id varchar(32) primary key, failure_id varchar(32), base_version varchar(32) default '', candidates json,
  composition json, diffs json, output_a text default '', output_b text default '', b_is_proposed boolean default true,
  improver_pick varchar(1) default '', improver_why text default '', owner_pick varchar(1) default '', metrics json, ledger json,
  status varchar(32) default 'ready', pr_url text default '', created_at timestamptz default now());
create index if not exists ix_cs_proposals_failure_id on cs_proposals (failure_id);
create table if not exists cs_harness_files (id varchar(32) primary key, path varchar(200), content text, source varchar(32), note text default '',
  active boolean default true, created_at timestamptz default now());
create index if not exists ix_cs_harness_files_path on cs_harness_files (path);
create table if not exists cs_lessons (id varchar(32) primary key, domain varchar(32), text text, source text default '', retired boolean default false,
  created_at timestamptz default now());
create index if not exists ix_cs_lessons_domain on cs_lessons (domain);
create table if not exists cs_eval_runs (id varchar(32) primary key, harness_version varchar(32), results json, summary json, mock boolean default false,
  created_at timestamptz default now());
create index if not exists ix_cs_eval_runs_harness_version on cs_eval_runs (harness_version);

alter table cs_runs enable row level security;
alter table cs_spans enable row level security;
alter table cs_failures enable row level security;
alter table cs_proposals enable row level security;
alter table cs_harness_files enable row level security;
alter table cs_lessons enable row level security;
alter table cs_eval_runs enable row level security;
