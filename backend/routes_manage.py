import csv
import io
import re
import secrets
from datetime import datetime
from typing import List, Optional, Literal
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError
from core import (db, new_id, iso, now, clean, audit, hash_password, require, get_restaurant, rhu, compute_totals,
                  ALL_PERMS, ROLE_PERMS, ROLES)
from services import billable_lines
from reports import sales_report, day_range, staff_names
from routes_staff import set_availability, actor
from providers import get_sms_provider
from print_bridge import bridge_status, queue_kitchen_test, queue_bill_test

router = APIRouter(prefix="/api/manage")


@router.get("/dashboard")
async def dashboard(date_from: Optional[str] = None, date_to: Optional[str] = None, user=Depends(require("reports.view"))):
    r = await get_restaurant(user["restaurant_id"])
    start, end = day_range(date_from, date_to, r.get("timezone", "Asia/Kolkata"))
    rep = await sales_report(r, start, end)
    rid = r["id"]
    open_sessions = [s async for s in db.dining_sessions.find({"restaurant_id": rid, "is_open": True}, {"_id": 0, "id": 1, "table_id": 1}).limit(500)]
    sids = [s["id"] for s in open_sessions]
    bills = {b["session_id"]: b["total"] async for b in db.bills.find(
        {"session_id": {"$in": sids}, "is_current": True}, {"_id": 0, "session_id": 1, "total": 1})}
    outstanding = sum(bills.values())
    by_session = {}
    async for o in db.orders.find({"session_id": {"$in": [s for s in sids if s not in bills]}},
                                  {"_id": 0, "session_id": 1, "status": 1, "order_no": 1, "id": 1, "items": 1}).limit(5000):
        by_session.setdefault(o["session_id"], []).append(o)
    for orders in by_session.values():
        outstanding += compute_totals(sum(ln["line_total"] for ln in billable_lines(orders)), r["billing"])["total"]
    active_orders = await db.orders.count_documents({"restaurant_id": rid, "status": {"$in": ["PLACED", "ACCEPTED", "PREPARING", "READY"]}})
    tables_total = await db.tables.count_documents({"restaurant_id": rid, "active": True})
    occupied = len({s["table_id"] for s in open_sessions})
    return {**rep, "open_sessions": len(open_sessions), "outstanding": outstanding, "active_orders": active_orders,
            "tables_total": tables_total, "tables_occupied": occupied, "range": {"start": start, "end": end}}


@router.get("/bills")
async def list_bills(status: Optional[str] = None, date_from: Optional[str] = None, date_to: Optional[str] = None,
                     user=Depends(require("reports.view"))):
    r = await get_restaurant(user["restaurant_id"])
    q = {"restaurant_id": r["id"]}
    if status:
        q["status"] = status
    if date_from:
        start, end = day_range(date_from, date_to, r.get("timezone", "Asia/Kolkata"))
        q["created_at"] = {"$gte": start, "$lt": end}
    names = await staff_names(r["id"])
    bills = [b async for b in db.bills.find(q, {"_id": 0}).sort("created_at", -1).limit(300)]
    for b in bills:
        b["waiter_name"] = names.get(b.get("waiter_id"))
    return bills


@router.get("/sessions")
async def list_sessions(state: Literal["open", "closed"] = "open", user=Depends(require("tables.view_all"))):
    rid = user["restaurant_id"]
    names = await staff_names(rid)
    q = {"restaurant_id": rid, "is_open": state == "open"}
    sessions = [s async for s in db.dining_sessions.find(q, {"_id": 0}).sort("updated_at", -1).limit(200)]
    counts = {c["_id"]: c["n"] async for c in db.orders.aggregate([
        {"$match": {"session_id": {"$in": [s["id"] for s in sessions]}, "status": {"$ne": "CANCELLED"}}},
        {"$group": {"_id": "$session_id", "n": {"$sum": 1}}}])}
    for s in sessions:
        s["waiter_name"] = names.get(s.get("waiter_id"))
        s["orders_count"] = counts.get(s["id"], 0)
    return sessions


@router.get("/orders")
async def list_orders(status: Optional[str] = None, user=Depends(require("reports.view"))):
    q = {"restaurant_id": user["restaurant_id"]}
    if status:
        q["status"] = status
    return [o async for o in db.orders.find(q, {"_id": 0}).sort("created_at", -1).limit(300)]


@router.get("/payments")
async def list_payments(status: Optional[str] = None, user=Depends(require("reports.view"))):
    q = {"restaurant_id": user["restaurant_id"]}
    if status:
        q["status"] = status
    return [p async for p in db.payments.find(q, {"_id": 0}).sort("created_at", -1).limit(300)]


@router.post("/payments/{pid}/reconcile")
async def reconcile(pid: str, user=Depends(require("reports.view"))):
    p = await db.payments.find_one({"id": pid, "restaurant_id": user["restaurant_id"]}, {"_id": 0})
    if not p:
        raise HTTPException(404, "Payment not found")
    if p["status"] == "PENDING" and p.get("expires_at") and p["expires_at"] < iso():
        await db.payments.update_one({"id": pid, "status": "PENDING"}, {"$set": {"status": "EXPIRED", "failure_reason": "No confirmation from provider before expiry"}})
        await db.dining_sessions.update_one({"id": p["session_id"], "status": "PAYMENT_PENDING"}, {"$set": {"status": "BILLING"}})
        await audit(p["restaurant_id"], actor(user), "payment.reconciled_expired", "payment", pid)
    return await db.payments.find_one({"id": pid}, {"_id": 0})


@router.get("/audit")
async def audit_logs(entity: Optional[str] = None, limit: int = 200, user=Depends(require("audit.view"))):
    q = {"restaurant_id": user["restaurant_id"]}
    if entity:
        q["entity"] = entity
    return [a async for a in db.audit_logs.find(q, {"_id": 0}).sort("created_at", -1).limit(min(limit, 500))]


@router.get("/reports/sales.csv")
async def sales_csv(date_from: Optional[str] = None, date_to: Optional[str] = None, user=Depends(require("reports.view"))):
    r = await get_restaurant(user["restaurant_id"])
    start, end = day_range(date_from, date_to, r.get("timezone", "Asia/Kolkata"))
    names = await staff_names(r["id"])
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["bill_no", "paid_at", "table", "waiter", "subtotal", "discount", "service_charge", "tax", "round_off", "total", "method", "reference"])
    async for b in db.bills.find({"restaurant_id": r["id"], "status": "PAID", "paid_at": {"$gte": start, "$lt": end}}, {"_id": 0}).sort("paid_at", 1).limit(50000):
        p = b.get("payment") or {}
        w.writerow([b["bill_no"], b["paid_at"], b["table_label"], names.get(b.get("waiter_id"), ""), b["subtotal"] / 100,
                    b["discount_amount"] / 100, b["service_charge"] / 100, sum(t["amount"] for t in b["taxes"]) / 100,
                    b["round_off"] / 100, b["total"] / 100, p.get("method"), p.get("provider_ref") or p.get("reference") or ""])
    await audit(r["id"], actor(user), "report.exported", "report", "sales", {"from": start, "to": end})
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="sales.csv"'})


# ---------------- Menu ----------------
@router.get("/menu")
async def manage_menu(user=Depends(require("menu.manage"))):
    rid = user["restaurant_id"]
    cats = [c async for c in db.categories.find({"restaurant_id": rid}, {"_id": 0}).sort("sort", 1).limit(200)]
    items = [i async for i in db.menu_items.find({"restaurant_id": rid}, {"_id": 0}).sort("sort", 1).limit(1000)]
    return {"categories": cats, "items": items, "stations": (await get_restaurant(rid)).get("stations", [])}


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    sort: int = 0
    archived: bool = False


@router.post("/categories")
async def create_category(body: CategoryIn, user=Depends(require("menu.manage"))):
    doc = {"id": new_id(), "restaurant_id": user["restaurant_id"], **body.model_dump(), "created_at": iso()}
    await db.categories.insert_one(doc)
    await audit(user["restaurant_id"], actor(user), "menu.category_created", "category", doc["id"], {"name": body.name})
    return clean(doc)


@router.put("/categories/{cid}")
async def update_category(cid: str, body: CategoryIn, user=Depends(require("menu.manage"))):
    res = await db.categories.update_one({"id": cid, "restaurant_id": user["restaurant_id"]}, {"$set": body.model_dump()})
    if not res.matched_count:
        raise HTTPException(404, "Category not found")
    await audit(user["restaurant_id"], actor(user), "menu.category_updated", "category", cid, body.model_dump())
    return await db.categories.find_one({"id": cid}, {"_id": 0})


class VariantIn(BaseModel):
    id: Optional[str] = None
    name: str = Field(min_length=1, max_length=40)
    price_delta: float = 0


class AddonIn(BaseModel):
    id: Optional[str] = None
    name: str = Field(min_length=1, max_length=40)
    price: float = Field(ge=0)


class ItemIn(BaseModel):
    category_id: str
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=300)
    price: float = Field(ge=0, le=100000, description="Rupees")
    image_url: str = ""
    is_veg: bool = True
    allergens: List[str] = []
    dietary: List[str] = []
    variants: List[VariantIn] = []
    addons: List[AddonIn] = []
    prep_minutes: Optional[int] = Field(default=10, ge=0, le=180)
    station: str = "kitchen"
    sort: int = 0


async def item_doc(body: ItemIn, rid):
    if not await db.categories.find_one({"id": body.category_id, "restaurant_id": rid}):
        raise HTTPException(400, "Invalid category")
    d = body.model_dump()
    d["price"] = rhu(body.price * 100)
    d["variants"] = [{"id": v.id or new_id(), "name": v.name, "price_delta": rhu(v.price_delta * 100)} for v in body.variants]
    d["addons"] = [{"id": a.id or new_id(), "name": a.name, "price": rhu(a.price * 100)} for a in body.addons]
    d["allergens"] = [x.strip() for x in body.allergens if x.strip()]
    d["dietary"] = [x.strip() for x in body.dietary if x.strip()]
    return d


@router.post("/items")
async def create_item(body: ItemIn, user=Depends(require("menu.manage"))):
    rid = user["restaurant_id"]
    doc = {"id": new_id(), "restaurant_id": rid, **(await item_doc(body, rid)), "available": True, "archived": False,
           "created_at": iso(), "updated_at": iso()}
    await db.menu_items.insert_one(doc)
    await audit(rid, actor(user), "menu.item_created", "menu_item", doc["id"], {"name": body.name, "price": doc["price"]})
    return clean(doc)


@router.put("/items/{iid}")
async def update_item(iid: str, body: ItemIn, user=Depends(require("menu.manage"))):
    rid = user["restaurant_id"]
    old = await db.menu_items.find_one({"id": iid, "restaurant_id": rid}, {"_id": 0})
    if not old:
        raise HTTPException(404, "Item not found")
    d = await item_doc(body, rid)
    await db.menu_items.update_one({"id": iid}, {"$set": {**d, "updated_at": iso()}})
    await audit(rid, actor(user), "menu.item_updated", "menu_item", iid, {"name": body.name, "old_price": old["price"], "new_price": d["price"]})
    return await db.menu_items.find_one({"id": iid}, {"_id": 0})


class ArchiveIn(BaseModel):
    archived: bool


@router.post("/items/{iid}/archive")
async def archive_item(iid: str, body: ArchiveIn, user=Depends(require("menu.manage"))):
    res = await db.menu_items.update_one({"id": iid, "restaurant_id": user["restaurant_id"]}, {"$set": {"archived": body.archived}})
    if not res.matched_count:
        raise HTTPException(404, "Item not found")
    await audit(user["restaurant_id"], actor(user), "menu.item_archived" if body.archived else "menu.item_restored", "menu_item", iid)
    return {"ok": True}


class AvailIn(BaseModel):
    available: bool
    reason: Optional[str] = None


@router.post("/items/{iid}/availability")
async def manage_availability(iid: str, body: AvailIn, user=Depends(require("menu.manage"))):
    return await set_availability(user, iid, body.available, body.reason)


@router.get("/items/{iid}/availability-history")
async def availability_history(iid: str, user=Depends(require("menu.manage"))):
    return [a async for a in db.availability_log.find({"item_id": iid, "restaurant_id": user["restaurant_id"]}, {"_id": 0}).sort("at", -1).limit(50)]


# ---------------- Tables ----------------
@router.get("/tables")
async def manage_tables(user=Depends(require("tables.manage"))):
    names = await staff_names(user["restaurant_id"])
    tables = [t async for t in db.tables.find({"restaurant_id": user["restaurant_id"]}, {"_id": 0}).sort("sort", 1).limit(500)]
    for t in tables:
        t["waiter_name"] = names.get(t.get("assigned_waiter_id"))
    return tables


class TableIn(BaseModel):
    label: str = Field(min_length=1, max_length=20)
    seats: int = Field(default=4, ge=1, le=30)
    active: bool = True
    sort: int = 0


@router.post("/tables")
async def create_table(body: TableIn, user=Depends(require("tables.manage"))):
    rid = user["restaurant_id"]
    outlet = await db.outlets.find_one({"restaurant_id": rid}, {"_id": 0})
    doc = {"id": new_id(), "restaurant_id": rid, "outlet_id": outlet["id"], **body.model_dump(),
           "qr_token": secrets.token_urlsafe(12), "assigned_waiter_id": None, "created_at": iso()}
    await db.tables.insert_one(doc)
    await audit(rid, actor(user), "table.created", "table", doc["id"], {"label": body.label})
    return clean(doc)


@router.put("/tables/{tid}")
async def update_table(tid: str, body: TableIn, user=Depends(require("tables.manage"))):
    res = await db.tables.update_one({"id": tid, "restaurant_id": user["restaurant_id"]}, {"$set": body.model_dump()})
    if not res.matched_count:
        raise HTTPException(404, "Table not found")
    await audit(user["restaurant_id"], actor(user), "table.updated", "table", tid, body.model_dump())
    return await db.tables.find_one({"id": tid}, {"_id": 0})


class AssignIn(BaseModel):
    waiter_id: Optional[str] = None


@router.post("/tables/{tid}/assign")
async def assign_table(tid: str, body: AssignIn, user=Depends(require("tables.manage"))):
    rid = user["restaurant_id"]
    if body.waiter_id and not await db.users.find_one({"id": body.waiter_id, "restaurant_id": rid, "active": True}):
        raise HTTPException(400, "Invalid staff member")
    res = await db.tables.update_one({"id": tid, "restaurant_id": rid}, {"$set": {"assigned_waiter_id": body.waiter_id}})
    if not res.matched_count:
        raise HTTPException(404, "Table not found")
    await db.dining_sessions.update_many({"table_id": tid, "is_open": True}, {"$set": {"waiter_id": body.waiter_id}})
    await audit(rid, actor(user), "table.assigned", "table", tid, {"waiter_id": body.waiter_id})
    return {"ok": True}


@router.post("/tables/{tid}/regenerate-qr")
async def regen_qr(tid: str, user=Depends(require("tables.manage"))):
    token = secrets.token_urlsafe(12)
    res = await db.tables.update_one({"id": tid, "restaurant_id": user["restaurant_id"]}, {"$set": {"qr_token": token}})
    if not res.matched_count:
        raise HTTPException(404, "Table not found")
    await audit(user["restaurant_id"], actor(user), "table.qr_regenerated", "table", tid)
    return {"qr_token": token}


# ---------------- Staff ----------------
@router.get("/permissions")
async def permissions(user=Depends(require("staff.manage"))):
    return {"all": ALL_PERMS, "roles": ROLE_PERMS}


@router.get("/staff")
async def list_staff(user=Depends(require("staff.manage", "tables.manage"))):
    from core import effective_perms
    out = []
    async for u in db.users.find({"restaurant_id": user["restaurant_id"]}, {"_id": 0, "password_hash": 0}).sort("name", 1).limit(500):
        u["perms"] = effective_perms(u)
        out.append(u)
    return out


class StaffIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    email: str = Field(min_length=5, max_length=120)
    password: str = Field(min_length=8, max_length=64)
    role: Literal["admin", "manager", "waiter", "kitchen"]
    phone: Optional[str] = None


def guard_role(user, role, extra=()):
    if user["role"] != "admin" and (role == "admin" or "settings.manage" in extra):
        raise HTTPException(403, "Only an administrator can grant admin access")


@router.post("/staff")
async def create_staff(body: StaffIn, user=Depends(require("staff.manage"))):
    guard_role(user, body.role)
    doc = {"id": new_id(), "restaurant_id": user["restaurant_id"], "name": body.name.strip(), "email": body.email.strip().lower(),
           "phone": body.phone, "role": body.role, "password_hash": hash_password(body.password), "active": True,
           "extra_perms": [], "revoked_perms": [], "created_at": iso()}
    try:
        await db.users.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(409, "A staff account with this email already exists")
    await audit(user["restaurant_id"], actor(user), "staff.created", "user", doc["id"], {"name": doc["name"], "role": body.role})
    return clean(doc)


class StaffUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    role: Literal["admin", "manager", "waiter", "kitchen"]
    active: bool
    phone: Optional[str] = None
    extra_perms: List[str] = []
    revoked_perms: List[str] = []


@router.put("/staff/{uid}")
async def update_staff(uid: str, body: StaffUpdate, user=Depends(require("staff.manage"))):
    target = await db.users.find_one({"id": uid, "restaurant_id": user["restaurant_id"]}, {"_id": 0})
    if not target:
        raise HTTPException(404, "Staff not found")
    if target["role"] == "admin" and user["role"] != "admin":
        raise HTTPException(403, "Only an administrator can edit an administrator")
    guard_role(user, body.role, body.extra_perms)
    if uid == user["id"] and (body.role != target["role"] or not body.active):
        raise HTTPException(400, "You cannot change your own role or deactivate yourself")
    bad = [p for p in body.extra_perms + body.revoked_perms if p not in ALL_PERMS]
    if bad:
        raise HTTPException(400, f"Unknown permissions: {bad}")
    await db.users.update_one({"id": uid}, {"$set": body.model_dump()})
    await audit(user["restaurant_id"], actor(user), "staff.updated", "user", uid, body.model_dump())
    return {"ok": True}


class ResetPwIn(BaseModel):
    password: str = Field(min_length=8, max_length=64)


@router.post("/staff/{uid}/reset-password")
async def reset_staff_pw(uid: str, body: ResetPwIn, user=Depends(require("staff.manage"))):
    target = await db.users.find_one({"id": uid, "restaurant_id": user["restaurant_id"]}, {"_id": 0})
    if not target:
        raise HTTPException(404, "Staff not found")
    if target["role"] == "admin" and user["role"] != "admin":
        raise HTTPException(403, "Only an administrator can reset an administrator's password")
    await db.users.update_one({"id": uid}, {"$set": {"password_hash": hash_password(body.password)}})
    await audit(user["restaurant_id"], actor(user), "staff.password_reset", "user", uid)
    return {"ok": True}


# ---------------- Settings ----------------
class TaxIn(BaseModel):
    name: str = Field(min_length=1, max_length=20)
    rate: float = Field(ge=0, le=28)


class BillingIn(BaseModel):
    taxes: List[TaxIn] = []
    service_charge_pct: float = Field(default=0, ge=0, le=20)
    rounding: Literal["nearest_rupee", "none"] = "nearest_rupee"


class SettingsIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    tagline: str = ""
    address: str = ""
    phone: str = ""
    email: str = ""
    gstin: str = ""
    fssai: str = ""
    upi_vpa: str = ""
    bill_prefix: str = Field(default="AB", min_length=1, max_length=6)
    timezone: str = "Asia/Kolkata"
    kitchen_capacity: int = Field(default=4, ge=1, le=50)
    kitchen_mode: Literal["screen", "printer"] = "screen"
    kitchen_printer: str = Field(default="", max_length=200)
    kitchen_printer_width: Literal["58", "80"] = "80"
    main_bill_printer: str = Field(default="", max_length=200)
    bill_printer_width: Literal["58", "80"] = "80"
    ordering_enabled: bool = True
    stations: List[str] = ["kitchen"]
    opening_hours: str = ""
    receipt_footer: str = ""
    billing: BillingIn


class OrderingIn(BaseModel):
    enabled: Optional[bool] = None
    otp_required: Optional[bool] = None


def ordering_state(r):
    return {"enabled": bool(r.get("ordering_enabled")), "otp_required": r.get("otp_required", True), "sms_ready": sms_ready()}


@router.get("/ordering")
async def get_ordering(user=Depends(require("tables.manage", "settings.manage"))):
    return ordering_state(await get_restaurant(user["restaurant_id"]))


@router.post("/ordering")
async def set_ordering(body: OrderingIn, user=Depends(require("tables.manage", "settings.manage"))):
    r = await get_restaurant(user["restaurant_id"])
    enabled = r.get("ordering_enabled", False) if body.enabled is None else body.enabled
    otp = r.get("otp_required", True) if body.otp_required is None else body.otp_required
    if enabled and otp and not sms_ready():
        raise HTTPException(400, "OTP needs an SMS provider. Turn OTP off to let guests order with just their mobile number.")
    await db.restaurants.update_one({"id": r["id"]}, {"$set": {"ordering_enabled": enabled, "otp_required": otp, "updated_at": iso()}})
    await audit(r["id"], actor(user), "settings.customer_ordering", "restaurant", r["id"], {"enabled": enabled, "otp_required": otp})
    return ordering_state(await get_restaurant(r["id"]))


@router.get("/settings")
async def get_settings(user=Depends(require("settings.manage", "reports.view"))):
    r = await get_restaurant(user["restaurant_id"])
    r["integrations"] = {"Customer QR ordering": ("On" if r.get("ordering_enabled") else "Off") + (" · OTP required" if r.get("otp_required", True) else " · mobile number only (no OTP)"),
                         "Payments": "Manual - waiter records cash / card / UPI (restaurant UPI QR)",
                         "Kitchen output": "Thermal printer" if r.get("kitchen_mode") == "printer" else "Kitchen to-do list",
                         "Kitchen printer": r.get("kitchen_printer") or "Not configured",
                         "Bill printer": r.get("main_bill_printer") or "Not configured",
                         "Receipts": "PDF download", "Email": "Not configured", "WhatsApp": "Not configured"}
    return r


@router.get("/printers")
async def list_local_printers(user=Depends(require("settings.manage"))):
    status = await bridge_status(user["restaurant_id"])
    return {**status, "supported": True}


class PrinterTestIn(BaseModel):
    printer: str = Field(min_length=1, max_length=200)
    width: Literal["58", "80"] = "80"


@router.post("/printer-test")
async def test_local_printer(body: PrinterTestIn, user=Depends(require("settings.manage"))):
    try:
        await queue_kitchen_test(user["restaurant_id"], body.printer, body.width)
    except Exception as exc:
        raise HTTPException(500, f"Printer test failed: {exc}")
    await audit(user["restaurant_id"], actor(user), "kitchen.printer_test", "restaurant", user["restaurant_id"], {"printer": body.printer})
    return {"ok": True}


class BillPrinterTestIn(BaseModel):
    printer: str = Field(min_length=1, max_length=200)
    width_mm: Literal[58, 80] = 80


@router.post("/bill-printer-test")
async def test_bill_printer(body: BillPrinterTestIn, user=Depends(require("settings.manage"))):
    try:
        await queue_bill_test(user["restaurant_id"], body.printer, body.width_mm)
    except Exception as exc:
        raise HTTPException(500, f"Bill printer test failed: {exc}")
    await audit(user["restaurant_id"], actor(user), "bill.printer_test", "restaurant", user["restaurant_id"], {"printer": body.printer, "width_mm": body.width_mm})
    return {"ok": True}


def sms_ready():
    try:
        get_sms_provider()
        return True
    except HTTPException:
        return False


@router.put("/settings")
async def put_settings(body: SettingsIn, user=Depends(require("settings.manage"))):
    d = body.model_dump()
    if body.ordering_enabled and (await get_restaurant(user["restaurant_id"])).get("otp_required", True) and not sms_ready():
        raise HTTPException(400, "OTP needs an SMS provider. Turn OTP off on the dashboard, or keep QR ordering off.")
    if body.upi_vpa and not re.match(r"^[\w.\-]{2,256}@[a-zA-Z]{2,64}$", body.upi_vpa.strip()):
        raise HTTPException(400, "UPI ID looks invalid (expected format: name@bank)")
    d["upi_vpa"] = body.upi_vpa.strip()
    d["stations"] = [s.strip().lower() for s in body.stations if s.strip()] or ["kitchen"]
    d["kitchen_printer"] = body.kitchen_printer.strip()
    d["main_bill_printer"] = body.main_bill_printer.strip()
    d["kitchen_printer_width"] = body.kitchen_printer_width
    d["bill_printer_width"] = body.bill_printer_width
    if body.kitchen_mode == "printer":
        if not d["kitchen_printer"]:
            raise HTTPException(400, "Select a thermal printer before enabling printer mode")
        status = await bridge_status(user["restaurant_id"])
        if not status["connected"] or d["kitchen_printer"] not in status["printers"]:
            raise HTTPException(400, "Selected printer is not available through the hotel print bridge")
    if d["main_bill_printer"]:
        status = await bridge_status(user["restaurant_id"])
        if not status["connected"] or d["main_bill_printer"] not in status["printers"]:
            raise HTTPException(400, "Selected bill printer is not available through the hotel print bridge")
    await db.restaurants.update_one({"id": user["restaurant_id"]}, {"$set": {**d, "updated_at": iso()}})
    await audit(user["restaurant_id"], actor(user), "settings.updated", "restaurant", user["restaurant_id"], {"billing": d["billing"]})
    return await get_restaurant(user["restaurant_id"])
