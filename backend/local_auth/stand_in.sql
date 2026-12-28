-- LOCAL ONLY. The parts of Supabase that our tables rely on. Never run this on Supabase.
create role anon nologin;
create role authenticated nologin;
create role service_role nologin bypassrls;

-- Like many Supabase projects, open new tables to everyone, so that our tests
-- notice if a migration forgets to close them.
grant usage on schema public to anon, authenticated, service_role;
alter default privileges in schema public grant all on tables to anon, authenticated, service_role;

create schema auth;
grant usage on schema auth to anon, authenticated, service_role;

create table auth.users (
  id                 uuid primary key default gen_random_uuid(),
  email              text not null unique,
  encrypted_password text not null
);

-- The id of the person this transaction is acting for.
create function auth.uid() returns uuid language sql stable
  as $$ select (nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'sub')::uuid $$;
