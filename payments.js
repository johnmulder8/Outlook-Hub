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
    try {
      const url = new URL(env.SUPABASE_URL);
      if (url.protocol !== "https:" || !url.hostname.endsWith(".supabase.co") || !env.SUPABASE_SECRET_KEY) return json({error:"plans_unavailable",reason:"configuration_invalid"},503);
      const response = await fetch(new URL("/rest/v1/plans?select=id,name,price_cents,currency,duration_months&active=eq.true&order=price_cents.asc",url), {
        headers:{apikey:env.SUPABASE_SECRET_KEY}, redirect:"error", signal:AbortSignal.timeout(5000)
      });
      if (!response.ok) return json({error:"plans_unavailable",reason:"database_http_error",upstream_status:response.status},503);
      const rows = await response.json();
      if (!Array.isArray(rows)) return json({error:"plans_unavailable",reason:"unexpected_response"},503);
      return json({plans:rows.map(({id,name,price_cents,currency,duration_months})=>({id,name,price_cents,currency,duration_months})),checkout_enabled:false});
    } catch { return json({error:"plans_unavailable",reason:"connection_or_configuration_error"},503); }
  }
  if (path === "/api/payments/ipn" || path === "/api/payments/checkout") {
    if (request.method !== "POST") return json({error:"method_not_allowed"},405);
    return json({error:"payments_not_ready"},503);
  }
  return json({error:"not_found"},404);
}
