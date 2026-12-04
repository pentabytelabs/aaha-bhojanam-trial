import os
import uuid
import math
from pathlib import Path
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, timezone
import bcrypt
import jwt
from fastapi import HTTPException, Request, Depends
from pymongo import ReturnDocument
from sqlite_store import SQLiteDatabase

APP_ENV = os.environ.get("APP_ENV", "development")
db = SQLiteDatabase(os.environ.get("SQLITE_PATH", str(Path(__file__).parent / "data" / "aaha.sqlite3")))
client = db
JWT_SECRET = os.environ["JWT_SECRET"]
JWT_ALG = "HS256"

ALL_PERMS = [
    "tables.view_assigned", "tables.view_all", "tables.manage", "orders.create", "orders.serve", "orders.cancel",
    "billing.initiate", "session.reopen", "session.force_close", "discount.apply", "payment.record",
    "requests.handle", "kitchen.view", "kitchen.update", "menu.availability", "menu.manage",
    "reports.view", "audit.view", "staff.manage", "settings.manage",
]
WAITER = ["tables.view_assigned", "orders.create", "orders.serve", "billing.initiate", "session.reopen",
          "payment.record", "requests.handle"]
KITCHEN = ["kitchen.view", "kitchen.update", "menu.availability"]
MANAGER = sorted(set(ALL_PERMS) - {"settings.manage"})
ROLE_PERMS = {"waiter": WAITER, "kitchen": KITCHEN, "manager": MANAGER, "admin": list(ALL_PERMS)}
ROLES = list(ROLE_PERMS.keys())

OPEN_SESSION_STATES = ["ACTIVE", "BILL_REQUESTED", "BILLING", "PAYMENT_PENDING"]
ACTIVE_ORDER_STATES = ["PLACED", "ACCEPTED", "PREPARING", "READY"]


def now():
    return datetime.now(timezone.utc)


def iso(dt=None):
    return (dt or now()).isoformat()


def new_id():
    return str(uuid.uuid4())


def clean(doc):
    if doc is None:
        return None
    doc.pop("_id", None)
    doc.pop("password_hash", None)
    return doc


def hash_password(p):
    return bcrypt.hashpw(p.encode(), bcrypt.gensalt()).decode()


def verify_password(p, h):
    return bcrypt.checkpw(p.encode(), h.encode())


def make_token(payload, minutes):
    from datetime import timedelta
    data = {**payload, "exp": now() + timedelta(minutes=minutes)}
    return jwt.encode(data, JWT_SECRET, algorithm=JWT_ALG)


def decode_token(request: Request, expected_type):
    auth = request.headers.get("Authorization", "")
    token = auth[7:] if auth.startswith("Bearer ") else None
    if not token:
        raise HTTPException(401, "Not authenticated")
    try:
        data = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALG])
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, "Session expired, please sign in again")
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Invalid token")
    if data.get("type") != expected_type:
        raise HTTPException(401, "Invalid token type")
    return data


def effective_perms(user):
    base = set(ROLE_PERMS.get(user["role"], []))
    return sorted((base | set(user.get("extra_perms", []))) - set(user.get("revoked_perms", [])))


async def get_staff(request: Request):
    data = decode_token(request, "staff")
    user = await db.users.find_one({"id": data["sub"]}, {"_id": 0, "password_hash": 0})
    if not user or not user.get("active", True):
        raise HTTPException(401, "Account not active")
    user["perms"] = effective_perms(user)
    return user


def require(*perms):
    async def dep(user=Depends(get_staff)):
        if not any(p in user["perms"] for p in perms):
            raise HTTPException(403, "You do not have permission for this action")
        return user
    return dep


async def get_customer(request: Request):
    data = decode_token(request, "customer")
    cust = await db.customers.find_one({"id": data["sub"], "restaurant_id": data["rid"]}, {"_id": 0})
    if not cust:
        raise HTTPException(401, "Customer not found")
    cust["token_table_id"] = data.get("tid")
    return cust


async def audit(rid, actor, action, entity, entity_id, details=None, reason=None):
    await db.audit_logs.insert_one({
        "id": new_id(), "restaurant_id": rid, "action": action, "entity": entity, "entity_id": entity_id,
        "actor_id": actor.get("id") if actor else None, "actor_name": actor.get("name") if actor else "system",
        "actor_type": actor.get("actor_type", "staff") if actor else "system",
        "details": details or {}, "reason": reason, "created_at": iso(),
    })


async def next_seq(rid, name):
    doc = await db.counters.find_one_and_update(
        {"restaurant_id": rid, "name": name}, {"$inc": {"value": 1}}, upsert=True,
        return_document=ReturnDocument.AFTER)
    return doc["value"]


async def get_restaurant(rid):
    r = await db.restaurants.find_one({"id": rid}, {"_id": 0})
    if not r:
        raise HTTPException(404, "Restaurant not found")
    return r


# ---------- Money (all amounts are integer paise) ----------
def rhu(x):
    return int(Decimal(str(x)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def compute_totals(subtotal, billing, discount=None):
    """Discount -> service charge on discounted amount -> each tax on (taxable + service charge) -> round-off."""
    discount_amt = 0
    if discount:
        if discount["type"] == "percent":
            discount_amt = rhu(Decimal(subtotal) * Decimal(str(discount["value"])) / 100)
        else:
            discount_amt = rhu(Decimal(str(discount["value"])) * 100)
        discount_amt = max(0, min(discount_amt, subtotal))
    taxable = subtotal - discount_amt
    sc_pct = Decimal(str(billing.get("service_charge_pct", 0) or 0))
    service_charge = rhu(Decimal(taxable) * sc_pct / 100)
    tax_base = taxable + service_charge
    taxes = []
    for t in billing.get("taxes", []):
        amt = rhu(Decimal(tax_base) * Decimal(str(t["rate"])) / 100)
        taxes.append({"name": t["name"], "rate": t["rate"], "amount": amt})
    gross = tax_base + sum(t["amount"] for t in taxes)
    total = gross
    if billing.get("rounding", "nearest_rupee") == "nearest_rupee":
        total = rhu(Decimal(gross) / 100) * 100
    return {"subtotal": subtotal, "discount_amount": discount_amt, "taxable_amount": taxable,
            "service_charge_pct": float(sc_pct), "service_charge": service_charge, "taxes": taxes,
            "round_off": total - gross, "total": total}


def compute_eta(lines, kitchen_load_qty, capacity):
    """Base = slowest item prep time; queue penalty = 2 min per full batch of active items ahead."""
    preps = [ln["prep_minutes"] for ln in lines if ln.get("prep_minutes")]
    if not preps:
        return None
    extra = math.ceil(kitchen_load_qty / max(1, capacity)) * 2
    lo = max(preps) + extra
    return {"min": lo, "max": rhu(lo * 1.3) + 2}


def order_is_delayed(order):
    if order["status"] not in ("PLACED", "ACCEPTED", "PREPARING"):
        return False
    if order.get("delay"):
        return True
    eta = order.get("eta")
    if not eta:
        return False
    placed = datetime.fromisoformat(order["created_at"])
    return (now() - placed).total_seconds() / 60 > eta["max"]
