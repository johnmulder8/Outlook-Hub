-- Run in Supabase SQL editor. Service-role only; no public execution.
begin;
create or replace function public.ohub_settle_order(p_order uuid,p_token text,p_payment text,p_amount integer,p_license_hash text)
returns uuid language plpgsql security invoker set search_path = '' as $$
declare o public.orders%rowtype; p public.plans%rowtype; sid uuid; lid uuid; ts timestamptz := now();
begin
 select * into strict o from public.orders where id=p_order for update;
 if o.provider <> 'paymento' or o.provider_order_id is distinct from p_token or o.amount_cents <> p_amount or p_amount <= 0 or o.currency <> 'USD' or p_payment is null or length(p_payment)=0 then raise exception 'payment mismatch'; end if;
 if o.status='paid' then
  select l.id into strict lid from public.licenses l join public.subscriptions s on s.id=l.subscription_id where s.order_id=o.id;
  return lid;
 end if;
 if o.status <> 'pending' or p_license_hash is null or p_license_hash !~ '^[a-f0-9]{64}$' then raise exception 'invalid settlement'; end if;
 select * into strict p from public.plans where id=o.plan_id;
 if p.id='free' or (p.duration_months is null and p.id<>'lifetime') then raise exception 'invalid plan'; end if;
 insert into public.payments(order_id,provider,provider_payment_id,confirmed_amount_cents,status,confirmed_at) values(o.id,'paymento',p_payment,p_amount,'confirmed',ts);
 insert into public.subscriptions(customer_id,plan_id,order_id,starts_at,expires_at,status) values(o.customer_id,o.plan_id,o.id,ts,case when p.duration_months is null then null else ts+make_interval(months=>p.duration_months) end,'active') returning id into sid;
 insert into public.licenses(subscription_id,license_key_hash,max_devices,status) values(sid,p_license_hash,1,'active') returning id into lid;
 update public.orders set status='paid',paid_at=ts where id=o.id;
 return lid;
end $$;
revoke all on function public.ohub_settle_order(uuid,text,text,integer,text) from public,anon,authenticated;
grant execute on function public.ohub_settle_order(uuid,text,text,integer,text) to service_role;
create or replace function public.ohub_activate_license(p_hash text,p_device text,p_version text)
returns jsonb language plpgsql security invoker set search_path = '' as $$
declare l public.licenses%rowtype; s public.subscriptions%rowtype; n integer;
begin
 if p_hash is null or p_device is null or p_hash !~ '^[a-f0-9]{64}$' or p_device !~ '^[a-f0-9]{64}$' then return jsonb_build_object('active',false); end if;
 select * into l from public.licenses where license_key_hash=p_hash for update;
 if not found or l.status<>'active' then return jsonb_build_object('active',false); end if;
 select * into strict s from public.subscriptions where id=l.subscription_id;
 if s.status<>'active' or s.starts_at>now() or (s.expires_at is not null and s.expires_at<=now()) then return jsonb_build_object('active',false); end if;
 if exists(select 1 from public.activations where license_id=l.id and device_id_hash=p_device and revoked_at is not null) then return jsonb_build_object('active',false); end if;
 if not exists(select 1 from public.activations where license_id=l.id and device_id_hash=p_device) then
 select count(*) into n from public.activations where license_id=l.id and revoked_at is null;
 if n>=l.max_devices then return jsonb_build_object('active',false); end if;
 end if;
 insert into public.activations(license_id,device_id_hash,app_version) values(l.id,p_device,left(p_version,32)) on conflict(license_id,device_id_hash) do update set last_seen_at=now(),app_version=excluded.app_version;
 return jsonb_build_object('active',true,'plan',s.plan_id,'expires_at',s.expires_at);
end $$;
revoke all on function public.ohub_activate_license(text,text,text) from public,anon,authenticated;
grant execute on function public.ohub_activate_license(text,text,text) to service_role;
commit;
