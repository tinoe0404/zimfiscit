# Frontend

The Next.js and TypeScript dashboard is the first implementation milestone.
It uses clearly labeled, deterministic mock data so the user journeys can be
reviewed before backend feature work begins.

Mock reads and actions must stay behind a typed service boundary so the
frontend can later switch to the real API. Never present simulated receipts or
fiscal-day actions as signed, submitted, or accepted by ZIMRA.
The demo models one business per account. Device onboarding and receipt
submission use that account's devices without accepting a caller-selected
business.

See the [end-to-end implementation plan](../docs/END_TO_END_IMPLEMENTATION_PLAN.md)
for the screen scope, exit gates, and implementation order.

## Run locally

```bash
npm install
npm run dev
```

Without Google OAuth credentials, development runs in an explicitly labeled
local demo mode with mock data only. To test sign-in, copy `.env.example` to
`.env.local`, generate `AUTH_SECRET` with `npx auth secret`, and add a Google
OAuth client ID and secret. Register
`http://localhost:3000/api/auth/callback/google` as the Google OAuth redirect
URI. On self-hosted production deployments, set `AUTH_TRUST_HOST=true` only
when the app is behind a trusted reverse proxy. Never commit `.env.local` or
its values.

Quality checks:

```bash
npm run lint
npm run typecheck
npm test
npm run build
```
