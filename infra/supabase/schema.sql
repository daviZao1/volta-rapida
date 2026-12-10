-- Volta Rápida · banco de produção (Supabase / Postgres)
-- Rodar uma vez no SQL Editor do Supabase. A regra de liberar/travar análises fica AQUI,
-- não no app: o app só pede "posso analisar este arquivo?" (consume_analysis).

create table if not exists public.entitlements (
  user_id     uuid primary key references auth.users(id) on delete cascade,
  plan        text not null default 'teste',          -- teste | pacote | semanal | mensal | anual
  credits     int  not null default 2,                -- análises avulsas restantes (2 grátis)
  expires_at  timestamptz,                            -- plano por tempo: ilimitado até aqui
  used        int  not null default 0,
  updated_at  timestamptz not null default now()
);

create table if not exists public.analyses (
  id          bigserial primary key,
  user_id     uuid not null references auth.users(id) on delete cascade,
  file_hash   text not null,
  label       text,
  created_at  timestamptz not null default now(),
  unique (user_id, file_hash)
);

create table if not exists public.purchases (
  id           bigserial primary key,
  user_id      uuid not null references auth.users(id) on delete cascade,
  provider     text not null,                         -- apple | google | revenuecat | stripe | mercadopago
  provider_ref text not null unique,                  -- id da transação: evita liberar duas vezes
  plan         text not null,
  amount_cents int,
  currency     text default 'BRL',
  raw          jsonb,
  created_at   timestamptz not null default now()
);

create table if not exists public.devices (
  user_id    uuid not null references auth.users(id) on delete cascade,
  device_id  text not null,
  last_seen  timestamptz not null default now(),
  primary key (user_id, device_id)
);

-- conta nova -> 2 análises grátis (default da coluna credits)
create or replace function public.on_new_user() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  insert into public.entitlements (user_id) values (new.id) on conflict do nothing;
  return new;
end $$;
drop trigger if exists trg_new_user on auth.users;
create trigger trg_new_user after insert on auth.users for each row execute function public.on_new_user();

-- leitura do próprio plano
create or replace function public.my_access() returns json
language sql security definer set search_path = public stable as $$
  select row_to_json(e) from public.entitlements e where e.user_id = auth.uid();
$$;

-- posso analisar este arquivo? (desconta uma análise se for arquivo novo)
create or replace function public.consume_analysis(p_hash text, p_label text default null) returns json
language plpgsql security definer set search_path = public as $$
declare e public.entitlements; uid uuid := auth.uid();
begin
  if uid is null then return json_build_object('ok', false, 'reason', 'sem_conta'); end if;
  if exists (select 1 from public.analyses where user_id = uid and file_hash = p_hash) then
    return json_build_object('ok', true, 'free', true);
  end if;
  select * into e from public.entitlements where user_id = uid for update;
  if e.expires_at is not null and e.expires_at > now() then
    null;                                            -- plano por tempo: ilimitado
  elsif e.credits > 0 then
    update public.entitlements set credits = credits - 1 where user_id = uid;
  else
    return json_build_object('ok', false, 'reason', 'sem_creditos');
  end if;
  update public.entitlements set used = used + 1, updated_at = now() where user_id = uid;
  insert into public.analyses (user_id, file_hash, label) values (uid, p_hash, p_label);
  return json_build_object('ok', true, 'free', false);
end $$;

-- libera um plano (só o servidor chama, com a service_role key, a partir do webhook de pagamento)
create or replace function public.grant_plan(p_user uuid, p_plan text, p_provider text, p_ref text,
                                             p_amount int default null, p_raw jsonb default null) returns void
language plpgsql security definer set search_path = public as $$
declare days int; add_credits int;
begin
  insert into public.purchases (user_id, provider, provider_ref, plan, amount_cents, raw)
  values (p_user, p_provider, p_ref, p_plan, p_amount, p_raw);      -- unique(provider_ref): não libera 2x
  days := case p_plan when 'semanal' then 7 when 'mensal' then 30 when 'anual' then 365 else 0 end;
  add_credits := case p_plan when 'pacote5' then 5 when 'pacote10' then 10 when 'pacote15' then 15 else 0 end;
  if days > 0 then
    update public.entitlements set plan = p_plan,
      expires_at = greatest(coalesce(expires_at, now()), now()) + make_interval(days => days), updated_at = now()
    where user_id = p_user;
  else
    update public.entitlements set credits = credits + add_credits,
      plan = case when expires_at > now() then plan else 'pacote' end, updated_at = now()
    where user_id = p_user;
  end if;
end $$;
revoke execute on function public.grant_plan from anon, authenticated;

-- exigência da Apple: apagar a conta de dentro do app
create or replace function public.delete_my_account() returns void
language plpgsql security definer set search_path = public, auth as $$
begin
  delete from auth.users where id = auth.uid();       -- cascade apaga o resto
end $$;

-- segurança por linha: cada um só lê o que é seu; ninguém altera direitos direto
alter table public.entitlements enable row level security;
alter table public.analyses     enable row level security;
alter table public.purchases    enable row level security;
alter table public.devices      enable row level security;
create policy "ler meu plano"     on public.entitlements for select using (user_id = auth.uid());
create policy "ler minhas análises" on public.analyses   for select using (user_id = auth.uid());
create policy "ler minhas compras" on public.purchases   for select using (user_id = auth.uid());
create policy "meus aparelhos"    on public.devices      for all    using (user_id = auth.uid()) with check (user_id = auth.uid());
