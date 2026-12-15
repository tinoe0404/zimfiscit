# Frontend

The Next.js and TypeScript dashboard supports two explicit modes:

- **Live** after email/password sign-in: business, device, receipt, fiscal-day,
  and alert reads come from protected backend APIs through Next.js BFF route
  handlers. Alert acknowledge/resolve, API-key management, and queue-only
  receipt intake are the live write actions. Browser code never holds a
  business API key or the BFF signing secret.
- **Local demo**: clearly labeled, deterministic mock data. It is enabled only
  in development when dashboard sign-in is not configured, and it never calls
  the backend.

Never present simulated receipts or fiscal-day actions as signed, submitted, or
accepted by ZIMRA. The account model is one business per login account; device
onboarding and receipt submission use that account's devices without accepting
a caller-selected business. Live receipt creation is queue-only intake and does
not sign or submit to ZIMRA. Device onboarding and fiscal-day actions await
their production APIs.

See [dashboard authentication](../docs/DASHBOARD_AUTH.md) for the sign-in, BFF,
and account-provisioning design.

See the [end-to-end implementation plan](../docs/END_TO_END_IMPLEMENTATION_PLAN.md)
for the screen scope, exit gates, and implementation order.

## Run locally

```bash
npm install
npm run dev
```

Without dashboard auth configuration, development runs in an explicitly labeled
local demo mode with mock data only. To test live sign-in, copy `.env.example`
to `.env.local` and set:

```bash
DASHBOARD_SESSION_SECRET=<at least 32 bytes, e.g. openssl rand -base64 32>
BACKEND_API_URL=http://127.0.0.1:8000
DASHBOARD_BFF_SECRET=<at least 32 bytes, identical on both services>
```

`BACKEND_API_URL` must be an origin (scheme, host, and optional port), without a
path. For example:

```bash
BACKEND_API_URL=https://api.example.com
```

Set the same `DASHBOARD_BFF_SECRET` in the backend environment. Create a
dashboard account in the backend:

```bash
zimfiscit-account --email owner@example.com --tin <tin>
```

The command prompts for a password (minimum 12 characters). See
[dashboard authentication](../docs/DASHBOARD_AUTH.md).

Never commit `.env.local` or its values.

Quality checks:

```bash
npm run lint
npm run typecheck
npm test
npm run build
```
