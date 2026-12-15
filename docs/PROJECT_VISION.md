# Zimfiscit — Project Vision, Platform Modules & Build Progress

Last updated: 15 December 2026

## 1. Project Vision

**Zimfiscit** is a unified **Fiscalization and Tax Compliance platform** built for Zimbabwean businesses.

Today, many businesses and fiscalization providers rely on fragile single-PC middleware, manual invoice re-keying, or disconnected spreadsheets—leaving companies exposed to skipped counters, lost receipts during power/internet drops, undetected device blocks, and expired ZIMRA Tax Clearance certificates (ITF263) that trigger 30% withholding tax on B2B payments.

Zimfiscit replaces those manual and fragmented workflows with **one resilient, API-first cloud workspace** that:
1. **Automates daily fiscalization** across branches, POS terminals, and ERPs using idempotent queuing and exact decimal accounting.
2. **Monitors compliance proactively** with background alert reconciliation and (in Module 2) ITF263 tax clearance expiry tracking.
3. **Keeps security and auditability first** by keeping business API keys and service secrets strictly server-side behind a Next.js Backend-for-Frontend (BFF) and FastAPI core.

---

## 2. Platform Architecture: Two Modules, One Workspace

Zimfiscit is designed around **two core modules** under a single business account (and single `Business` / `TIN` identity):

| Module | Purpose | Priority | Current Status |
| --- | --- | --- | --- |
| **Module 1: Fiscalization** | Device management, POS/ERP receipt intake, durable queue, fiscal-day tracking, operational alerts, and (when unblocked) ZIMRA FDMS signing/submission. | **Primary (Launch first)** | **Built (non-ZIMRA core & UI)**; ZIMRA FDMS steps blocked on test access & vectors |
| **Module 2: Tax Clearance** | ITF263 certificate vault, expiry monitoring & alerts, compliance checklist, and (later) fiscalized sales/tax summaries for ZIMRA TaRMS prep. | **Secondary (Next after Fiscalization workflows)** | **Planned** |

### Why this sequencing?
- **Fiscalization first:** The core database schema, API-key auth, receipt queue, fiscal-day summaries, and alert worker are already built. Finishing Fiscalization creates deep POS/ERP integration stickiness.
- **Tax Clearance next (phased):** Starting Tax Clearance v1 as an **ITF263 Expiry & Compliance Tracker** reuses the existing `Alert` + `zimfiscit-alert-worker` engine without waiting on ZIMRA TaRMS filing APIs.

---

## 3. What We Are Building (Target Capabilities)

### Module 1 — Fiscalization
- **Business & Account Onboarding:** Self-service business + operator sign-up (`/sign-up`), sign-in (`/sign-in`), and CLI operator tooling (`zimfiscit-account`).
- **Branch & Device Lifecycle:** Multi-branch device inventory, local metadata management (`pending` until ZIMRA-registered), and future FDMS device registration, config sync, ping, and certificate lifecycle.
- **POS / ERP API Integration:** Scoped `zfg_` API keys (business-wide or locked to a single device) with one-time plaintext reveal and instant revocation.
- **Receipt Engine & Durable Queue:** Exact `Decimal` validation, `invoice_no` idempotency, transactional `receipt_counter` / `receipt_global_no` numbering, persistent Postgres queue with leases and bounded retries, and (once verified) ZIMRA signing, QR payload generation, and FDMS submission.
- **Fiscal-Day Management:** Open/close state machine, Harare-local time tracking, hours-remaining visibility, provisional counters, and FDMS day-close reconciliation.
- **Operational Alerts:** Background reconciler (`zimfiscit-alert-worker`) for `device_blocked`, `close_failed`, `receipt_red`, and `receipt_grey`, with acknowledge/resolve workflows and future email/webhook delivery.

### Module 2 — Tax Clearance (Planned)
- **Stage A — ITF263 Vault & Expiry Alerts (v1):**
  - Store ITF263 certificate metadata (certificate number, issue date, expiry date, verification reference, uploaded document).
  - Automated expiry alerts (e.g., 30 / 14 / 7 days before expiry) via the existing alert worker to prevent unexpected 30% withholding tax deductions.
  - Compliance calendar/checklist for recurring ZIMRA obligations (VAT, PAYE, QPD dates, TIN/VAT status).
- **Stage B — Return Readiness & Reconciliation (v2):**
  - Aggregate fiscalized receipt & tax totals from Module 1 into period summaries to help accountants prepare ZIMRA TaRMS returns faster.

---

## 4. How Far We've Built (Current State — 15 Dec 2026)

### Completed
- **Public Landing Page & Auth:**
  - Public landing page (`/`) in Zimbabwe's five colors (green, gold, red, black, white) with session-aware CTAs.
  - Self-service `/sign-up` (creates `Business` + `Account` atomically) and `/sign-in` with salted `scrypt` passwords, 5-attempt lockout, HTTP-only signed session cookies (`zimfiscit_session`), and 60-second HS256 BFF-to-FastAPI service JWTs.
- **Database & Migrations:**
  - PostgreSQL (Neon staging) migrated to Alembic head `9c1d2e3f4a5b`, covering businesses, accounts, API keys, devices, device taxes, fiscal days, counters, receipts, lines, taxes, payments, alerts, webhooks, and audit logs.
- **Live Dashboard & BFF APIs:**
  - Scoped reads and cursor pagination for businesses, devices, receipts (including lines, taxes, payments, buyer, notes, QR/FDMS fields), fiscal days, and alerts.
  - Live alert acknowledge/resolve (`POST /api/alerts/:id`).
  - Live API-key list/create/revoke (`zfg_` prefix, plaintext shown once).
  - Live local/admin device create (`POST /api/v1/devices`) and metadata update (`PATCH /api/v1/devices/:id`), clearly labeled **Pending · not registered with ZIMRA**.
  - Queue-only receipt intake (`POST /api/v1/devices/:id/receipts`) with unambiguous zero/exempt tax derivation; non-zero rates safely return `422 TAX_CALCULATION_REQUIRED`.
- **Background Worker & Docker:**
  - `zimfiscit-alert-worker` service for stored-condition alert reconciliation.
  - One-command Docker setup (`docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile`) orchestrating Postgres, Alembic migrations, FastAPI, alert worker, and Next.js.
- **Validation:**
  - Backend: **132 passed, 9 skipped** (`pytest -q`), `ruff`, and `mypy` clean.
  - Frontend: **16 passed** (`vitest`), `eslint`, `next build`, and `tsc --noEmit` clean.

### Not Yet Built or Externally Blocked
- **Safe local fiscal-day workflows** (open/close transitions in local state before FDMS close).
- **Alert delivery & audit trail** (email/webhook dispatch).
- **Tax Clearance module** (ITF263 vault, expiry alerts, compliance checklist).
- **Multi-user / role-based access** per business (currently 1 login account = 1 business).
- **Production hardening** (HTTPS, secret rotation, backups, rate limiting, threat review).
- **ZIMRA FDMS live integration** (non-zero tax calculation, receipt signing, QR derivation, live submission, fiscal-day close, and device certificate lifecycle — **blocked** until official ZIMRA test access, an activated test device, and reproducible vectors are available).

---

## 5. Next Build Order

1. **Safe local fiscal-day workflows** (Module 1): local open/close state transitions and UI wiring (keeping FDMS submission blocked).
2. **Alert delivery & auditability** (Module 1): email provider integration and delivery logs.
3. **Tax Clearance v1** (Module 2): ITF263 certificate tracking, expiry alerts via `zimfiscit-alert-worker`, and compliance checklist UI.
4. **Security & release readiness:** rate limits, secret custody/rotation, HTTPS, monitoring, and backup/restore drills.
5. **ZIMRA FDMS live integration:** enabled only after ZIMRA test access, activated device, and verified vectors pass end-to-end.
