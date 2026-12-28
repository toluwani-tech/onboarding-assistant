-- The restaurant's documents, and the passages the app searches.

create extension if not exists vector;

create table documents (
  id         text primary key,
  title      text not null,
  audience   text not null check (audience in ('staff', 'managers')),
  updated_on date not null,
  body       text not null
);

-- One row per section of a document. "embedding" is the passage's meaning as 384 numbers.
create table passages (
  id              bigint generated always as identity primary key,
  document_id     text not null references documents (id) on delete cascade,
  section         text not null,
  content         text not null,
  embedding       vector(384) not null,
  embedding_model text not null
);

create index passages_document_id on passages (document_id);
-- There is no vector index on purpose: comparing against a few dozen passages is
-- already fast and always exact. Add one (HNSW) when there are many thousands.

-- Supabase makes tables reachable from the internet through its API. With row level
-- security on and no rules yet, ordinary users can read nothing. Step 3 adds the rules.
alter table documents enable row level security;
alter table passages enable row level security;
