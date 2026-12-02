# AahaBhojanam — PRD

## Original problem statement
"MASTER BUILD PROMPT — AAHABHOJANAM: Complete Paperless Restaurant Management SaaS Platform" — a production-oriented, multi-tenant restaurant OS for restaurants/cafés/QSRs in Mysuru & Bengaluru: QR self-ordering with mobile OTP, waiter workspace (multi-table, multi-session), real-time kitchen display with ETA, dining session & billing lifecycle (ACTIVE → BILL_REQUESTED → BILLING → PAYMENT_PENDING → CLOSED), UPI/card/cash payments with verification & idempotency, PDF receipts (email/WhatsApp), menu management, inventory, staff roles/permissions, manager dashboards, audit logs, tenant isolation, configurable taxes in INR. No fabricated payments/OTP/deliveries. (Full prompt provided by the customer in chat.)

User choices: MongoDB (atomic updates + unique indexes); dev-only OTP; UPI provider interface + labelled sandbox simulator; PDF in-app view/download only; core flow first, inventory later. "MVP to pitch to clients — UI and backend must work seamlessly."

## Architecture
FastAPI (core/services/providers/routes_public/routes_staff/routes_manage/receipts/reports/seed) + MongoDB + React (CRA, Tailwind, shadcn). Polling (4–5s) for real-time. Money in integer paise. Tenant scope from JWT. See /app/README.md.

## Personas
Customer (QR, mobile), Waiter, Kitchen staff, Manager, Restaurant Admin/Owner.

## Implemented (2026-10-13)
- Staff JWT auth, brute-force lockout, role permissions + per-staff extra/revoked overrides
- QR table entry, OTP (expiry, attempts, cooldown, phone/IP rate limits), customer tokens
- Menu with variants/add-ons/allergens/veg marks/search; server-side pricing & immutable line snapshots; idempotent orders
- One open session per phone per restaurant; multiple guest sessions per table; walk-in sessions by waiter
- Kitchen board (order + line status, delays, stations, availability toggle → flags open orders + waiter request)
- ETA = slowest prep time + 2 min per batch of queued items (configurable capacity); late detection
- Bill generation (idempotent, locks ordering), discounts w/ reason, reopen (voids bill), exceptional close w/ reason
- Configurable taxes/service charge/rounding; bill snapshots of config
- UPI sandbox (HMAC-signed webhook, failure/retry/cancel, reconcile expiry), cash (tendered/change), card (reference); unique index blocks duplicate settlement
- PDF receipts (customer & staff), manager dashboard/KPIs/waiter performance/CSV export, bills/payments/sessions lists, menu/tables/QR/staff/settings admin, audit log
- Tenant 2 seeded for isolation; unit tests for billing/rounding/ETA; testing agent iteration_1: 100% pass
- 2026-10-13: Printable branded QR sheet (/print/qr, "Print QR sheet" button on Tables & QR; A4, 4 cards/page, active tables only)
- 2026-12-01: Production pass. APP_ENV=production. Customer QR ordering is OFF: the menu is browse-only, and enabling ordering is blocked until an SMS provider exists. Payments are manual: the waiter records cash, card or UPI (with UTR) and can show the guest the bill with the restaurant's UPI QR. Billing is blocked until every order is served; exceptional close cancels active orders. Free table opens New guest and then Add items. Empty sessions can be removed. Receipt stays downloadable after payment. Kitchen plays a new-order chime and toast. Dashboard rejects date ranges over 3 months. Queries are batched and limited, and indexes were added. Seed no longer overwrites the admin password, and demo accounts are seeded only in development. Deployment readiness check: PASS (warnings only).
- 2026-12-01: One open session per table (unique index one_open_session_per_table). Every guest or waiter at a table joins the same running bill (session.customer_ids) until it is settled. Waiter "Open table" replaces "New guest". Managers and admins get a Customer QR ordering toggle on the dashboard (GET/POST /api/manage/ordering). Turning it on is blocked until an SMS OTP provider is configured.
- 2026-12-01: OTP is now optional. A "Require OTP" switch on the dashboard (POST /api/manage/ordering {otp_required}). With OTP off, guests enter mobile + name via POST /api/public/guest/start and get a token bound to that one table (tid claim). They can only join and see that table's shared bill. QR ordering can be enabled when OTP is off; OTP on still needs an SMS provider.

## Backlog
- P0: Inventory (ingredients, recipes, stock movements, suppliers, purchases, wastage, low-stock) with idempotent deductions
- P1: Real SMS OTP provider; live UPI gateway (Razorpay); email/WhatsApp receipt delivery with status tracking; websockets
- P1: Refund workflow; expenses; multi-outlet UI; deeper reports
- P2: SaaS super-admin & subscription plans; printable QR sheets; i18n (Kannada)

## Next tasks
Inventory module; live provider integrations when credentials are available.
