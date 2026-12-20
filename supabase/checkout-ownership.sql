-- Stage 2: order ownership and server-priced checkout. Apply before wiring checkout.
begin;
alter table public.orders add column if not exists claim_hash text;
alter table public.orders add column if not exists checkout_started_at timestamptz;
create unique index if not exists orders_claim_hash_unique on public.orders(claim_hash) where claim_hash is not null;
create or replace function public.ohub_create_order(p_email text,p_plan text,p_claim_hash text)
returns jsonb language plpgsql security invoker set search_path='' as $$
declare c uuid; o public.orders%rowtype; p public.plans%rowtype;
begin
 if p_email is null or length(p_email)>254 or p_email !~ '^[^[:space:]@]+@[^[:space:]@]+[.][^[:space:]@]+$' or p_claim_hash is null or p_claim_hash !~ '^[a-f0-9]{64}$' then raise exception 'invalid input'; end if;
 select * into strict p from public.plans where id=p_plan and active and price_cents>0 and currency='USD';
 insert into public.customers(email) values(lower(trim(p_email))) on conflict(email) do update set email=excluded.email returning id into c;
 insert into public.orders(customer_id,plan_id,amount_cents,currency,provider,claim_hash,checkout_started_at) values(c,p.id,p.price_cents,p.currency,'paymento',p_claim_hash,now()) returning * into o;
 return jsonb_build_object('id',o.id,'amount_cents',o.amount_cents,'currency',o.currency);
end $$;
revoke all on function public.ohub_create_order(text,text,text) from public,anon,authenticated;
grant execute on function public.ohub_create_order(text,text,text) to service_role;
create or replace function public.ohub_bind_invoice(p_order uuid,p_claim_hash text,p_token text)
returns boolean language plpgsql security invoker set search_path='' as $$
begin
 if p_token is null or length(p_token) not between 16 and 256 then return false; end if;
 update public.orders set provider_order_id=p_token where id=p_order and claim_hash=p_claim_hash and status='pending' and provider_order_id is null;
 return found;
end $$;
revoke all on function public.ohub_bind_invoice(uuid,text,text) from public,anon,authenticated;
grant execute on function public.ohub_bind_invoice(uuid,text,text) to service_role;
create or replace function public.ohub_claim_status(p_order uuid,p_claim_hash text)
returns jsonb language sql security invoker set search_path='' as $$
 select coalesce((select jsonb_build_object('status',o.status,'plan',o.plan_id,'license_exists',exists(select 1 from public.subscriptions s join public.licenses l on l.subscription_id=s.id where s.order_id=o.id and l.status='active')) from public.orders o where o.id=p_order and o.claim_hash=p_claim_hash and p_claim_hash ~ '^[a-f0-9]{64}$'),'{"status":"not_found"}'::jsonb);
$$;
revoke all on function public.ohub_claim_status(uuid,text) from public,anon,authenticated;
grant execute on function public.ohub_claim_status(uuid,text) to service_role;
commit;
