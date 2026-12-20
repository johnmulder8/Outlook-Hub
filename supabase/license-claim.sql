begin;
create or replace function public.ohub_license_claim(p_order uuid,p_claim_hash text)
returns jsonb language sql security invoker set search_path='' as $$
 select coalesce((select jsonb_build_object('id',o.id,'claim_hash',o.claim_hash,'license_key_hash',l.license_key_hash,'plan',s.plan_id,'expires_at',s.expires_at)
 from public.orders o join public.subscriptions s on s.order_id=o.id join public.licenses l on l.subscription_id=s.id
 where o.id=p_order and o.claim_hash=p_claim_hash and p_claim_hash ~ '^[a-f0-9]{64}$' and o.status='paid' and s.status='active' and s.starts_at<=now() and (s.expires_at is null or s.expires_at>now()) and l.status='active'),'{}'::jsonb);
$$;
revoke all on function public.ohub_license_claim(uuid,text) from public,anon,authenticated;
grant execute on function public.ohub_license_claim(uuid,text) to service_role;
commit;
