-- Each question to the AI can cost money, so count them and stop at a daily limit.
create table daily_questions (
  day    date not null,
  person uuid not null references profiles (id) on delete cascade,
  asked  integer not null default 1,
  primary key (day, person)
);
alter table daily_questions enable row level security;
revoke all on daily_questions from anon, authenticated;  -- only the function below can use it

-- True, and counted, if this person may ask one more question today.
create function private.take_question(per_person integer, everyone integer) returns boolean
  language plpgsql security definer set search_path = ''
  as $$
declare
  today date := (now() at time zone 'utc')::date;
begin
  if private.my_role() is null then return false; end if;
  perform pg_advisory_xact_lock(20261228);  -- one at a time, so two requests cannot both take the last place
  if (select coalesce(sum(asked), 0) from public.daily_questions where day = today) >= everyone
     or (select coalesce(sum(asked), 0) from public.daily_questions
          where day = today and person = auth.uid()) >= per_person then
    return false;
  end if;
  insert into public.daily_questions (day, person) values (today, auth.uid())
    on conflict (day, person) do update set asked = public.daily_questions.asked + 1;
  return true;
end $$;
revoke all on function private.take_question(integer, integer) from public;
grant execute on function private.take_question(integer, integer) to authenticated;
