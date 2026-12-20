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
  if (path === "/api/payments/ipn" || path === "/api/payments/checkout") {
    if (request.method !== "POST") return json({error:"method_not_allowed"},405);
    return json({error:"payments_not_ready"},503);
  }
  return json({error:"not_found"},404);
}
