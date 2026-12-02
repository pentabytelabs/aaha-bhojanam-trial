import re
import json
import hmac
import hashlib
import os
import secrets
from datetime import timedelta, datetime
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError
from core import db, APP_ENV, new_id, iso, now, clean, audit, make_token, get_customer, get_restaurant
from providers import get_sms_provider, get_payment_provider, SandboxUPIProvider
from services import (OrderIn, price_lines, create_order, open_session, session_detail, create_request,
                      mark_bill_paid)
from receipts import build_receipt_pdf

router = APIRouter(prefix="/api")
PHONE_RE = re.compile(r"^[6-9]\d{9}$")
OTP_TTL, OTP_MAX_ATTEMPTS, RESEND_COOLDOWN, MAX_SENDS_PER_HOUR, MAX_IP_PER_10MIN = 300, 5, 30, 5, 15


def norm_phone(p):
    p = re.sub(r"[\s\-]", "", p or "")
    if p.startswith("+91"):
        p = p[3:]
    elif p.startswith("91") and len(p) == 12:
        p = p[2:]
    if not PHONE_RE.match(p):
        raise HTTPException(400, "Enter a valid 10-digit Indian mobile number")
    return p


def client_ip(request: Request):
    fwd = request.headers.get("x-forwarded-for")
    return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "unknown")


def otp_hash(rid, phone, code):
    return hashlib.sha256(f"{os.environ['OTP_PEPPER']}:{rid}:{phone}:{code}".encode()).hexdigest()


async def table_by_qr(qr):
    t = await db.tables.find_one({"qr_token": qr, "active": True}, {"_id": 0})
    if not t:
        raise HTTPException(404, "This table QR code is invalid or inactive")
    return t


def public_restaurant(r):
    keys = ("id", "name", "slug", "address", "phone", "currency", "ordering_enabled", "logo_url", "tagline")
    return {**{k: r.get(k) for k in keys}, "otp_required": r.get("otp_required", True)}


@router.get("/public/table/{qr_token}")
async def public_table(qr_token: str):
    t = await table_by_qr(qr_token)
    r = await get_restaurant(t["restaurant_id"])
    cats = [c async for c in db.categories.find({"restaurant_id": r["id"], "archived": False}, {"_id": 0}).sort("sort", 1).limit(200)]
    items = [i async for i in db.menu_items.find({"restaurant_id": r["id"], "archived": False}, {"_id": 0}).sort("sort", 1).limit(1000)]
    return {"restaurant": public_restaurant(r), "table": {"id": t["id"], "label": t["label"]},
            "categories": cats, "items": items, "sandbox": {"otp": APP_ENV == "development",
                                                           "payments": os.environ.get("PAYMENT_PROVIDER") == "sandbox"}}


class OtpReq(BaseModel):
    qr_token: str
    phone: str


class OtpVerify(OtpReq):
    code: str = Field(min_length=6, max_length=6)
    name: Optional[str] = Field(default=None, max_length=60)


@router.post("/public/otp/request")
async def otp_request(body: OtpReq, request: Request):
    phone = norm_phone(body.phone)
    t = await table_by_qr(body.qr_token)
    rid, ip = t["restaurant_id"], client_ip(request)
    if await db.otp_events.count_documents({"ip": ip, "created_at": {"$gte": iso(now() - timedelta(minutes=10))}}) >= MAX_IP_PER_10MIN:
        raise HTTPException(429, "Too many OTP requests from this device. Try again later.")
    if await db.otp_events.count_documents({"phone": phone, "created_at": {"$gte": iso(now() - timedelta(hours=1))}}) >= MAX_SENDS_PER_HOUR:
        raise HTTPException(429, "Too many OTPs sent to this number. Try again in an hour.")
    ex = await db.otps.find_one({"restaurant_id": rid, "phone": phone}, {"_id": 0})
    if ex:
        wait = RESEND_COOLDOWN - (now() - datetime.fromisoformat(ex["last_sent_at"])).total_seconds()
        if wait > 0:
            raise HTTPException(429, f"Please wait {int(wait) + 1}s before requesting another OTP")
    if not (await get_restaurant(rid)).get("ordering_enabled"):
        raise HTTPException(409, "Ordering from your phone is not available here. Please ask your waiter.")
    provider = get_sms_provider()
    code = f"{secrets.randbelow(10 ** 6):06d}"
    await db.otps.update_one({"restaurant_id": rid, "phone": phone}, {"$set": {
        "code_hash": otp_hash(rid, phone, code), "expires_at": iso(now() + timedelta(seconds=OTP_TTL)),
        "attempts": 0, "last_sent_at": iso()}}, upsert=True)
    await db.otp_events.insert_one({"ip": ip, "phone": phone, "restaurant_id": rid, "created_at": iso()})
    res = provider.send_otp(phone, code)
    out = {"sent": True, "expires_in": OTP_TTL, "resend_after": RESEND_COOLDOWN}
    if APP_ENV == "development" and "dev_otp" in res:
        out["dev_otp"] = res["dev_otp"]
    return out


@router.post("/public/otp/verify")
async def otp_verify(body: OtpVerify):
    phone = norm_phone(body.phone)
    t = await table_by_qr(body.qr_token)
    rid = t["restaurant_id"]
    o = await db.otps.find_one({"restaurant_id": rid, "phone": phone}, {"_id": 0})
    if not o:
        raise HTTPException(400, "Please request an OTP first")
    if datetime.fromisoformat(o["expires_at"]) < now():
        raise HTTPException(400, "OTP expired. Please request a new one.")
    if o["attempts"] >= OTP_MAX_ATTEMPTS:
        raise HTTPException(429, "Too many incorrect attempts. Please request a new OTP.")
    await db.otps.update_one({"restaurant_id": rid, "phone": phone}, {"$inc": {"attempts": 1}})
    if not hmac.compare_digest(otp_hash(rid, phone, body.code), o["code_hash"]):
        left = OTP_MAX_ATTEMPTS - o["attempts"] - 1
        raise HTTPException(400, f"Incorrect OTP. {left} attempt(s) left.")
    await db.otps.delete_one({"restaurant_id": rid, "phone": phone})
    upd = {"verified_at": iso()}
    if body.name and body.name.strip():
        upd["name"] = body.name.strip()
    cust = await db.customers.find_one_and_update(
        {"restaurant_id": rid, "phone": phone},
        {"$set": upd, "$setOnInsert": {"id": new_id(), "created_at": iso()}},
        upsert=True, projection={"_id": 0}, return_document=ReturnDocument.AFTER)
    token = make_token({"sub": cust["id"], "rid": rid, "type": "customer"}, 8 * 60)
    return {"token": token, "customer": cust}


class GuestStartIn(BaseModel):
    qr_token: str
    phone: str
    name: Optional[str] = Field(default=None, max_length=60)


@router.post("/public/guest/start")
async def guest_start(body: GuestStartIn, request: Request):
    """OTP-free entry (when the restaurant turns OTP off). The token is bound to this one table."""
    phone = norm_phone(body.phone)
    t = await table_by_qr(body.qr_token)
    r = await get_restaurant(t["restaurant_id"])
    if not r.get("ordering_enabled"):
        raise HTTPException(409, "Ordering from your phone is not available here. Please ask your waiter.")
    if r.get("otp_required", True):
        raise HTTPException(400, "This restaurant requires OTP verification")
    ip = client_ip(request)
    if await db.otp_events.count_documents({"ip": ip, "created_at": {"$gte": iso(now() - timedelta(minutes=10))}}) >= MAX_IP_PER_10MIN:
        raise HTTPException(429, "Too many attempts from this device. Try again later.")
    await db.otp_events.insert_one({"ip": ip, "phone": phone, "restaurant_id": r["id"], "kind": "guest", "created_at": iso()})
    upd = {"last_unverified_at": iso()}
    if body.name and body.name.strip():
        upd["name"] = body.name.strip()
    cust = await db.customers.find_one_and_update(
        {"restaurant_id": r["id"], "phone": phone},
        {"$set": upd, "$setOnInsert": {"id": new_id(), "created_at": iso()}},
        upsert=True, projection={"_id": 0}, return_document=ReturnDocument.AFTER)
    token = make_token({"sub": cust["id"], "rid": r["id"], "type": "customer", "tid": t["id"]}, 8 * 60)
    return {"token": token, "customer": cust}


async def customer_open_session(cust):
    q = {"restaurant_id": cust["restaurant_id"], "customer_ids": cust["id"], "is_open": True}
    if cust.get("token_table_id"):
        q["table_id"] = cust["token_table_id"]
    return await db.dining_sessions.find_one(q, {"_id": 0})


def guest_name(cust):
    return cust.get("name") or f"Guest ••{cust['phone'][-4:]}"


@router.get("/customer/session")
async def customer_session(cust=Depends(get_customer)):
    r = await get_restaurant(cust["restaurant_id"])
    s = await customer_open_session(cust)
    recent = None
    if not s:
        last = await db.dining_sessions.find_one(
            {"restaurant_id": r["id"], "customer_ids": cust["id"], "is_open": False,
             **({"table_id": cust["token_table_id"]} if cust.get("token_table_id") else {}),
             "closed_at": {"$gte": iso(now() - timedelta(hours=24))}}, {"_id": 0}, sort=[("closed_at", -1)])
        recent = await session_detail(last, r) if last else None
    return {"customer": cust, "active": await session_detail(s, r) if s else None, "recent": recent}


class CustomerOrderIn(OrderIn):
    qr_token: str


@router.post("/customer/orders")
async def customer_order(body: CustomerOrderIn, cust=Depends(get_customer)):
    t = await table_by_qr(body.qr_token)
    if t["restaurant_id"] != cust["restaurant_id"]:
        raise HTTPException(403, "This QR code belongs to a different restaurant")
    if cust.get("token_table_id") and cust["token_table_id"] != t["id"]:
        raise HTTPException(403, "Please enter your mobile number again for this table")
    dup = await db.orders.find_one({"restaurant_id": t["restaurant_id"], "idempotency_key": body.idempotency_key}, {"_id": 0})
    if dup:
        return dup
    r = await get_restaurant(t["restaurant_id"])
    if not r.get("ordering_enabled", True):
        raise HTTPException(409, "Online ordering is paused right now. Please ask your waiter.")
    if r.get("otp_required", True) and cust.get("token_table_id"):
        raise HTTPException(401, "Please verify your mobile number with an OTP")
    s = await customer_open_session(cust)
    if s and s["table_id"] != t["id"]:
        raise HTTPException(409, f"You already have an open session at {s['table_label']}. Please ask staff to help.")
    lines = await price_lines(r["id"], body.items)
    if not s:
        s = await open_session(r, t, cust, {"type": "customer", "id": cust["id"]})
    if s["ordering_locked"]:
        raise HTTPException(409, "The bill for this table has been generated. Ask your waiter to reopen ordering.")
    return await create_order(r, s, lines, {"type": "customer", "id": cust["id"], "name": guest_name(cust)},
                              body.idempotency_key)


class CustReqIn(BaseModel):
    type: Literal["waiter", "card_payment", "cash_payment"]
    note: Optional[str] = Field(default=None, max_length=200)


async def must_open(cust):
    s = await customer_open_session(cust)
    if not s:
        raise HTTPException(400, "You don't have an active dining session yet")
    return s


@router.post("/customer/requests")
async def customer_request(body: CustReqIn, cust=Depends(get_customer)):
    s = await must_open(cust)
    return await create_request(s, body.type, {"type": "customer", "id": cust["id"]}, body.note)


@router.post("/customer/bill-request")
async def customer_bill_request(cust=Depends(get_customer)):
    s = await must_open(cust)
    if s["status"] == "ACTIVE":
        await db.dining_sessions.update_one({"id": s["id"], "status": "ACTIVE"},
                                            {"$set": {"status": "BILL_REQUESTED", "bill_requested_at": iso()}})
        await audit(s["restaurant_id"], {"id": cust["id"], "name": s["label"], "actor_type": "customer"},
                    "session.bill_requested", "session", s["id"])
    return await create_request(s, "bill", {"type": "customer", "id": cust["id"]})


async def customer_bill(cust, bill_id):
    b = await db.bills.find_one({"id": bill_id, "restaurant_id": cust["restaurant_id"], "customer_ids": cust["id"]}, {"_id": 0})
    if not b:
        raise HTTPException(404, "Bill not found")
    return b


class UpiIn(BaseModel):
    bill_id: str


@router.post("/customer/payments/upi")
async def customer_upi(body: UpiIn, cust=Depends(get_customer)):
    b = await customer_bill(cust, body.bill_id)
    if not b["is_current"] or b["status"] != "UNPAID":
        raise HTTPException(409, "This bill is not awaiting payment")
    provider = get_payment_provider()
    pending = await db.payments.find_one({"bill_id": b["id"], "method": "upi", "status": "PENDING",
                                          "expires_at": {"$gt": iso()}}, {"_id": 0})
    if pending and pending["amount"] == b["total"]:
        return pending
    r = await get_restaurant(b["restaurant_id"])
    doc = {"id": new_id(), "restaurant_id": b["restaurant_id"], "bill_id": b["id"], "bill_no": b["bill_no"],
           "session_id": b["session_id"], "customer_id": cust["id"], "method": "upi", "provider": provider.name,
           "is_sandbox": provider.is_sandbox, "amount": b["total"], "status": "PENDING", "failure_reason": None,
           "created_at": iso(), "updated_at": iso(), "initiated_by": "customer"}
    doc.update(provider.create_intent(doc, r))
    await db.payments.insert_one(doc)
    await db.dining_sessions.update_one({"id": b["session_id"], "is_open": True}, {"$set": {"status": "PAYMENT_PENDING"}})
    await audit(b["restaurant_id"], {"id": cust["id"], "name": b["session_label"], "actor_type": "customer"},
                "payment.upi_initiated", "payment", doc["id"], {"bill_no": b["bill_no"], "amount": b["total"]})
    return clean(doc)


async def customer_payment(cust, pid):
    p = await db.payments.find_one({"id": pid, "restaurant_id": cust["restaurant_id"]}, {"_id": 0})
    if p and not await db.dining_sessions.count_documents({"id": p["session_id"], "customer_ids": cust["id"]}):
        p = None
    if not p:
        raise HTTPException(404, "Payment not found")
    return p


@router.get("/customer/payments/{pid}")
async def customer_payment_status(pid: str, cust=Depends(get_customer)):
    return await customer_payment(cust, pid)


@router.post("/customer/payments/{pid}/cancel")
async def customer_payment_cancel(pid: str, cust=Depends(get_customer)):
    p = await customer_payment(cust, pid)
    upd = await db.payments.find_one_and_update({"id": p["id"], "status": "PENDING"},
                                                {"$set": {"status": "CANCELLED", "failure_reason": "Cancelled by customer",
                                                          "updated_at": iso()}}, projection={"_id": 0},
                                                return_document=ReturnDocument.AFTER)
    if upd:
        await db.dining_sessions.update_one({"id": p["session_id"], "status": "PAYMENT_PENDING"}, {"$set": {"status": "BILLING"}})
    return upd or p


async def process_webhook(provider, raw: bytes, signature: str):
    data = provider.verify_webhook(raw, signature)
    p = await db.payments.find_one({"provider_ref": data.get("provider_ref"), "provider": provider.name}, {"_id": 0})
    if not p:
        raise HTTPException(404, "Unknown payment reference")
    await db.webhook_events.insert_one({"id": new_id(), "provider": provider.name, "payment_id": p["id"],
                                        "event": data.get("event"), "payload": data, "received_at": iso()})
    actor = {"name": f"{provider.name} webhook", "actor_type": "system"}
    if data.get("event") == "payment.failed" or data.get("amount") != p["amount"]:
        reason = data.get("reason") or ("Amount mismatch" if data.get("event") != "payment.failed" else "Payment failed")
        upd = await db.payments.find_one_and_update({"id": p["id"], "status": "PENDING"},
                                                    {"$set": {"status": "FAILED", "failure_reason": reason, "updated_at": iso()}})
        if upd:
            await db.dining_sessions.update_one({"id": p["session_id"], "status": "PAYMENT_PENDING"}, {"$set": {"status": "BILLING"}})
            await audit(p["restaurant_id"], actor, "payment.failed", "payment", p["id"], {"reason": reason})
        return {"ok": True}
    try:
        upd = await db.payments.find_one_and_update(
            {"id": p["id"], "status": "PENDING"},
            {"$set": {"status": "SUCCESS", "verified": True, "verified_at": iso(), "updated_at": iso(),
                      "provider_txn_id": data.get("txn_id")}},
            projection={"_id": 0}, return_document=ReturnDocument.AFTER)
    except DuplicateKeyError:
        await db.payments.update_one({"id": p["id"]}, {"$set": {
            "status": "FAILED", "failure_reason": "Bill already settled by another payment - refund required"}})
        await audit(p["restaurant_id"], actor, "payment.duplicate_capture", "payment", p["id"])
        return {"ok": True, "duplicate": True}
    if not upd:
        return {"ok": True, "already_processed": True}
    bill = await db.bills.find_one({"id": p["bill_id"]}, {"_id": 0})
    await mark_bill_paid(bill, upd, actor)
    return {"ok": True}


@router.post("/payments/webhook/{provider_name}")
async def payment_webhook(provider_name: str, request: Request):
    provider = get_payment_provider()
    if provider.name != provider_name:
        raise HTTPException(404, "Unknown provider")
    return await process_webhook(provider, await request.body(), request.headers.get("x-signature", ""))


class SimIn(BaseModel):
    outcome: Literal["success", "failure"]


@router.post("/sandbox/upi/{pid}/simulate")
async def sandbox_simulate(pid: str, body: SimIn, cust=Depends(get_customer)):
    provider = get_payment_provider()
    if not isinstance(provider, SandboxUPIProvider):
        raise HTTPException(404, "Sandbox is disabled")
    p = await customer_payment(cust, pid)
    if p["status"] != "PENDING":
        raise HTTPException(409, f"Payment is already {p['status']}")
    payload = {"event": "payment.captured" if body.outcome == "success" else "payment.failed",
               "provider_ref": p["provider_ref"], "amount": p["amount"], "txn_id": "SBXTXN" + secrets.token_hex(6).upper(),
               "reason": None if body.outcome == "success" else "Declined in UPI sandbox"}
    raw = json.dumps(payload).encode()
    await process_webhook(provider, raw, provider.sign(raw))
    return await customer_payment(cust, pid)


@router.get("/customer/bills/{bill_id}/pdf")
async def customer_receipt(bill_id: str, cust=Depends(get_customer)):
    b = await customer_bill(cust, bill_id)
    if b["status"] != "PAID":
        raise HTTPException(409, "Receipt is available after payment is verified")
    pdf = build_receipt_pdf(b, await get_restaurant(b["restaurant_id"]))
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{b["bill_no"]}.pdf"'})
