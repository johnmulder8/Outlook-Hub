// Paymento API adapter. Never expose merchant credentials or follow redirects.
export async function paymento(env, path, body) {
  if (!["/payment/request","/payment/verify","/payment/coins"].includes(path)) throw Error("unsupported_endpoint");
  const key = env.PAYMENTO_API_KEY?.trim();
  if (!key || !/^[A-Za-z0-9_.+\/=-]+$/.test(key)) throw Error("invalid_key");
  const controller = new AbortController();
  const timer = setTimeout(()=>controller.abort(),10000);
  try {
    const r = await fetch("https://api.paymento.io/v1"+path,{
      method:body===undefined?"GET":"POST",redirect:"manual",signal:controller.signal,
      headers:{"Api-key":key,"Accept":"application/json","Content-Type":"application/json"},
      ...(body===undefined?{}:{body:JSON.stringify(body)})
    });
    if (!r.ok) throw Error("provider_http_"+r.status);
    const data=await r.json();
    if(data.success!==true) throw Error("provider_rejected");
    return data.body;
  } finally {clearTimeout(timer);}
}
export async function verifySignature(raw, signature, secret) {
  if (!secret || !/^[a-fA-F0-9]{64}$/.test(signature||"")) return false;
  const key=await crypto.subtle.importKey("raw",new TextEncoder().encode(secret.trim()),{name:"HMAC",hash:"SHA-256"},false,["verify"]);
  const bytes=Uint8Array.from(signature.match(/../g),x=>parseInt(x,16));
  return crypto.subtle.verify("HMAC",key,bytes,raw);
}
export async function createInvoice(env, order) {
  if(env.PAYMENTS_ENABLED!=="true") throw Error("checkout_disabled");
  if(!Number.isSafeInteger(order.amount_cents)||order.amount_cents<=0||order.currency!=="USD") throw Error("invalid_order");
  const token=await paymento(env,"/payment/request",{fiatAmount:(order.amount_cents/100).toFixed(2),fiatCurrency:order.currency,orderId:order.id,ReturnUrl:"https://outlook-hub.ohub.workers.dev/pricing",Speed:1});
  if(typeof token!=="string"||!/^[a-zA-Z0-9_-]{16,256}$/.test(token)) throw Error("invalid_token");
  return {token,checkoutUrl:"https://app.paymento.io/gateway?token="+encodeURIComponent(token)};
}
export async function verifyPaid(env, event, order) {
  if(event.OrderStatus!==7 || event.OrderId!==order.id || event.Token!==order.provider_order_id) return false;
  const result=await paymento(env,"/payment/verify",{token:event.Token});
  return result?.token===order.provider_order_id && result?.orderId===order.id;
}

// Verification response does not attest fiat amount or currency. Never infer them.
export function parsePaidEvent(event) {
 if(event?.OrderStatus!==7||!Number.isSafeInteger(event.PaymentId)||event.PaymentId<=0||!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(event.OrderId||"")||typeof event.Token!=="string"||!/^[a-zA-Z0-9_-]{16,256}$/.test(event.Token))return null;
 return {order_id:event.OrderId,token:event.Token,payment_id:String(event.PaymentId)};
}
