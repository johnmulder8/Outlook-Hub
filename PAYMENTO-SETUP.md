# Paymento integration foundation

Live checkout is deliberately disabled, even if the environment flag is changed.
Cloudflare secrets must remain dashboard-only: PAYMENTO_API_KEY, PAYMENTO_SECRET_KEY, SUPABASE_SECRET_KEY.
After deployment, GET /api/payments/status should return checkout_enabled:false.
GET /api/payments/plans should return six active plans from Supabase; a 503 indicates a connectivity or permission issue.
Do not register the IPN URL yet: POST /api/payments/ipn intentionally returns 503.
Remaining work: confirm official Paymento API and signature contract, implement verified checkout and IPN, atomic database settlement and license issuance, authenticated license delivery, device activation and testnet testing. No mailbox data belongs in this database.
