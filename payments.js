import { retrieveLicense, deriveLicense } from "./fulfillment.js";
import { startCheckout, claimStatus, checkoutDiagnostic } from "./checkout.js";
import { rpc, activate, readSmallJson } from "./licensing.js";
import { paymento, verifySignature, parsePaidEvent } from "./paymento.js";
// Fail-closed payment integration foundation. No money movement or license issuance.
const json = (data, status=200) => new Response(JSON.stringify(data), {
  status, headers: {"Content-Type":"application/json", "Cache-Control":"no-store", "X-Content-Type-Options":"nosniff"}
});
export async function paymentRoute(request, env) {
  const path = new URL(request.url).pathname;
  if (path === "/api/payments/status") {
    if (request.method !== "GET") return json({error:"method_not_allowed"},405);
    return json({provider:"paymento", checkout_enabled:false});
  }
  if (path === "/api/payments/plans") {
    if (request.method !== "GET") return json({error:"method_not_allowed"},405);
    let stage = "configuration";
    try {
      if (!env.SUPABASE_URL) return json({error:"plans_unavailable",reason:"missing_database_url"},503);
      if (!env.SUPABASE_SECRET_KEY) return json({error:"plans_unavailable",reason:"missing_database_key"},503);
      const url = new URL(env.SUPABASE_URL.trim());
      if (url.protocol !== "https:" || !url.hostname.endsWith(".supabase.co") || !env.SUPABASE_SECRET_KEY) return json({error:"plans_unavailable",reason:"configuration_invalid"},503);
      stage = "headers";
      const key = env.SUPABASE_SECRET_KEY.trim();
      if (!/^[A-Za-z0-9_.-]+$/.test(key)) return json({error:"plans_unavailable",reason:"invalid_key_format"},503);
      const headers = new Headers({apikey:key,Accept:"application/json"});
      stage = "fetch";
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), 10000);
      const response = await fetch(new URL("/rest/v1/plans?select=id,name,price_cents,currency,duration_months&active=eq.true&order=price_cents.asc",url).href, {
        headers, redirect:"manual", signal:controller.signal
      }).finally(() => clearTimeout(timer));
      stage = "response";
      if (!response.ok) return json({error:"plans_unavailable",reason:"database_http_error",upstream_status:response.status},503);
      const rows = await response.json();
      if (!Array.isArray(rows)) return json({error:"plans_unavailable",reason:"unexpected_response"},503);
      return json({plans:rows.map(({id,name,price_cents,currency,duration_months})=>({id,name,price_cents,currency,duration_months})),checkout_enabled:false});
    } catch (error) { return json({error:"plans_unavailable",reason:stage === "fetch" ? "database_network_error" : stage === "headers" ? "invalid_request_headers" : stage === "configuration" ? "invalid_database_configuration" : "database_response_error",error_type:error?.name === "AbortError" ? "timeout" : error instanceof TypeError ? "type_error" : "other"},503); }
  }
  if (path === "/api/payments/licensing-check") {
    if(request.method!=="GET")return json({error:"method_not_allowed"},405);
    try {
      // Invalid hash is rejected by SQL before any table write.
      const result=await rpc(env,"ohub_activate_license",{p_hash:"",p_device:"",p_version:"diagnostic"});
      if(result?.active!==false)throw Error("unexpected_result");
      return json({licensing_rpc_connected:true,activation_enabled:false,checkout_enabled:false});
    } catch {return json({licensing_rpc_connected:false,error:"licensing_rpc_unavailable"},503);}
  }
  if (path === "/api/payments/activate") {
    if(request.method!=="POST")return json({error:"method_not_allowed"},405);
    // Separate rollout gate: requires abuse controls and desktop integration.
    if(env.LICENSE_ACTIVATION_ENABLED!=="true")return json({error:"activation_disabled"},503);
    let input;try{input=await readSmallJson(request);}catch{return json({error:"invalid_request"},400);}
    try{return json(await activate(env,input));}catch{return json({error:"activation_unavailable"},503);}
  }
  if (path === "/api/payments/testnet-readiness") {
    if(request.method!=="GET")return json({error:"method_not_allowed"},405);
    try {
      const coins=await paymento(env,"/payment/coins");
      const ready=Array.isArray(coins)&&coins.filter(c=>c?.shortcut==="SepETH"&&c?.name==="Ethereum Testnet").length===1;
      return json({test_asset_confirmed:ready,asset:"SepETH",production_checkout_blocked:true,test_invoice_enabled:false,commercial_fulfillment_enabled:false});
    }catch{return json({error:"testnet_readiness_failed"},503);}
  }
  if (path === "/api/payments/testnet-check") {
    if(request.method!=="GET")return json({error:"method_not_allowed"},405);
    try {
      const coins=await paymento(env,"/payment/coins");
      // Inspect only public asset identifiers, never addresses or merchant credentials.
      const rows=Array.isArray(coins)?coins:null;
      const assets=rows?.map(row=>{
        if(typeof row==="string")return row.slice(0,80);
        return Object.fromEntries(Object.entries(row||{}).filter(([k,v])=>/^(id|name|shortcut|symbol|code|ticker|network|chain|coinId|coinName|isTestnet|isTestNetwork)$/i.test(k)&&["string","number","boolean"].includes(typeof v)).map(([k,v])=>[k,typeof v==="string"?v.slice(0,80):v]));
      });
      return json({provider_connected:true,asset_list_recognized:!!rows,assets:assets||[],asset_schema:rows?.map(row=>({name:typeof row?.name==="string"?row.name.slice(0,80):null,fields:Object.keys(row||{}).filter(k=>/^[a-zA-Z][a-zA-Z0-9_]{0,63}$/.test(k)).map(k=>({field:k,type:Array.isArray(row[k])?"array":typeof row[k]})),network_fields:Object.fromEntries(Object.entries(row||{}).filter(([k,v])=>/^(coin|currency|network|chain|asset|crypto)(id|code|symbol|name|type)$|^(isTest|testnet|isTestnet|isTestNetwork|shortcut|symbol|ticker|shortName|abbreviation)$/i.test(k)&&["string","number","boolean"].includes(typeof v)).map(([k,v])=>[k,typeof v==="string"?v.slice(0,80):v]))}))||[],checkout_enabled:false,test_invoice_enabled:false});
    }catch{return json({provider_connected:false,error:"testnet_check_failed"},503);}
  }
  if (path === "/api/payments/provider-check") {
    if (request.method !== "GET") return json({error:"method_not_allowed"},405);
    try {
      const coins=await paymento(env,"/payment/coins");
      return json({provider:"paymento",connected:true,checkout_enabled:false});
    } catch { return json({provider:"paymento",connected:false,error:"provider_check_failed"},503); }
  }
  if (path === "/api/payments/ipn") {
    if (request.method !== "POST") return json({error:"method_not_allowed"},405);
    if (Number(request.headers.get("content-length"))>65536) return json({error:"too_large"},413);
    const reader=request.body?.getReader();
    if(!reader) return json({error:"missing_body"},400);
    const chunks=[];let size=0;
    while(true){const {done,value}=await reader.read();if(done)break;size+=value.length;if(size>65536){await reader.cancel();return json({error:"too_large"},413);}chunks.push(value);}
    const raw=new Uint8Array(size);let offset=0;for(const chunk of chunks){raw.set(chunk,offset);offset+=chunk.length;}
    if(!await verifySignature(raw,request.headers.get("x-hmac-sha256-signature"),env.PAYMENTO_SECRET_KEY)) return json({error:"invalid_signature"},401);
    let event;try{event=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(raw));}catch{return json({error:"invalid_payload"},400);}
    if(!event||typeof event!=="object"||!Number.isInteger(event.OrderStatus))return json({error:"invalid_payload"},400);
    if(event.OrderStatus!==7)return json({received:true,fulfilled:false});
    if(!parsePaidEvent(event))return json({error:"invalid_paid_event"},400);
    // Shared-store testing must never call commercial settlement. A signed paid event alone is insufficient.
    if(env.PAYMENTO_SHARED_STORE_TEST==="true")return json({received:true,fulfilled:false,test_mode:true},503);
    // Paid events remain blocked until amount evidence and durable reconciliation are available.
    return json({error:"settlement_not_ready"},503);
  }
  if (path === "/api/payments/license-crypto-check") {
    if(request.method!=="GET")return json({error:"method_not_allowed"},405);
    try {
      const fixture={id:"00000000-0000-0000-0000-000000000000",claim_hash:"0".repeat(64)};
      const a=await deriveLicense(env,fixture);
      const b=await deriveLicense(env,fixture);
      const c=await deriveLicense(env,{...fixture,claim_hash:"1".repeat(64)});
      if(!/^OHUB-[a-f0-9]{64}$/.test(a)||a!==b||a===c)throw Error("crypto_check_failed");
      return json({license_crypto_ready:true,deterministic_recovery:true,distinct_claims:true,checkout_enabled:false});
    }catch{return json({license_crypto_ready:false,error:"license_crypto_unavailable"},503);}
  }
  if (path === "/api/payments/license-claim-check") {
    if(request.method!=="GET")return json({error:"method_not_allowed"},405);
    try{
      const result=await rpc(env,"ohub_license_claim",{p_order:"00000000-0000-0000-0000-000000000000",p_claim_hash:""});
      if(!result||Object.keys(result).length!==0)throw Error("unexpected_result");
      return json({license_claim_rpc_connected:true,license_delivery_enabled:false});
    }catch{return json({license_claim_rpc_connected:false,error:"license_claim_rpc_unavailable"},503);}
  }
  if (path === "/api/payments/license-claim") {
    if(request.method!=="POST")return json({error:"method_not_allowed"},405);
    // Keep disabled until verified fulfillment, secret provisioning and rate limits.
    if(env.LICENSE_DELIVERY_ENABLED!=="true")return json({error:"license_delivery_disabled"},503);
    let input;try{input=await readSmallJson(request);}catch{return json({error:"invalid_request"},400);}
    try{return json(await retrieveLicense(env,input));}catch{return json({error:"license_delivery_unavailable"},503);}
  }
  if (path === "/api/payments/checkout-check") {
    if(request.method!=="GET")return json({error:"method_not_allowed"},405);
    try{return json(await checkoutDiagnostic(env));}catch{return json({checkout_rpc_connected:false,error:"checkout_rpc_unavailable"},503);}
  }
  if (path === "/api/payments/order-status") {
    if(request.method!=="POST")return json({error:"method_not_allowed"},405);
    if(env.CHECKOUT_ROLLOUT_ENABLED!=="true")return json({error:"checkout_disabled"},503);
    let input;try{input=await readSmallJson(request);}catch{return json({error:"invalid_request"},400);}
    try{return json(await claimStatus(env,input));}catch{return json({error:"status_unavailable"},503);}
  }
  if (path === "/api/payments/checkout") {
    if (request.method !== "POST") return json({error:"method_not_allowed"},405);
    // Deliberately fail closed until verified fulfillment and reconciliation are ready.
    return json({error:"payments_not_ready"},503);
  }
  return json({error:"not_found"},404);
}
