import {rpc,sha256} from "./licensing.js";
import {createInvoice} from "./paymento.js";
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const claim=/^[a-f0-9]{64}$/;
export async function startCheckout(env,input) {
 if(env.PAYMENTS_ENABLED!=="true"||env.CHECKOUT_ROLLOUT_ENABLED!=="true")throw Error("checkout_disabled");
 if(!input||typeof input.email!=="string"||input.email.length>254||!/^\S+@[^\s@]+\.[^\s@]+$/.test(input.email)||!["pro_monthly","pro_annual","business_monthly","business_annual","lifetime"].includes(input.plan))throw Error("invalid_input");
 const secret=Array.from(crypto.getRandomValues(new Uint8Array(32)),b=>b.toString(16).padStart(2,"0")).join("");
 const hash=await sha256(secret);
 const order=await rpc(env,"ohub_create_order",{p_email:input.email,p_plan:input.plan,p_claim_hash:hash});
 if(!uuid.test(order?.id||"")||!Number.isSafeInteger(order.amount_cents)||order.amount_cents<=0||order.currency!=="USD")throw Error("invalid_order");
 const invoice=await createInvoice(env,order);
 if(await rpc(env,"ohub_bind_invoice",{p_order:order.id,p_claim_hash:hash,p_token:invoice.token})!==true)throw Error("invoice_bind_failed");
 return {order_id:order.id,claim:secret,checkout_url:invoice.checkoutUrl};
}
export async function claimStatus(env,input) {
 if(!input||typeof input.order_id!=="string"||!uuid.test(input.order_id)||typeof input.claim!=="string"||!claim.test(input.claim))return {status:"not_found"};
 const result=await rpc(env,"ohub_claim_status",{p_order:input.order_id,p_claim_hash:await sha256(input.claim)});
 if(!["pending","paid","expired","failed","refunded","canceled","not_found"].includes(result?.status))throw Error("invalid_status");
 return result;
}
export async function checkoutDiagnostic(env) {
 const result=await rpc(env,"ohub_claim_status",{p_order:"00000000-0000-0000-0000-000000000000",p_claim_hash:""});
 if(result?.status!=="not_found")throw Error("unexpected_result");
 return {checkout_rpc_connected:true,checkout_enabled:false};
}
