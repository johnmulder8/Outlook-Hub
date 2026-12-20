import {rpc,sha256} from "./licensing.js";
// Versioned secret must be independently generated and retained across deployments.
// Derive a recoverable license from the private order claim hash and order ID.
export async function deriveLicense(env,order) {
 if(!/^[0-9a-f-]{36}$/i.test(order?.id||"")||!/^[a-f0-9]{64}$/.test(order?.claim_hash||""))throw Error("invalid_order");
 const secret=env.LICENSE_DERIVATION_KEY_V1?.trim();
 if(!secret||!/^[a-f0-9]{64}$/i.test(secret))throw Error("missing_license_derivation_key");
 const bytes=Uint8Array.from(secret.match(/../g),x=>parseInt(x,16));
 const key=await crypto.subtle.importKey("raw",bytes,{name:"HMAC",hash:"SHA-256"},false,["sign"]);
 const digest=await crypto.subtle.sign("HMAC",key,new TextEncoder().encode("outlook-hub/license/v1:"+order.id+":"+order.claim_hash));
 return "OHUB-"+Array.from(new Uint8Array(digest),x=>x.toString(16).padStart(2,"0")).join("");
}
// Internal boundary only. The caller must independently authenticate the provider
// response and normalize its documented final status, currency, amount and payment ID.
// Never pass browser or webhook fields directly to this helper.
export async function settleVerifiedPayment(env,order,verified) {
 if(!verified||verified.final!==true||verified.currency!=="USD"||order.currency!=="USD"||verified.order_id!==order.id||verified.token!==order.provider_order_id||!Number.isSafeInteger(verified.amount_cents)||verified.amount_cents!==order.amount_cents||verified.amount_cents<=0||typeof verified.payment_id!=="string"||!verified.payment_id||verified.payment_id.length>256)throw Error("payment_mismatch");
 const license=await deriveLicense(env,order);
 const id=await rpc(env,"ohub_settle_order",{p_order:order.id,p_token:verified.token,p_payment:verified.payment_id,p_amount:verified.amount_cents,p_license_hash:await sha256(license)});
 if(typeof id!=="string"||!/^[0-9a-f-]{36}$/i.test(id))throw Error("settlement_failed");
 return {license_id:id};
}

export async function retrieveLicense(env,input) {
 if(!input||typeof input.order_id!=="string"||!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(input.order_id)||typeof input.claim!=="string"||!/^[a-f0-9]{64}$/.test(input.claim))return {available:false};
 const row=await rpc(env,"ohub_license_claim",{p_order:input.order_id,p_claim_hash:await sha256(input.claim)});
 if(!row?.id)return {available:false};
 const license=await deriveLicense(env,row);
 if(await sha256(license)!==row.license_key_hash)throw Error("license_recovery_mismatch");
 return {available:true,license,plan:row.plan,expires_at:row.expires_at};
}
