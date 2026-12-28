-- Questions the documents don't cover, managers' replies, and answers saved for others.

create function private.my_name() returns text
  language sql stable security definer set search_path = ''
  as $$ select full_name from public.profiles where id = (select auth.uid()) $$;
revoke all on function private.my_name() from public;
grant execute on function private.my_name() to authenticated;

-- Managers need to see who is asking.
create policy "managers read all profiles" on profiles
  for select to authenticated using ((select private.my_role()) = 'manager');

-- A question sent to the managers.
create table questions (
  id       uuid primary key default gen_random_uuid(),
  asked_by uuid not null default auth.uid() references profiles (id) on delete cascade,
  text     text not null check (length(text) between 3 and 500),
  asked_at timestamptz not null default now(),
  seen_at  timestamptz  -- when the person first saw the reply
);
create index questions_asked_by on questions (asked_by);

-- The reply to the person who asked. One per question, so two managers cannot both answer.
create table replies (
  question_id uuid primary key references questions (id) on delete cascade,
  text        text not null check (length(text) between 1 and 2000),
  author      uuid references profiles (id) on delete set null,
  author_name text not null,
  replied_at  timestamptz not null default now()
);

-- An answer kept for the next person. It does not say who asked.
create table saved_answers (
  id              uuid primary key default gen_random_uuid(),
  question        text not null check (length(question) between 3 and 500),
  answer          text not null check (length(answer) between 1 and 2000),
  visible_to      text not null check (visible_to in ('everyone', 'managers')),
  author          uuid references profiles (id) on delete set null,
  author_name     text not null,
  updated_on      date not null default current_date,
  embedding       vector(384) not null,
  embedding_model text not null
);

-- The database fills in the author, so nobody can write under another name.
create function private.sign_text() returns trigger
  language plpgsql set search_path = ''
  as $$
begin
  if auth.uid() is not null then
    new.author := auth.uid();
    new.author_name := private.my_name();
    if tg_table_name = 'saved_answers' then new.updated_on := current_date; end if;
  end if;
  return new;
end $$;
create trigger sign_reply before insert on replies for each row execute function private.sign_text();
create trigger sign_saved_answer before insert or update of question, answer, visible_to on saved_answers
  for each row execute function private.sign_text();

alter table questions enable row level security;
alter table replies enable row level security;
alter table saved_answers enable row level security;

-- Only the listed columns can be written. Everything else is filled in by the database.
revoke all on questions, replies, saved_answers from anon, authenticated;
grant select, insert (text), update (seen_at) on questions to authenticated;
grant select, insert (question_id, text) on replies to authenticated;
grant select, delete, insert (question, answer, visible_to, embedding, embedding_model),
  update (question, answer, visible_to, embedding, embedding_model) on saved_answers to authenticated;

create policy "people read their own questions, managers read all" on questions
  for select to authenticated
  using ((asked_by = (select auth.uid()) and (select private.my_role()) is not null)
         or (select private.my_role()) = 'manager');
create policy "people with a role ask for themselves" on questions
  for insert to authenticated
  with check (asked_by = (select auth.uid()) and (select private.my_role()) is not null);
create policy "people mark their own questions as seen" on questions
  for update to authenticated
  using (asked_by = (select auth.uid())) with check (asked_by = (select auth.uid()));

create policy "replies follow their question" on replies
  for select to authenticated
  using (exists (select 1 from questions q where q.id = replies.question_id));
create policy "managers reply" on replies
  for insert to authenticated with check ((select private.my_role()) = 'manager');

create policy "employees read open answers, managers read all" on saved_answers
  for select to authenticated
  using ((visible_to = 'everyone' and (select private.my_role()) = 'employee')
         or (select private.my_role()) = 'manager');
create policy "managers add saved answers" on saved_answers
  for insert to authenticated with check ((select private.my_role()) = 'manager');
create policy "managers change saved answers" on saved_answers
  for update to authenticated
  using ((select private.my_role()) = 'manager') with check ((select private.my_role()) = 'manager');
create policy "managers remove saved answers" on saved_answers
  for delete to authenticated using ((select private.my_role()) = 'manager');
