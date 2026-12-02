# AahaBhojanam — Paperless Restaurant OS (MVP)

React (CRA + Tailwind + shadcn) · FastAPI · MongoDB.

## Architecture
- `backend/core.py` — DB, JWT auth, role/permission model, audit log, money (integer paise) + tax/ETA logic
- `backend/services.py` — order pricing (server-side snapshots), sessions, bills, payments, reopen/force-close
- `backend/providers.py` — provider interfaces: `SandboxUPIProvider` (signed-webhook simulator, disabled when APP_ENV=production), `DevSmsProvider` (dev only)
- `backend/routes_public.py` — QR menu, OTP, customer session/orders/requests, UPI, webhook, receipts
- `backend/routes_staff.py` — staff auth, waiter workspace, kitchen display
- `backend/routes_manage.py` — dashboard/reports/CSV, menu, tables & QR, staff & permissions, settings, audit
- `backend/receipts.py` — PDF receipt (reportlab); `backend/reports.py` — sales & waiter stats

## Data integrity (MongoDB, no multi-doc transactions on this deployment)
- Unique partial indexes: one open session per customer per restaurant; one current bill per session; one SUCCESS payment per bill; idempotency keys for orders & staff payments; unique provider refs.
- State transitions use conditional atomic updates (`find_one_and_update` with expected state).
- Every query is scoped by `restaurant_id` derived from the verified token, never from the browser.

## Environment (backend/.env)
`MONGO_URL, DB_NAME, APP_ENV (development|production), JWT_SECRET, ADMIN_EMAIL, ADMIN_PASSWORD, SMS_PROVIDER, PAYMENT_PROVIDER, SANDBOX_WEBHOOK_SECRET, OTP_PEPPER, CORS_ORIGINS`

Production: set `APP_ENV=production`. The dev OTP and UPI sandbox are then refused (503) until real providers are implemented in `providers.py`.

## Tests
`cd backend && python -m pytest tests/ -q` (billing/rounding/ETA unit tests).

## Not yet built
Inventory & suppliers, live UPI gateway (Razorpay etc.), SMS OTP provider, email/WhatsApp receipt delivery, multi-outlet UI, SaaS super-admin.
