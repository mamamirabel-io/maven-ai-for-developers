alter table public.chat_messages
  add column if not exists response_type text,
  add column if not exists vocabulary jsonb;

update public.chat_messages
set response_type = coalesce(response_type, 'text')
where role = 'assistant';

alter table public.chat_messages
  alter column response_type set default 'text';

alter table public.chat_messages
  add constraint chat_messages_response_type_check
  check (
    response_type is null
    or response_type in ('text', 'vocabulary_card', 'save_confirmation')
  );