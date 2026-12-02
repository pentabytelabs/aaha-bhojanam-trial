# Test Credentials — AahaBhojanam

All staff log in at `/login` (email + password). JWT Bearer token, 12h.

## Tenant 1: "Aaha Bhojanam Demo - Mysuru" (slug aaha-mysuru) — has menu, 8 tables
| Role | Email | Password |
|---|---|---|
| admin (owner) | roshankeshav3@gmail.com | Aaha@2026 |
| manager | manager@aaha.demo | Staff@123 |
| waiter (T1–T4) | ravi@aaha.demo | Staff@123 |
| waiter (T5–T6) | lakshmi@aaha.demo | Staff@123 |
| kitchen | kitchen@aaha.demo | Staff@123 |

T7, T8 are unassigned (visible to all waiters).

## Tenant 2: "Tiffin Room Demo - Bengaluru" (isolation testing, no menu, 3 tables)
| admin | admin@tiffinroom.demo | Staff@123 |

## Customer (QR) flow
- Table QR URLs: Manage → Tables & QR → "Customer view" (`/t/<qr_token>`), or GET /api/staff/tables (qr_token field).
- OTP is DEV MODE: `/api/public/otp/request` returns `dev_otp` only when APP_ENV=development. Any valid Indian mobile (10 digits starting 6-9).
- Resend cooldown 30s, 5 sends/hour/phone, 5 verify attempts.

## UPI
Sandbox simulator only (PAYMENT_PROVIDER=sandbox). Customer: POST /api/customer/payments/upi then POST /api/sandbox/upi/{id}/simulate {"outcome":"success"|"failure"}.

## Auth endpoints
POST /api/auth/login, GET /api/auth/me, POST /api/auth/change-password
