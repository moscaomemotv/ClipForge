-- ClipForge: historico de renders por usuario + bucket privado para os videos enviados.

create table if not exists public.renders (
  id            uuid primary key default gen_random_uuid(),
  user_id       uuid not null default auth.uid() references auth.users (id) on delete cascade,
  module        text not null check (module in ('clips', 'captions', 'autoedit')),
  title         text not null,
  source_name   text,
  duration      real,
  score         real,
  local_url     text,            -- endereco do arquivo no motor local (127.0.0.1)
  storage_path  text,            -- caminho no bucket "renders" quando enviado para a nuvem
  details       jsonb not null default '{}'::jsonb,
  created_at    timestamptz not null default now()
);

create index if not exists renders_user_created_idx on public.renders (user_id, created_at desc);

alter table public.renders enable row level security;

create policy "renders_select_own" on public.renders
  for select to authenticated using ((select auth.uid()) = user_id);
create policy "renders_insert_own" on public.renders
  for insert to authenticated with check ((select auth.uid()) = user_id);
create policy "renders_update_own" on public.renders
  for update to authenticated using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "renders_delete_own" on public.renders
  for delete to authenticated using ((select auth.uid()) = user_id);

-- Bucket privado: cada usuario so enxerga a propria pasta (<user_id>/arquivo.mp4)
insert into storage.buckets (id, name, public)
values ('renders', 'renders', false)
on conflict (id) do nothing;

create policy "renders_files_select_own" on storage.objects
  for select to authenticated
  using (bucket_id = 'renders' and (storage.foldername(name))[1] = (select auth.uid())::text);
create policy "renders_files_insert_own" on storage.objects
  for insert to authenticated
  with check (bucket_id = 'renders' and (storage.foldername(name))[1] = (select auth.uid())::text);
create policy "renders_files_update_own" on storage.objects
  for update to authenticated
  using (bucket_id = 'renders' and (storage.foldername(name))[1] = (select auth.uid())::text);
create policy "renders_files_delete_own" on storage.objects
  for delete to authenticated
  using (bucket_id = 'renders' and (storage.foldername(name))[1] = (select auth.uid())::text);
