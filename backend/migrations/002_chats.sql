-- 002: chats saved in the account (the web app's chats, inside a case or on their own).
-- Paste into Supabase: SQL Editor -> New query -> Run. Safe to run more than once.

-- the case number the web app shows under the case name
alter table public.cases add column if not exists number text not null default '';
alter table public.cases drop constraint if exists cases_number_len;
alter table public.cases add constraint cases_number_len check (length(number) <= 100);

-- ---------- chats ----------
create table if not exists public.chats (
    id uuid primary key default gen_random_uuid(),
    owner uuid not null default auth.uid() references auth.users (id) on delete cascade,
    case_id uuid references public.cases (id) on delete cascade,   -- null: a chat outside any case
    title text not null default '' check (length(title) <= 300),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);
create index if not exists chats_owner_idx on public.chats (owner, updated_at desc);

-- messages belong to a chat (web app) or to a case (/cases/{id}/ask)
alter table public.messages alter column case_id drop not null;
alter table public.messages add column if not exists chat_id uuid references public.chats (id) on delete cascade;
alter table public.messages add column if not exists meta jsonb;   -- tool, warnings, search queries, file names
create index if not exists messages_chat_idx on public.messages (chat_id, id);

-- ---------- row level security ----------
alter table public.chats enable row level security;

drop policy if exists own_chats on public.chats;
create policy own_chats on public.chats for all to authenticated
    using (owner = auth.uid())
    with check (owner = auth.uid() and (case_id is null or exists (
        select 1 from public.cases c where c.id = case_id and c.owner = auth.uid())));

-- a message: your own, in your own case and/or your own chat, and it belongs somewhere
drop policy if exists own_rows on public.messages;
create policy own_rows on public.messages for all to authenticated
    using (owner = auth.uid())
    with check (owner = auth.uid()
        and (case_id is not null or chat_id is not null)
        and (case_id is null or exists (select 1 from public.cases c where c.id = case_id and c.owner = auth.uid()))
        and (chat_id is null or exists (select 1 from public.chats h where h.id = chat_id and h.owner = auth.uid())));

grant select, insert, update, delete on public.chats to authenticated;
revoke all on public.chats from anon;
