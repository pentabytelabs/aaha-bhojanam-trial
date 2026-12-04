from datetime import timedelta
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from pymongo import ReturnDocument
from core import (db, new_id, iso, now, clean, audit, make_token, verify_password, hash_password, get_staff, require,
                  get_restaurant, rhu, compute_totals, effective_perms, ACTIVE_ORDER_STATES, OPEN_SESSION_STATES)
from services import (OrderIn, ReasonIn, price_lines, create_order, open_session, session_detail, generate_bill,
                      record_success_payment, reopen_session, force_close, apply_discount, billable_lines,
                      decorate_order)
from routes_public import norm_phone, client_ip
from receipts import build_receipt_pdf
from reports import sales_report, day_range
from kitchen_print import print_order, print_bill

router = APIRouter(prefix="/api")


class LoginIn(BaseModel):
    email: str
    password: str


def staff_out(u):
    return {k: u.get(k) for k in ("id", "name", "email", "role", "restaurant_id", "phone", "active")} | {
        "perms": effective_perms(u)}


@router.post("/auth/login")
async def login(body: LoginIn, request: Request):
    email = body.email.strip().lower()
    ident = f"{client_ip(request)}:{email}"
    att = await db.login_attempts.find_one({"identifier": ident})
    if att and att.get("count", 0) >= 5 and att["last"] > iso(now() - timedelta(minutes=15)):
        raise HTTPException(429, "Too many failed attempts. Try again in 15 minutes.")
    u = await db.users.find_one({"email": email}, {"_id": 0})
    if not u or not verify_password(body.password, u["password_hash"]):
        await db.login_attempts.update_one({"identifier": ident}, {"$inc": {"count": 1}, "$set": {"last": iso()}}, upsert=True)
        raise HTTPException(401, "Invalid email or password")
    if not u.get("active", True):
        raise HTTPException(403, "Your account is deactivated. Contact your manager.")
    await db.login_attempts.delete_one({"identifier": ident})
    r = await get_restaurant(u["restaurant_id"])
    token = make_token({"sub": u["id"], "rid": u["restaurant_id"], "type": "staff"}, 12 * 60)
    return {"token": token, "user": staff_out(u), "restaurant": {"id": r["id"], "name": r["name"], "slug": r["slug"]}}


@router.get("/auth/me")
async def me(user=Depends(get_staff)):
    r = await get_restaurant(user["restaurant_id"])
    return {"user": staff_out(user), "restaurant": {"id": r["id"], "name": r["name"], "slug": r["slug"]}}


class PwIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)


@router.post("/auth/change-password")
async def change_password(body: PwIn, user=Depends(get_staff)):
    u = await db.users.find_one({"id": user["id"]})
    if not verify_password(body.current_password, u["password_hash"]):
        raise HTTPException(400, "Current password is incorrect")
    await db.users.update_one({"id": user["id"]}, {"$set": {"password_hash": hash_password(body.new_password)}})
    return {"ok": True}


# ---------------- Access helpers ----------------
def can_see_table(user, table):
    return "tables.view_all" in user["perms"] or table.get("assigned_waiter_id") in (None, user["id"])


async def load_session(user, sid):
    s = await db.dining_sessions.find_one({"id": sid, "restaurant_id": user["restaurant_id"]}, {"_id": 0})
    if not s:
        raise HTTPException(404, "Session not found")
    t = await db.tables.find_one({"id": s["table_id"]}, {"_id": 0})
    if not (can_see_table(user, t) or s.get("waiter_id") == user["id"]):
        raise HTTPException(403, "This table is assigned to another waiter")
    return s


async def load_order(user, oid):
    o = await db.orders.find_one({"id": oid, "restaurant_id": user["restaurant_id"]}, {"_id": 0})
    if not o:
        raise HTTPException(404, "Order not found")
    return o


async def load_bill(user, bid):
    b = await db.bills.find_one({"id": bid, "restaurant_id": user["restaurant_id"]}, {"_id": 0})
    if not b:
        raise HTTPException(404, "Bill not found")
    await load_session(user, b["session_id"])
    return b


def actor(user):
    return {"id": user["id"], "name": user["name"], "actor_type": "staff", "role": user["role"]}


# ---------------- Waiter ----------------
@router.get("/staff/tables")
async def staff_tables(user=Depends(require("tables.view_assigned", "tables.view_all"))):
    rid = user["restaurant_id"]
    r = await get_restaurant(rid)
    tables = [t async for t in db.tables.find({"restaurant_id": rid, "active": True}, {"_id": 0}).sort("sort", 1).limit(500)]
    tables = [t for t in tables if can_see_table(user, t)]
    tids = [t["id"] for t in tables]
    sessions = [s async for s in db.dining_sessions.find({"restaurant_id": rid, "is_open": True, "table_id": {"$in": tids}}, {"_id": 0}).limit(2000)]
    sids = [s["id"] for s in sessions]
    orders, bills, reqs = {}, {}, {}
    async for o in db.orders.find({"session_id": {"$in": sids}}, {"_id": 0, "session_id": 1, "status": 1, "items": 1, "created_at": 1,
                                                                    "eta": 1, "delay": 1, "order_no": 1, "id": 1}).limit(5000):
        orders.setdefault(o["session_id"], []).append(decorate_order(o))
    async for b in db.bills.find({"session_id": {"$in": sids}, "is_current": True}, {"_id": 0, "session_id": 1, "total": 1}).limit(2000):
        bills[b["session_id"]] = b
    async for q in db.service_requests.find({"session_id": {"$in": sids}, "status": {"$in": ["OPEN", "ACKNOWLEDGED"]}}, {"_id": 0}).limit(2000):
        reqs.setdefault(q["session_id"], []).append(q)
    names = {u["id"]: u["name"] async for u in db.users.find({"restaurant_id": rid}, {"_id": 0, "id": 1, "name": 1})}
    out = []
    for t in tables:
        ss = []
        for s in [s for s in sessions if s["table_id"] == t["id"]]:
            os_ = orders.get(s["id"], [])
            b = bills.get(s["id"])
            outstanding = b["total"] if b else compute_totals(
                sum(ln["line_total"] for ln in billable_lines(os_)), r["billing"])["total"]
            counts = {}
            for o in os_:
                counts[o["status"]] = counts.get(o["status"], 0) + 1
            ss.append({**s, "outstanding": outstanding, "order_counts": counts, "delayed": any(o["delayed"] for o in os_),
                       "order_count": sum(v for k, v in counts.items() if k != "CANCELLED"),
                       "flagged": any(ln["unavailable_flag"] and not ln["voided"] for o in os_ for ln in o["items"]),
                       "requests": reqs.get(s["id"], []), "waiter_name": names.get(s.get("waiter_id"))})
        out.append({"id": t["id"], "label": t["label"], "seats": t.get("seats"), "qr_token": t["qr_token"],
                    "assigned_waiter_id": t.get("assigned_waiter_id"), "waiter_name": names.get(t.get("assigned_waiter_id")),
                    "occupancy": "occupied" if ss else "free", "sessions": ss})
    return out


class WalkInIn(BaseModel):
    table_id: str
    customer_phone: Optional[str] = None
    customer_name: Optional[str] = Field(default=None, max_length=60)


@router.post("/staff/sessions")
async def staff_open_session(body: WalkInIn, user=Depends(require("orders.create"))):
    rid = user["restaurant_id"]
    t = await db.tables.find_one({"id": body.table_id, "restaurant_id": rid, "active": True}, {"_id": 0})
    if not t:
        raise HTTPException(404, "Table not found")
    if not can_see_table(user, t):
        raise HTTPException(403, "This table is assigned to another waiter")
    r = await get_restaurant(rid)
    cust = None
    if body.customer_phone:
        phone = norm_phone(body.customer_phone)
        cust = await db.customers.find_one_and_update(
            {"restaurant_id": rid, "phone": phone},
            {"$setOnInsert": {"id": new_id(), "created_at": iso(), "name": body.customer_name or None}},
            upsert=True, projection={"_id": 0}, return_document=ReturnDocument.AFTER)
    s = await open_session(r, t, cust, {"type": "staff", "id": user["id"], "name": user["name"]},
                           label=(body.customer_name or "").strip() or None)
    if s["table_id"] != t["id"]:
        raise HTTPException(409, f"This mobile number already has an open session at {s['table_label']}")
    if not s.get("waiter_id"):
        await db.dining_sessions.update_one({"id": s["id"]}, {"$set": {"waiter_id": user["id"]}})
    await audit(rid, actor(user), "session.opened_by_staff", "session", s["id"], {"table": t["label"]})
    return s


@router.get("/staff/sessions/{sid}")
async def staff_session(sid: str, user=Depends(require("tables.view_assigned", "tables.view_all"))):
    s = await load_session(user, sid)
    r = await get_restaurant(user["restaurant_id"])
    return {**(await session_detail(s, r)), "payee": {"name": r["name"], "upi_vpa": r.get("upi_vpa") or ""}}


@router.post("/staff/sessions/{sid}/cancel-empty")
async def cancel_empty_session(sid: str, user=Depends(require("orders.create"))):
    s = await load_session(user, sid)
    if s["status"] not in OPEN_SESSION_STATES:
        raise HTTPException(400, "Session is already closed")
    if await db.orders.count_documents({"session_id": sid, "status": {"$ne": "CANCELLED"}}):
        raise HTTPException(409, "This session has orders. Generate the bill or ask a manager to close it.")
    await db.dining_sessions.update_one({"id": sid, "is_open": True}, {"$set": {
        "status": "CANCELLED", "is_open": False, "ordering_locked": True, "closed_at": iso(), "updated_at": iso()}})
    await audit(s["restaurant_id"], actor(user), "session.cancelled_empty", "session", sid, {"table": s["table_label"]})
    return {"ok": True}


@router.get("/staff/menu")
async def staff_menu(user=Depends(get_staff)):
    rid = user["restaurant_id"]
    cats = [c async for c in db.categories.find({"restaurant_id": rid, "archived": False}, {"_id": 0}).sort("sort", 1).limit(200)]
    items = [i async for i in db.menu_items.find({"restaurant_id": rid, "archived": False}, {"_id": 0}).sort("sort", 1).limit(1000)]
    return {"categories": cats, "items": items}


@router.post("/staff/sessions/{sid}/orders")
async def staff_order(sid: str, body: OrderIn, user=Depends(require("orders.create"))):
    s = await load_session(user, sid)
    if s["status"] not in OPEN_SESSION_STATES:
        raise HTTPException(400, "Session is closed")
    if s["ordering_locked"]:
        raise HTTPException(409, "Ordering is locked because billing has started. Reopen the session first.")
    r = await get_restaurant(user["restaurant_id"])
    previous = await db.orders.find_one({"restaurant_id": r["id"], "idempotency_key": body.idempotency_key}, {"_id": 0, "id": 1})
    lines = await price_lines(r["id"], body.items)
    o = await create_order(r, s, lines, {"type": "staff", "id": user["id"], "name": user["name"]}, body.idempotency_key)
    if not previous and r.get("kitchen_mode") == "printer":
        try:
            print_order(r["kitchen_printer"], o, r.get("kitchen_printer_width", "80"))
            await db.orders.update_one({"id": o["id"]}, {"$set": {"print_status": "PRINTED", "print_updated_at": iso()}})
            o["print_status"] = "PRINTED"
        except Exception as exc:
            detail = str(exc)[:300]
            await db.orders.update_one({"id": o["id"]}, {"$set": {"print_status": "FAILED", "print_detail": detail, "print_updated_at": iso()}})
            o["print_status"] = "FAILED"
            o["print_detail"] = detail
    await audit(r["id"], actor(user), "order.placed_by_staff", "order", o["id"], {"order_no": o["order_no"], "session": s["label"]})
    return o


@router.post("/staff/orders/{oid}/serve")
async def serve_order(oid: str, user=Depends(require("orders.serve"))):
    o = await load_order(user, oid)
    await load_session(user, o["session_id"])
    items = [{**ln, "status": "SERVED"} if not ln["voided"] else ln for ln in o["items"]]
    upd = await db.orders.find_one_and_update(
        {"id": oid, "status": "READY"},
        {"$set": {"status": "SERVED", "items": items, "timestamps.served": iso(), "served_by": user["id"]}},
        projection={"_id": 0}, return_document=ReturnDocument.AFTER)
    if not upd:
        raise HTTPException(409, "Only orders marked READY by the kitchen can be served")
    await audit(o["restaurant_id"], actor(user), "order.served", "order", oid, {"order_no": o["order_no"]})
    return upd


@router.post("/staff/orders/{oid}/cancel")
async def cancel_order(oid: str, body: ReasonIn, user=Depends(require("orders.create", "orders.cancel"))):
    o = await load_order(user, oid)
    s = await load_session(user, o["session_id"])
    if s["ordering_locked"]:
        raise HTTPException(409, "Billing has started. Reopen the session to change orders.")
    if o["status"] != "PLACED" and "orders.cancel" not in user["perms"]:
        raise HTTPException(403, "Only a manager can cancel an order the kitchen has accepted")
    if o["status"] in ("CANCELLED",):
        raise HTTPException(409, "Order already cancelled")
    await db.orders.update_one({"id": oid}, {"$set": {"status": "CANCELLED", "timestamps.cancelled": iso(),
                                                      "cancel_reason": body.reason, "cancelled_by": user["id"]}})
    await audit(o["restaurant_id"], actor(user), "order.cancelled", "order", oid, {"order_no": o["order_no"]}, body.reason)
    return {"ok": True}


async def maybe_advance_ready(oid):
    o = await db.orders.find_one({"id": oid}, {"_id": 0})
    live = [ln for ln in o["items"] if not ln["voided"]]
    if not live:
        await db.orders.update_one({"id": oid, "status": {"$ne": "CANCELLED"}},
                                   {"$set": {"status": "CANCELLED", "timestamps.cancelled": iso(), "cancel_reason": "All items voided"}})
    elif o["status"] in ("PLACED", "ACCEPTED", "PREPARING") and all(ln["status"] == "READY" for ln in live):
        await db.orders.update_one({"id": oid, "status": o["status"]}, {"$set": {"status": "READY", "timestamps.ready": iso()}})


@router.post("/staff/orders/{oid}/lines/{lid}/void")
async def void_line(oid: str, lid: str, body: ReasonIn, user=Depends(require("orders.create", "orders.cancel"))):
    o = await load_order(user, oid)
    s = await load_session(user, o["session_id"])
    if s["ordering_locked"]:
        raise HTTPException(409, "Billing has started. Reopen the session to change orders.")
    ln = next((x for x in o["items"] if x["line_id"] == lid), None)
    if not ln or ln["voided"]:
        raise HTTPException(404, "Item not found on this order")
    if not (ln["unavailable_flag"] or o["status"] == "PLACED" or "orders.cancel" in user["perms"]):
        raise HTTPException(403, "Only a manager can remove items the kitchen is preparing")
    await db.orders.update_one({"id": oid, "items.line_id": lid},
                               {"$set": {"items.$.voided": True, "items.$.void_reason": body.reason}})
    await maybe_advance_ready(oid)
    still = await db.orders.count_documents({"session_id": s["id"], "items": {"$elemMatch": {"unavailable_flag": True, "voided": False}}})
    if not still:
        await db.service_requests.update_many({"session_id": s["id"], "type": "item_unavailable", "status": {"$ne": "RESOLVED"}},
                                              {"$set": {"status": "RESOLVED", "resolved_by": user["name"]}})
    await audit(o["restaurant_id"], actor(user), "order.line_voided", "order", oid, {"item": ln["name"], "order_no": o["order_no"]}, body.reason)
    return {"ok": True}


@router.post("/staff/sessions/{sid}/bill")
async def staff_bill(sid: str, user=Depends(require("billing.initiate"))):
    s = await load_session(user, sid)
    return await generate_bill(s, await get_restaurant(user["restaurant_id"]), actor(user))


@router.post("/staff/sessions/{sid}/reopen")
async def staff_reopen(sid: str, body: ReasonIn, user=Depends(require("session.reopen"))):
    s = await load_session(user, sid)
    await reopen_session(s, actor(user), body.reason)
    return {"ok": True}


@router.post("/staff/sessions/{sid}/force-close")
async def staff_force_close(sid: str, body: ReasonIn, user=Depends(require("session.force_close"))):
    s = await load_session(user, sid)
    await force_close(s, actor(user), body.reason)
    return {"ok": True}


@router.post("/staff/sessions/{sid}/takeover")
async def staff_takeover(sid: str, user=Depends(require("requests.handle"))):
    s = await load_session(user, sid)
    await db.dining_sessions.update_one({"id": sid}, {"$set": {"waiter_id": user["id"]}})
    await db.bills.update_many({"session_id": sid, "is_current": True}, {"$set": {"waiter_id": user["id"]}})
    await audit(s["restaurant_id"], actor(user), "session.taken_over", "session", sid, {"from": s.get("waiter_id")})
    return {"ok": True}


class DiscountIn(BaseModel):
    type: Literal["percent", "amount"]
    value: float = Field(ge=0)
    reason: str = Field(min_length=3, max_length=200)


@router.post("/staff/bills/{bid}/discount")
async def staff_discount(bid: str, body: DiscountIn, user=Depends(require("discount.apply"))):
    b = await load_bill(user, bid)
    return await apply_discount(b, body.type, body.value, body.reason, actor(user))


class StaffPayIn(BaseModel):
    method: Literal["cash", "card", "upi"]
    amount_tendered: Optional[float] = Field(default=None, ge=0)
    reference: Optional[str] = Field(default=None, max_length=60)
    idempotency_key: str = Field(min_length=8, max_length=64)


@router.post("/staff/bills/{bid}/payments")
async def staff_payment(bid: str, body: StaffPayIn, user=Depends(require("payment.record"))):
    ex = await db.payments.find_one({"idempotency_key": body.idempotency_key, "restaurant_id": user["restaurant_id"]}, {"_id": 0})
    if ex:
        return ex
    b = await load_bill(user, bid)
    if not b["is_current"] or b["status"] != "UNPAID":
        raise HTTPException(409, "This bill is not awaiting payment")
    doc = {"id": new_id(), "restaurant_id": b["restaurant_id"], "bill_id": b["id"], "bill_no": b["bill_no"],
           "session_id": b["session_id"], "customer_id": b.get("customer_id"), "method": body.method,
           "provider": "in_person", "is_sandbox": False, "amount": b["total"], "status": "SUCCESS", "verified": True,
           "verified_at": iso(), "recorded_by": user["id"], "recorded_by_name": user["name"],
           "idempotency_key": body.idempotency_key, "created_at": iso(), "updated_at": iso(), "failure_reason": None}
    if body.method == "cash":
        tendered = rhu((body.amount_tendered or 0) * 100)
        if tendered < b["total"]:
            raise HTTPException(400, "Amount tendered is less than the bill total")
        doc.update({"amount_tendered": tendered, "change_returned": tendered - b["total"]})
    else:
        if not body.reference or len(body.reference.strip()) < 3:
            raise HTTPException(400, "Enter the UPI transaction ID (UTR)" if body.method == "upi"
                                else "Enter the card terminal approval code / reference")
        doc["reference"] = body.reference.strip()
    return await record_success_payment(b, doc, actor(user))


@router.get("/staff/bills/{bid}/pdf")
async def staff_receipt(bid: str, user=Depends(get_staff)):
    b = await load_bill(user, bid)
    if b["status"] not in ("UNPAID", "PAID"):
        raise HTTPException(409, "A PDF is available only for an open or paid bill")
    pdf = build_receipt_pdf(b, await get_restaurant(user["restaurant_id"]))
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{b["bill_no"]}.pdf"'})


@router.post("/staff/bills/{bid}/print")
async def staff_print_bill(bid: str, user=Depends(require("billing.initiate"))):
    b = await load_bill(user, bid)
    if b["status"] not in ("UNPAID", "PAID"):
        raise HTTPException(409, "Only open or paid bills can be printed")
    r = await get_restaurant(user["restaurant_id"])
    printer = r.get("main_bill_printer")
    if not printer:
        raise HTTPException(409, "Configure the main bill printer in Manage → Settings first")
    try:
        print_bill(printer, b, r, int(r.get("bill_printer_width", "80")))
    except Exception as exc:
        raise HTTPException(500, f"Could not print bill: {exc}")
    await audit(r["id"], actor(user), "bill.printed", "bill", bid,
                {"bill_no": b["bill_no"], "printer": printer})
    return {"ok": True, "printer": printer}


@router.get("/staff/requests")
async def staff_requests(user=Depends(require("requests.handle"))):
    rid = user["restaurant_id"]
    tables = {t["id"]: t async for t in db.tables.find({"restaurant_id": rid}, {"_id": 0, "id": 1, "assigned_waiter_id": 1}).limit(500)}
    reqs = [q async for q in db.service_requests.find({"restaurant_id": rid, "status": {"$in": ["OPEN", "ACKNOWLEDGED"]}}, {"_id": 0}).sort("created_at", 1).limit(1000)]
    return [q for q in reqs if q["table_id"] in tables and can_see_table(user, tables[q["table_id"]])]


@router.post("/staff/requests/{qid}/{action}")
async def staff_request_action(qid: str, action: Literal["ack", "resolve"], user=Depends(require("requests.handle"))):
    q = await db.service_requests.find_one({"id": qid, "restaurant_id": user["restaurant_id"]}, {"_id": 0})
    if not q:
        raise HTTPException(404, "Request not found")
    await load_session(user, q["session_id"])
    upd = {"status": "ACKNOWLEDGED", "acknowledged_by": user["name"], "acknowledged_at": iso()} if action == "ack" else \
        {"status": "RESOLVED", "resolved_by": user["name"], "resolved_at": iso()}
    await db.service_requests.update_one({"id": qid}, {"$set": upd})
    return {"ok": True}


@router.get("/staff/me/performance")
async def my_performance(user=Depends(get_staff)):
    r = await get_restaurant(user["restaurant_id"])
    start, end = day_range(None, None, r.get("timezone", "Asia/Kolkata"))
    rep = await sales_report(r, start, end, waiter_id=user["id"])
    open_tables = await db.dining_sessions.count_documents({"restaurant_id": r["id"], "is_open": True, "waiter_id": user["id"]})
    me_row = rep["waiters"][0] if rep["waiters"] else {"bills": 0, "revenue": 0, "orders_entered": 0, "served": 0, "avg_serve_minutes": None}
    return {**me_row, "open_sessions": open_tables}


# ---------------- Kitchen ----------------
@router.get("/kitchen/orders")
async def kitchen_orders(station: Optional[str] = None, user=Depends(require("kitchen.view"))):
    rid = user["restaurant_id"]
    r = await get_restaurant(rid)
    orders = [decorate_order(o) async for o in db.orders.find({"restaurant_id": rid, "status": {"$in": ACTIVE_ORDER_STATES}}, {"_id": 0}).sort("created_at", 1).limit(300)]
    if station:
        orders = [o for o in orders if any(ln["station"] == station and not ln["voided"] for ln in o["items"])]
    return {"orders": orders, "stations": r.get("stations", ["kitchen"]), "mode": r.get("kitchen_mode", "screen"),
            "kitchen_printer_width": r.get("kitchen_printer_width", "80")}


KITCHEN_FLOW = {"ACCEPTED": ["PLACED"], "PREPARING": ["PLACED", "ACCEPTED"], "READY": ["ACCEPTED", "PREPARING"]}
TS_KEY = {"ACCEPTED": "accepted", "PREPARING": "preparing", "READY": "ready"}


class StatusIn(BaseModel):
    status: Literal["ACCEPTED", "PREPARING", "READY"]


@router.post("/kitchen/orders/{oid}/status")
async def kitchen_status(oid: str, body: StatusIn, user=Depends(require("kitchen.update"))):
    o = await load_order(user, oid)
    if o["status"] not in KITCHEN_FLOW[body.status]:
        raise HTTPException(409, f"Cannot move order from {o['status']} to {body.status}")
    if body.status == "READY" and any(ln["unavailable_flag"] and not ln["voided"] for ln in o["items"]):
        raise HTTPException(409, "An item is flagged unavailable. The waiter must resolve it first.")
    target = {"PREPARING": ("PENDING", "PREPARING"), "READY": (None, "READY")}.get(body.status)
    items = o["items"]
    if target:
        items = [{**ln, "status": target[1]} if not ln["voided"] and (target[0] is None or ln["status"] == target[0]) else ln for ln in items]
    sets = {"status": body.status, "items": items, f"timestamps.{TS_KEY[body.status]}": iso()}
    if body.status != "ACCEPTED" and not o["timestamps"].get("accepted"):
        sets["timestamps.accepted"] = iso()
    upd = await db.orders.find_one_and_update({"id": oid, "status": o["status"]}, {"$set": sets},
                                              projection={"_id": 0}, return_document=ReturnDocument.AFTER)
    if not upd:
        raise HTTPException(409, "Order was updated by someone else. Refresh and try again.")
    await audit(o["restaurant_id"], actor(user), f"order.{body.status.lower()}", "order", oid, {"order_no": o["order_no"]})
    return upd


class LineStatusIn(BaseModel):
    status: Literal["PREPARING", "READY"]


@router.post("/kitchen/orders/{oid}/lines/{lid}/status")
async def kitchen_line_status(oid: str, lid: str, body: LineStatusIn, user=Depends(require("kitchen.update"))):
    o = await load_order(user, oid)
    if o["status"] not in ("PLACED", "ACCEPTED", "PREPARING"):
        raise HTTPException(409, "Order is not in preparation")
    ln = next((x for x in o["items"] if x["line_id"] == lid and not x["voided"]), None)
    if not ln:
        raise HTTPException(404, "Item not found")
    if ln["unavailable_flag"]:
        raise HTTPException(409, "Item is flagged unavailable. Waiter must resolve it.")
    await db.orders.update_one({"id": oid, "items.line_id": lid}, {"$set": {"items.$.status": body.status}})
    if o["status"] != "PREPARING":
        await db.orders.update_one({"id": oid, "status": o["status"]}, {"$set": {
            "status": "PREPARING", "timestamps.preparing": iso(), "timestamps.accepted": o["timestamps"].get("accepted") or iso()}})
    await maybe_advance_ready(oid)
    return await db.orders.find_one({"id": oid}, {"_id": 0})


class DelayIn(BaseModel):
    minutes: int = Field(ge=1, le=60)
    note: Optional[str] = Field(default=None, max_length=120)


@router.post("/kitchen/orders/{oid}/delay")
async def kitchen_delay(oid: str, body: DelayIn, user=Depends(require("kitchen.update"))):
    o = await load_order(user, oid)
    if o["status"] not in ("PLACED", "ACCEPTED", "PREPARING"):
        raise HTTPException(409, "Only orders in preparation can be delayed")
    eta = o.get("eta") or {"min": 0, "max": 0}
    eta = {"min": eta["min"] + body.minutes, "max": eta["max"] + body.minutes}
    await db.orders.update_one({"id": oid}, {"$set": {"eta": eta, "delay": {"minutes": body.minutes, "note": body.note,
                                                                           "at": iso(), "by": user["name"]}}})
    await audit(o["restaurant_id"], actor(user), "order.delayed", "order", oid, {"minutes": body.minutes, "note": body.note})
    return {"ok": True}


@router.get("/kitchen/items")
async def kitchen_items(user=Depends(require("menu.availability"))):
    rid = user["restaurant_id"]
    cats = {c["id"]: c["name"] async for c in db.categories.find({"restaurant_id": rid}, {"_id": 0, "id": 1, "name": 1}).limit(200)}
    items = [i async for i in db.menu_items.find({"restaurant_id": rid, "archived": False},
                                                 {"_id": 0, "id": 1, "name": 1, "available": 1, "station": 1, "category_id": 1, "is_veg": 1}).sort("sort", 1).limit(1000)]
    return [{"id": i["id"], "name": i["name"], "available": i["available"], "station": i.get("station"),
             "category": cats.get(i["category_id"]), "is_veg": i.get("is_veg")} for i in items]


class AvailIn(BaseModel):
    available: bool
    reason: Optional[str] = Field(default=None, max_length=120)


async def set_availability(user, item_id, available, reason):
    rid = user["restaurant_id"]
    it = await db.menu_items.find_one({"id": item_id, "restaurant_id": rid}, {"_id": 0})
    if not it:
        raise HTTPException(404, "Item not found")
    if it["available"] == available:
        return {"ok": True, "affected_orders": 0}
    await db.menu_items.update_one({"id": item_id}, {"$set": {"available": available, "updated_at": iso()}})
    await db.availability_log.insert_one({"id": new_id(), "restaurant_id": rid, "item_id": item_id, "item_name": it["name"],
                                          "available": available, "reason": reason, "by": user["name"], "at": iso()})
    await audit(rid, actor(user), "menu.availability", "menu_item", item_id, {"item": it["name"], "available": available}, reason)
    affected = 0
    if not available:
        q = {"restaurant_id": rid, "status": {"$in": ["PLACED", "ACCEPTED", "PREPARING"]},
             "items": {"$elemMatch": {"item_id": item_id, "status": {"$in": ["PENDING", "PREPARING"]}, "voided": False}}}
        hits = [o async for o in db.orders.find(q, {"_id": 0, "id": 1, "session_id": 1, "order_no": 1}).limit(500)]
        if hits:
            await db.orders.update_many({"id": {"$in": [o["id"] for o in hits]}}, {"$set": {"items.$[l].unavailable_flag": True}},
                                        array_filters=[{"l.item_id": item_id, "l.status": {"$in": ["PENDING", "PREPARING"]}, "l.voided": False}])
            sessions = {s["id"]: s async for s in db.dining_sessions.find({"id": {"$in": list({o["session_id"] for o in hits})}}, {"_id": 0})}
            have = {q["session_id"] async for q in db.service_requests.find(
                {"session_id": {"$in": list(sessions)}, "type": "item_unavailable", "status": {"$in": ["OPEN", "ACKNOWLEDGED"]}},
                {"_id": 0, "session_id": 1})}
            notes = {}
            for o in hits:
                notes.setdefault(o["session_id"], []).append(f"#{o['order_no']}")
            docs = [{"id": new_id(), "restaurant_id": rid, "session_id": sid, "table_id": s["table_id"], "table_label": s["table_label"],
                     "session_label": s["label"], "type": "item_unavailable", "status": "OPEN",
                     "note": f"{it['name']} on order {', '.join(notes[sid])}", "created_at": iso(), "acknowledged_by": None,
                     "resolved_by": None, "created_by": {"type": "staff", "id": user["id"]}}
                    for sid, s in sessions.items() if sid not in have]
            if docs:
                await db.service_requests.insert_many(docs)
            affected = len(hits)
    return {"ok": True, "affected_orders": affected}


@router.post("/kitchen/items/{item_id}/availability")
async def kitchen_availability(item_id: str, body: AvailIn, user=Depends(require("menu.availability"))):
    return await set_availability(user, item_id, body.available, body.reason)
