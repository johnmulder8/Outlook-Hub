-- Synthetic transactional integration test. Run as SQL editor administrator.
-- All fixture writes are rolled back, including on failure.
begin;
do $$
declare c uuid; o uuid; lid uuid; lid2 uuid; r jsonb; h text:=replace(gen_random_uuid()::text,'-','')||replace(gen_random_uuid()::text,'-',''); d text:=repeat('b',64); token text:=gen_random_uuid()::text; pay text:=gen_random_uuid()::text;
begin
 -- Random fixture identifiers avoid touching customer records.
 insert into public.customers(email) values('test-'||gen_random_uuid()::text||'@example.invalid') returning id into c;
 insert into public.orders(customer_id,plan_id,amount_cents,currency,provider,provider_order_id,status) values(c,'pro_monthly',499,'USD','paymento',token,'pending') returning id into o;
 begin
  perform public.ohub_settle_order(o,token,pay,498,h);
  raise exception 'wrong amount accepted' using errcode='P0002';
 exception when raise_exception then
  if sqlerrm <> 'payment mismatch' then raise; end if;
 end;
 lid:=public.ohub_settle_order(o,token,pay,499,h);
 lid2:=public.ohub_settle_order(o,token,pay,499,h);
 if lid is null or lid is distinct from lid2 then raise exception 'settlement idempotency failed'; end if;
 if (select count(*) from public.payments where order_id=o)<>1 then raise exception 'duplicate payment'; end if;
 if (select count(*) from public.subscriptions where order_id=o)<>1 then raise exception 'duplicate subscription'; end if;
 r:=public.ohub_activate_license(h,d,'synthetic-test');
 if r->>'active' is distinct from 'true' or r->>'plan' is distinct from 'pro_monthly' then raise exception 'activation failed'; end if;
 r:=public.ohub_activate_license(h,repeat('c',64),'synthetic-test');
 if r->>'active' is distinct from 'false' then raise exception 'device limit failed'; end if;
 update public.licenses set status='revoked' where id=lid;
 r:=public.ohub_activate_license(h,d,'synthetic-test');
 if r->>'active' is distinct from 'false' then raise exception 'revocation failed'; end if;
end $$;
select 'PASS: amount validation, settlement, duplicate protection, activation, device limit, revocation' as result;
rollback;
