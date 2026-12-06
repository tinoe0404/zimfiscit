# Frontend

The Next.js and TypeScript dashboard supports two explicit modes:

- **Live** after Google sign-in: business, device, receipt, fiscal-day, and alert
  reads come from protected backend APIs through Next.js BFF route handlers.
  Alert acknowledge/resolve and API-key management are the only live write
  actions. Browser code never holds a business API key or the BFF signing
  secret.
- **Local demo**: clearly labeled, deterministic mock data. It is enabled only
  in development when Google sign-in is not configured, and it never calls the
  backend.

Never present simulated receipts or fiscal-day actions as signed, submitted, or
accepted by ZIMRA. The account model is one business per Google account; device
onboarding and receipt submission use that account's devices without accepting
a caller-selected business. Live receipt creation, device onboarding, and fiscal-day actions await their
production APIs.

See [dashboard authentication](../docs/DASHBOARD_AUTH.md) for the sign-in, BFF,
and account-linking design.

See the [end-to-end implementation plan](../docs/END_TO_END_IMPLEMENTATION_PLAN.md)
for the screen scope, exit gates, and implementation order.

## Run locally

```bash
npm install
npm run dev
```

Without Google OAuth credentials, development runs in an explicitly labeled
local demo mode with mock data only. To test live sign-in, copy `.env.example`
to `.env.local`, generate `AUTH_SECRET` with `npx auth secret`, and add a Google
OAuth client ID and secret. Register
`http://localhost:3000/api/auth/callback/google` as the Google OAuth redirect
URI.

Live mode also needs a running backend:

```bash
BACKEND_API_URL=http://127.0.0.1:8000
DASHBOARD_BFF_SECRET=<at least 32 bytes, identical on both services>
```

`BACKEND_API_URL` must be an origin (scheme, host, and optional port), without a
path. For example:

```bash
BACKEND_API_URL=https://api.example.com
```

Set the same `DASHBOARD_BFF_SECRET` in the backend environment. Link the signed-in
Google subject to a business with the backend
`zimfiscit-link-account --google-subject <sub> --tin <tin>` command; an
unlinked account receives a visible access error. See
[dashboard authentication](../docs/DASHBOARD_AUTH.md).

On self-hosted production deployments, set `AUTH_TRUST_HOST=true` only when the
app is behind a trusted reverse proxy. Never commit `.env.local` or its values.

Quality checks:

```bash
npm run lint
npm run typecheck
npm test
npm run build
```
