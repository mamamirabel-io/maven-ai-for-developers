create table public.word_pairs (
  id uuid default gen_random_uuid() primary key,
  user_id uuid references auth.users(id) on delete cascade not null,
  source_word text not null,
  translated_word text not null,
  context_sentence text,
  created_at timestamp with time zone default timezone('utc'::text, now()) not null,
  unique(user_id, source_word, translated_word)
);

create index idx_word_pairs_user_created_at on public.word_pairs(user_id, created_at desc);

alter table public.word_pairs enable row level security;

create policy "Users can view their own word pairs"
  on public.word_pairs
  for select
  using (auth.uid() = user_id);

create policy "Users can insert their own word pairs"
  on public.word_pairs
  for insert
  with check (auth.uid() = user_id);

create policy "Users can update their own word pairs"
  on public.word_pairs
  for update
  using (auth.uid() = user_id);

create policy "Users can delete their own word pairs"
  on public.word_pairs
  for delete
  using (auth.uid() = user_id);