from typing import List, Optional, Literal
from fastapi import HTTPException
from pydantic import BaseModel, Field
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError
from core import (db, new_id, iso, clean, audit, next_seq, compute_totals, compute_eta, order_is_delayed,
                  OPEN_SESSION_STATES)


class OrderItemIn(BaseModel):
    item_id: str
    variant_id: Optional[str] = None
    addon_ids: List[str] = []
    qty: int = Field(ge=1, le=50)
    notes: Optional[str] = Field(default=None, max_length=200)


class OrderIn(BaseModel):
    items: List[OrderItemIn] = Field(min_length=1, max_length=40)
    idempotency_key: str = Field(min_length=8, max_length=64)


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


async def price_lines(rid, items_in: List[OrderItemIn]):
    ids = list({i.item_id for i in items_in})
    menu = {m["id"]: m async for m in db.menu_items.find({"restaurant_id": rid, "id": {"$in": ids}}, {"_id": 0})}
    lines = []
    for it in items_in:
        m = menu.get(it.item_id)
        if not m or m.get("archived"):
            raise HTTPException(400, "One of the items is no longer on the menu")
        if not m.get("available"):
            raise HTTPException(409, f"{m['name']} is currently unavailable")
        unit, variant = m["price"], None
        if m.get("variants"):
            v = next((v for v in m["variants"] if v["id"] == it.variant_id), None)
            if not v:
                raise HTTPException(400, f"Please choose an option for {m['name']}")
            variant = {"id": v["id"], "name": v["name"], "price_delta": v["price_delta"]}
            unit += v["price_delta"]
        if len(set(it.addon_ids)) != len(it.addon_ids):
            raise HTTPException(400, "Duplicate add-on selected")
        addons = []
        for aid in it.addon_ids:
            a = next((a for a in m.get("addons", []) if a["id"] == aid), None)
            if not a:
                raise HTTPException(400, f"Invalid add-on for {m['name']}")
            addons.append({"id": a["id"], "name": a["name"], "price": a["price"]})
            unit += a["price"]
        lines.append({
            "line_id": new_id(), "item_id": m["id"], "name": m["name"], "is_veg": m.get("is_veg", True),
            "station": m.get("station", "kitchen"), "prep_minutes": m.get("prep_minutes"),
            "base_price": m["price"], "variant": variant, "addons": addons, "unit_price": unit,
            "qty": it.qty, "line_total": unit * it.qty, "notes": (it.notes or "").strip(),
            "status": "PENDING", "unavailable_flag": False, "voided": False, "void_reason": None,
        })
    return lines


async def kitchen_load(rid):
    res = [r async for r in db.orders.aggregate([
        {"$match": {"restaurant_id": rid, "status": {"$in": ["PLACED", "ACCEPTED", "PREPARING"]}}},
        {"$unwind": "$items"},
        {"$match": {"items.status": {"$in": ["PENDING", "PREPARING"]}, "items.voided": False}},
        {"$group": {"_id": None, "qty": {"$sum": "$items.qty"}}}])]
    return res[0]["qty"] if res else 0


async def create_order(restaurant, session, lines, placed_by, key):
    rid = restaurant["id"]
    existing = await db.orders.find_one({"restaurant_id": rid, "idempotency_key": key}, {"_id": 0})
    if existing:
        return existing
    eta = compute_eta(lines, await kitchen_load(rid), restaurant.get("kitchen_capacity", 4))
    order = {
        "id": new_id(), "restaurant_id": rid, "outlet_id": session["outlet_id"], "table_id": session["table_id"],
        "table_label": session["table_label"], "session_id": session["id"], "session_label": session["label"],
        "order_no": await next_seq(rid, "order"), "items": lines, "status": "PLACED", "placed_by": placed_by,
        "eta": eta, "delay": None, "created_at": iso(), "timestamps": {"placed": iso()}, "idempotency_key": key,
    }
    try:
        await db.orders.insert_one(order)
    except DuplicateKeyError:
        return await db.orders.find_one({"restaurant_id": rid, "idempotency_key": key}, {"_id": 0})
    await db.dining_sessions.update_one({"id": session["id"]}, {"$set": {"updated_at": iso()}})
    return clean(order)


async def join_session(session, customer):
    if customer and customer["id"] not in session.get("customer_ids", []):
        session = await db.dining_sessions.find_one_and_update(
            {"id": session["id"]}, {"$addToSet": {"customer_ids": customer["id"]}, "$set": {"updated_at": iso()}},
            projection={"_id": 0}, return_document=ReturnDocument.AFTER)
    return session


async def open_session(restaurant, table, customer, created_by, label=None):
    """One open session per table: every guest at the table shares one running bill until it is settled."""
    rid = restaurant["id"]
    if customer:
        mine = await db.dining_sessions.find_one({"restaurant_id": rid, "customer_ids": customer["id"], "is_open": True}, {"_id": 0})
        if mine:
            return mine
    ex = await db.dining_sessions.find_one({"table_id": table["id"], "is_open": True}, {"_id": 0})
    if ex:
        return await join_session(ex, customer)
    no = await next_seq(rid, "session")
    phone = customer["phone"] if customer else None
    doc = {
        "id": new_id(), "restaurant_id": rid, "outlet_id": table["outlet_id"], "table_id": table["id"],
        "table_label": table["label"], "customer_id": customer["id"] if customer else None,
        "customer_ids": [customer["id"]] if customer else [],
        "customer_phone": phone, "customer_name": (customer or {}).get("name") or None,
        "label": label or (customer or {}).get("name") or f"Table {table['label']}",
        "session_no": no, "status": "ACTIVE", "is_open": True, "ordering_locked": False,
        "waiter_id": table.get("assigned_waiter_id"), "created_by": created_by,
        "created_at": iso(), "updated_at": iso(), "bill_requested_at": None, "closed_at": None,
    }
    try:
        await db.dining_sessions.insert_one(doc)
    except DuplicateKeyError:
        ex = await db.dining_sessions.find_one({"table_id": table["id"], "is_open": True}, {"_id": 0})
        return await join_session(ex, customer)
    return clean(doc)


def billable_lines(orders):
    out = []
    for o in orders:
        if o["status"] == "CANCELLED":
            continue
        for ln in o["items"]:
            if not ln["voided"]:
                out.append({**ln, "order_no": o["order_no"], "order_id": o["id"]})
    return out


def decorate_order(o):
    o["delayed"] = order_is_delayed(o)
    return o


async def session_detail(session, restaurant):
    sid = session["id"]
    orders = [decorate_order(o) async for o in db.orders.find({"session_id": sid}, {"_id": 0}).sort("created_at", 1).limit(500)]
    bill = await db.bills.find_one({"session_id": sid, "is_current": True}, {"_id": 0})
    if not bill and not session["is_open"]:
        bill = await db.bills.find_one({"session_id": sid, "status": {"$ne": "VOID"}}, {"_id": 0},
                                       sort=[("created_at", -1)])
    lines = billable_lines(orders)
    running = compute_totals(sum(ln["line_total"] for ln in lines), restaurant["billing"],
                             bill.get("discount") if bill else None)
    payments = [p async for p in db.payments.find({"session_id": sid}, {"_id": 0}).sort("created_at", -1).limit(100)]
    requests = [r async for r in db.service_requests.find({"session_id": sid}, {"_id": 0}).sort("created_at", -1).limit(100)]
    return {"session": session, "orders": orders, "running_bill": running, "bill": bill,
            "kitchen_mode": restaurant.get("kitchen_mode", "screen"),
            "payments": payments, "requests": requests}


async def create_request(session, rtype, actor, note=None):
    ex = await db.service_requests.find_one(
        {"session_id": session["id"], "type": rtype, "status": {"$in": ["OPEN", "ACKNOWLEDGED"]}}, {"_id": 0})
    if ex:
        return ex
    doc = {"id": new_id(), "restaurant_id": session["restaurant_id"], "session_id": session["id"],
           "table_id": session["table_id"], "table_label": session["table_label"], "session_label": session["label"],
           "type": rtype, "status": "OPEN", "note": note, "created_at": iso(), "acknowledged_by": None,
           "resolved_by": None, "created_by": actor}
    await db.service_requests.insert_one(doc)
    return clean(doc)


async def generate_bill(session, restaurant, actor):
    if session["status"] not in OPEN_SESSION_STATES:
        raise HTTPException(400, "Session is closed")
    cur = await db.bills.find_one({"session_id": session["id"], "is_current": True}, {"_id": 0})
    if cur:
        return cur
    orders = [o async for o in db.orders.find({"session_id": session["id"]}, {"_id": 0})]
    lines = billable_lines(orders)
    if not lines:
        raise HTTPException(400, "Nothing to bill yet")
    if any(ln["unavailable_flag"] for ln in lines):
        raise HTTPException(409, "Resolve unavailable items before billing")
    pending = [o["order_no"] for o in orders if o["status"] in ("PLACED", "ACCEPTED", "PREPARING", "READY")]
    if pending and restaurant.get("kitchen_mode", "screen") != "printer":
        raise HTTPException(409, f"Order(s) #{', #'.join(map(str, pending))} not served yet. Mark served or cancel before billing.")
    rid = restaurant["id"]
    totals = compute_totals(sum(ln["line_total"] for ln in lines), restaurant["billing"])
    seq = await next_seq(rid, "bill")
    bill = {
        "id": new_id(), "restaurant_id": rid, "outlet_id": session["outlet_id"], "session_id": session["id"],
        "table_id": session["table_id"], "table_label": session["table_label"], "session_label": session["label"],
        "customer_id": session["customer_id"], "customer_ids": session.get("customer_ids", []), "customer_phone": session["customer_phone"],
        "waiter_id": session.get("waiter_id"), "bill_no": f"{restaurant.get('bill_prefix', 'AB')}-{seq:05d}",
        "lines": [{k: ln[k] for k in ("line_id", "order_no", "name", "variant", "addons", "unit_price", "qty",
                                      "line_total", "is_veg")} for ln in lines],
        **totals, "discount": None, "discount_reason": None, "billing_config": restaurant["billing"],
        "status": "UNPAID", "is_current": True, "created_at": iso(), "created_by": actor.get("name"),
        "paid_at": None, "payment": None,
    }
    try:
        await db.bills.insert_one(bill)
    except DuplicateKeyError:
        return await db.bills.find_one({"session_id": session["id"], "is_current": True}, {"_id": 0})
    await db.dining_sessions.update_one({"id": session["id"]},
                                        {"$set": {"status": "BILLING", "ordering_locked": True, "updated_at": iso()}})
    await db.service_requests.update_many({"session_id": session["id"], "type": "bill", "status": {"$ne": "RESOLVED"}},
                                          {"$set": {"status": "RESOLVED", "resolved_by": actor.get("name")}})
    await audit(rid, actor, "bill.generated", "bill", bill["id"], {"bill_no": bill["bill_no"], "total": bill["total"]})
    return clean(bill)


async def cancel_pending_payments(bill_id, reason):
    await db.payments.update_many({"bill_id": bill_id, "status": "PENDING"},
                                  {"$set": {"status": "CANCELLED", "failure_reason": reason, "updated_at": iso()}})


async def mark_bill_paid(bill, payment, actor):
    paid = await db.bills.find_one_and_update(
        {"id": bill["id"], "status": "UNPAID"},
        {"$set": {"status": "PAID", "paid_at": iso(), "payment": {
            "id": payment["id"], "method": payment["method"], "amount": payment["amount"],
            "provider_ref": payment.get("provider_ref"), "reference": payment.get("reference"),
            "verified": True}}},
        projection={"_id": 0}, return_document=ReturnDocument.AFTER)
    if not paid:
        return None
    await cancel_pending_payments(bill["id"], "Bill settled by another payment")
    restaurant = await db.restaurants.find_one({"id": bill["restaurant_id"]}, {"_id": 0, "kitchen_mode": 1})
    if restaurant and restaurant.get("kitchen_mode") == "printer":
        # There is no digital kitchen status flow in printer mode. Close out the
        # order statuses when the table is settled so they do not remain active.
        await db.orders.update_many(
            {"session_id": bill["session_id"], "status": {"$in": ["PLACED", "ACCEPTED", "PREPARING", "READY"]}},
            {"$set": {"status": "SERVED", "timestamps.served": iso(), "served_by": actor.get("id"),
                      "items.$[line].status": "SERVED"}},
            array_filters=[{"line.voided": False}],
        )
    await db.dining_sessions.update_one(
        {"id": bill["session_id"]},
        {"$set": {"status": "CLOSED", "is_open": False, "ordering_locked": True, "closed_at": iso(), "updated_at": iso()}})
    await db.service_requests.update_many({"session_id": bill["session_id"], "status": {"$ne": "RESOLVED"}},
                                          {"$set": {"status": "RESOLVED", "resolved_by": "system"}})
    await audit(bill["restaurant_id"], actor, "bill.paid", "bill", bill["id"],
                {"bill_no": bill["bill_no"], "method": payment["method"], "amount": payment["amount"]})
    return paid


async def record_success_payment(bill, payment_doc, actor):
    """Inserts a verified SUCCESS payment. Unique index (bill_id, status=SUCCESS) blocks duplicate settlement."""
    if bill["status"] != "UNPAID":
        raise HTTPException(409, "Bill is already settled")
    try:
        await db.payments.insert_one(payment_doc)
    except DuplicateKeyError:
        ex = await db.payments.find_one({"idempotency_key": payment_doc.get("idempotency_key")}, {"_id": 0})
        if ex:
            return ex
        raise HTTPException(409, "Bill is already settled")
    await mark_bill_paid(bill, payment_doc, actor)
    return clean(payment_doc)


async def reopen_session(session, actor, reason):
    if session["status"] not in OPEN_SESSION_STATES:
        raise HTTPException(400, "Closed sessions cannot be reopened")
    cur = await db.bills.find_one({"session_id": session["id"], "is_current": True}, {"_id": 0})
    if cur and cur["status"] == "PAID":
        raise HTTPException(400, "Bill already paid")
    if cur:
        await db.bills.update_one({"id": cur["id"]}, {"$set": {"is_current": False, "status": "VOID",
                                                               "void_reason": reason, "voided_at": iso()}})
        await cancel_pending_payments(cur["id"], "Bill voided on reopen")
    await db.dining_sessions.update_one({"id": session["id"]},
                                        {"$set": {"status": "ACTIVE", "ordering_locked": False, "updated_at": iso()}})
    await audit(session["restaurant_id"], actor, "session.reopened", "session", session["id"],
                {"voided_bill": cur["bill_no"] if cur else None}, reason)


async def force_close(session, actor, reason):
    if session["status"] not in OPEN_SESSION_STATES:
        raise HTTPException(400, "Session already closed")
    cur = await db.bills.find_one({"session_id": session["id"], "is_current": True}, {"_id": 0})
    if cur and cur["status"] == "UNPAID":
        await db.bills.update_one({"id": cur["id"]}, {"$set": {"status": "CLOSED_UNPAID", "closure_reason": reason}})
        await cancel_pending_payments(cur["id"], "Session closed by exception")
    await db.orders.update_many({"session_id": session["id"], "status": {"$in": ["PLACED", "ACCEPTED", "PREPARING", "READY"]}},
                                {"$set": {"status": "CANCELLED", "timestamps.cancelled": iso(),
                                          "cancel_reason": f"Session closed by exception: {reason}"}})
    await db.dining_sessions.update_one(
        {"id": session["id"]},
        {"$set": {"status": "CLOSED_EXCEPTION", "is_open": False, "ordering_locked": True, "closed_at": iso(),
                  "closure_reason": reason, "updated_at": iso()}})
    await db.service_requests.update_many({"session_id": session["id"], "status": {"$ne": "RESOLVED"}},
                                          {"$set": {"status": "RESOLVED", "resolved_by": actor.get("name")}})
    await audit(session["restaurant_id"], actor, "session.force_closed", "session", session["id"],
                {"bill_no": cur["bill_no"] if cur else None}, reason)


async def apply_discount(bill, dtype: Literal["percent", "amount"], value, reason, actor):
    if bill["status"] != "UNPAID":
        raise HTTPException(400, "Discount can only be applied to unpaid bills")
    if dtype == "percent" and not (0 <= value <= 100):
        raise HTTPException(400, "Percent must be between 0 and 100")
    discount = {"type": dtype, "value": value} if value > 0 else None
    totals = compute_totals(bill["subtotal"], bill["billing_config"], discount)
    await cancel_pending_payments(bill["id"], "Bill amount changed")
    await db.bills.update_one({"id": bill["id"]}, {"$set": {**totals, "discount": discount, "discount_reason": reason}})
    await audit(bill["restaurant_id"], actor, "bill.discount", "bill", bill["id"],
                {"bill_no": bill["bill_no"], "discount": discount, "new_total": totals["total"]}, reason)
    return await db.bills.find_one({"id": bill["id"]}, {"_id": 0})
