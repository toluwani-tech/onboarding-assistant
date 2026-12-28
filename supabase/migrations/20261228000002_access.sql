-- Who may read what. PostgreSQL itself enforces these rules, so a mistake in the
-- Python code or the web page cannot show an employee a manager-only document.

-- New tables start closed: Supabase projects may open them to the internet by default.
alter default privileges in schema public revoke all on tables from anon, authenticated;

-- A role lives here, not in the login account, because people can edit parts of their own
-- account. Someone with an account but no row here can read nothing.
create table profiles (
  id        uuid primary key references auth.users (id) on delete cascade,
  full_name text not null,
  role      text not null check (role in ('employee', 'manager'))
);
alter table profiles enable row level security;

-- Signed-in people may only read. Visitors who are not signed in (anon) get nothing.
revoke all on documents, passages, profiles from anon, authenticated;
grant select on documents, passages, profiles to authenticated;

create schema private;  -- not reachable through Supabase's API
revoke all on schema private from public;
grant usage on schema private to authenticated;

-- The signed-in person's role, or null.
create function private.my_role() returns text
  language sql stable security definer set search_path = ''
  as $$ select role from public.profiles where id = (select auth.uid()) $$;
revoke all on function private.my_role() from public;
grant execute on function private.my_role() to authenticated;

create policy "people read their own profile" on profiles
  for select to authenticated
  using (id = (select auth.uid()));

create policy "employees read staff documents, managers read all" on documents
  for select to authenticated
  using (
    (audience = 'staff' and (select private.my_role()) = 'employee')
    or (select private.my_role()) = 'manager'
  );

-- The inner query obeys the rule above, so a passage is visible exactly when its document is.
create policy "passages follow their document" on passages
  for select to authenticated
  using (exists (select 1 from documents d where d.id = passages.document_id));

-- The backend signs in to the database as this role. On its own it can read nothing: it must
-- first act as "authenticated" for one named person. It has no password yet, so on Supabase
-- set one before use.
create role app_backend login noinherit;
grant authenticated to app_backend;
