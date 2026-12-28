-- A bare date was the date in UTC, so shortly after midnight in Finland it showed yesterday.
-- Store the exact time instead: the browser turns it into the reader's own date.
alter table saved_answers
  alter column updated_on drop default,
  alter column updated_on type timestamptz using updated_on::timestamptz,
  alter column updated_on set default now();

create or replace function private.sign_text() returns trigger
  language plpgsql set search_path = ''
  as $$
begin
  if auth.uid() is not null then
    new.author := auth.uid();
    new.author_name := private.my_name();
    if tg_table_name = 'saved_answers' then new.updated_on := now(); end if;
  end if;
  return new;
end $$;
