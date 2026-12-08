-- Muin database. Paste into Supabase: SQL Editor -> New query -> Run.
-- Every table has Row Level Security: a lawyer reads and writes only their own rows,
-- even if the backend has a bug. The backend never uses the service_role key.

-- ---------- users ----------
-- Login (email + password) is Supabase Auth (auth.users). profiles keeps the extra fields.
create table if not exists public.profiles (
    id uuid primary key references auth.users (id) on delete cascade,
    full_name text not null default '',
    created_at timestamptz not null default now()
);

create or replace function public.new_profile() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
    insert into public.profiles (id, full_name)
    values (new.id, coalesce(new.raw_user_meta_data ->> 'full_name', ''));
    return new;
end $$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created after insert on auth.users
    for each row execute function public.new_profile();

-- ---------- cases ----------
create table if not exists public.cases (
    id uuid primary key default gen_random_uuid(),
    owner uuid not null default auth.uid() references auth.users (id) on delete cascade,
    title text not null check (length(title) between 1 and 300),
    parties text[] not null default '{}',   -- names to mask before anything goes to the model
    created_at timestamptz not null default now()
);

-- ---------- documents (uploaded files, OCR text) ----------
create table if not exists public.documents (
    id uuid primary key default gen_random_uuid(),
    case_id uuid not null references public.cases (id) on delete cascade,
    owner uuid not null default auth.uid() references auth.users (id) on delete cascade,
    file_name text not null,
    file_path text not null,                -- path in the case-files bucket: <owner>/<case>/<id>-<name>
    content_type text not null,
    status text not null default 'uploaded' check (status in ('uploaded', 'ocr_done', 'ocr_failed')),
    text text,                              -- OCR text, unsure words inside [[ ]]
    created_at timestamptz not null default now()
);

-- ---------- memory: the chat of each case ----------
create table if not exists public.messages (
    id bigint generated always as identity primary key,
    case_id uuid not null references public.cases (id) on delete cascade,
    owner uuid not null default auth.uid() references auth.users (id) on delete cascade,
    role text not null check (role in ('user', 'assistant')),
    content text not null,
    sources jsonb,                          -- articles given to the model
    "check" jsonb,                          -- rag.verify() result
    created_at timestamptz not null default now()
);
create index if not exists messages_case_idx on public.messages (case_id, id);

-- ---------- deadlines and reminders ----------
create table if not exists public.events (
    id uuid primary key default gen_random_uuid(),
    case_id uuid not null references public.cases (id) on delete cascade,
    owner uuid not null default auth.uid() references auth.users (id) on delete cascade,
    title text not null,
    date date not null,
    approved boolean not null default false,   -- no reminder until the lawyer checks the date
    done boolean not null default false,
    sources jsonb,
    created_at timestamptz not null default now()
);

-- ---------- audit log (append only) ----------
create table if not exists public.audit_log (
    id bigint generated always as identity primary key,
    owner uuid not null default auth.uid() references auth.users (id) on delete cascade,
    case_id uuid references public.cases (id) on delete set null,
    action text not null,
    details text not null default '',       -- never unmasked personal data
    created_at timestamptz not null default now()
);

-- ---------- row level security ----------
alter table public.profiles  enable row level security;
alter table public.cases     enable row level security;
alter table public.documents enable row level security;
alter table public.messages  enable row level security;
alter table public.events    enable row level security;
alter table public.audit_log enable row level security;

drop policy if exists own_profile on public.profiles;
create policy own_profile on public.profiles for all to authenticated
    using (id = auth.uid()) with check (id = auth.uid());

drop policy if exists own_cases on public.cases;
create policy own_cases on public.cases for all to authenticated
    using (owner = auth.uid()) with check (owner = auth.uid());

-- rows that hang off a case: own row, and the case is yours too
do $$
declare t text;
begin
    foreach t in array array['documents', 'messages', 'events'] loop
        execute format('drop policy if exists own_rows on public.%I', t);
        execute format($p$
            create policy own_rows on public.%I for all to authenticated
            using (owner = auth.uid())
            with check (owner = auth.uid() and exists (
                select 1 from public.cases c where c.id = case_id and c.owner = auth.uid()))
        $p$, t);
    end loop;
end $$;

-- the API reaches the tables as "authenticated" (works even if automatic grants are off)
grant usage on schema public to authenticated;
grant select, insert, update, delete on public.profiles, public.cases, public.documents,
      public.messages, public.events to authenticated;
grant select, insert on public.audit_log to authenticated;

-- audit log: insert and read only, no update or delete for anyone through the API
drop policy if exists audit_insert on public.audit_log;
create policy audit_insert on public.audit_log for insert to authenticated
    with check (owner = auth.uid() and (case_id is null or exists (
        select 1 from public.cases c where c.id = case_id and c.owner = auth.uid())));
drop policy if exists audit_read on public.audit_log;
create policy audit_read on public.audit_log for select to authenticated
    using (owner = auth.uid());
revoke update, delete, truncate on public.audit_log from anon, authenticated;

-- messages are memory: keep them as written
revoke update on public.messages from anon, authenticated;

-- nothing for logged-out users
revoke all on public.profiles, public.cases, public.documents, public.messages,
              public.events, public.audit_log from anon;

-- ---------- file storage ----------
-- private bucket, 20 MB per file, only scans and PDFs
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('case-files', 'case-files', false, 20971520,
        array['application/pdf', 'image/png', 'image/jpeg', 'image/tiff'])
on conflict (id) do nothing;

-- files live under <user id>/..., each lawyer reaches only their own folder
drop policy if exists own_files_read on storage.objects;
create policy own_files_read on storage.objects for select to authenticated
    using (bucket_id = 'case-files' and (storage.foldername(name))[1] = auth.uid()::text);
drop policy if exists own_files_write on storage.objects;
create policy own_files_write on storage.objects for insert to authenticated
    with check (bucket_id = 'case-files' and (storage.foldername(name))[1] = auth.uid()::text);
drop policy if exists own_files_delete on storage.objects;
create policy own_files_delete on storage.objects for delete to authenticated
    using (bucket_id = 'case-files' and (storage.foldername(name))[1] = auth.uid()::text);

-- ---------- then: migrations/002_chats.sql (chats saved in the account) ----------
