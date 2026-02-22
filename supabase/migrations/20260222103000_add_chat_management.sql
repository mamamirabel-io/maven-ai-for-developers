create table public.chats (
  id uuid default gen_random_uuid() primary key,
  user_id uuid references auth.users(id) on delete cascade not null,
  title text not null default 'New chat',
  created_at timestamp with time zone default timezone('utc'::text, now()) not null,
  updated_at timestamp with time zone default timezone('utc'::text, now()) not null
);

create index idx_chats_user_updated_at on public.chats(user_id, updated_at desc);

alter table public.chats enable row level security;

create policy "Users can view their own chats"
  on public.chats
  for select
  using (auth.uid() = user_id);

create policy "Users can create their own chats"
  on public.chats
  for insert
  with check (auth.uid() = user_id);

create policy "Users can update their own chats"
  on public.chats
  for update
  using (auth.uid() = user_id);

create policy "Users can delete their own chats"
  on public.chats
  for delete
  using (auth.uid() = user_id);

create or replace function public.update_chats_timestamp()
returns trigger as $$
begin
  new.updated_at = timezone('utc'::text, now());
  return new;
end;
$$ language plpgsql;

create trigger update_chats_timestamp
  before update on public.chats
  for each row execute procedure public.update_chats_timestamp();

create table public.chat_messages (
  id uuid default gen_random_uuid() primary key,
  chat_id uuid references public.chats(id) on delete cascade not null,
  user_id uuid references auth.users(id) on delete cascade not null,
  role text not null check (role in ('user', 'assistant')),
  content text not null,
  created_at timestamp with time zone default timezone('utc'::text, now()) not null
);

create index idx_chat_messages_chat_created_at on public.chat_messages(chat_id, created_at);
create index idx_chat_messages_user_created_at on public.chat_messages(user_id, created_at);

alter table public.chat_messages enable row level security;

create policy "Users can view their own chat messages"
  on public.chat_messages
  for select
  using (auth.uid() = user_id);

create policy "Users can create their own chat messages"
  on public.chat_messages
  for insert
  with check (
    auth.uid() = user_id
    and exists (
      select 1
      from public.chats c
      where c.id = chat_id
      and c.user_id = auth.uid()
    )
  );

create policy "Users can delete their own chat messages"
  on public.chat_messages
  for delete
  using (auth.uid() = user_id);

create or replace function public.touch_chat_on_message_insert()
returns trigger as $$
begin
  update public.chats
  set updated_at = timezone('utc'::text, now())
  where id = new.chat_id;

  return new;
end;
$$ language plpgsql;

create trigger touch_chat_on_message_insert
  after insert on public.chat_messages
  for each row execute procedure public.touch_chat_on_message_insert();