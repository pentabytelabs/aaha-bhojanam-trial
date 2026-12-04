import os
import logging
import secrets
from pymongo.errors import OperationFailure
from core import db, new_id, iso, hash_password

IMG_DOSA = "https://images.unsplash.com/photo-1743615467363-250466982515?crop=entropy&cs=srgb&fm=jpg&q=80&w=800"
IMG_THALI = "https://images.unsplash.com/photo-1789993494855-1f89bb27fecb?crop=entropy&cs=srgb&fm=jpg&q=80&w=800"
IMG_COFFEE = "https://images.unsplash.com/photo-1758387941825-a6ecaec9c14d?crop=entropy&cs=srgb&fm=jpg&q=80&w=800"

BILLING = {"taxes": [{"name": "CGST", "rate": 2.5}, {"name": "SGST", "rate": 2.5}], "service_charge_pct": 0,
           "rounding": "nearest_rupee"}

MENU = [
    ("Tiffin", [
        ("Idli Vada", 60, True, 8, "kitchen", "2 soft idlis with a crisp medu vada, sambar and chutney", "", [], [], []),
        ("Rava Idli", 55, True, 10, "kitchen", "Semolina idli with cashew and coriander", "", ["Nuts (cashew)", "Dairy"], [], []),
        ("Bisi Bele Bath", 80, True, 6, "kitchen", "Karnataka-style spiced rice and lentils", "", [], [], [("Extra ghee", 15)]),
    ]),
    ("Dosa Corner", [
        ("Mysore Masala Dosa", 90, True, 12, "dosa", "Red chutney smeared dosa with potato palya", IMG_DOSA, [],
         [("Regular", 0), ("Ghee Roast", 30)], [("Extra chutney", 10), ("Butter", 15)]),
        ("Set Dosa", 70, True, 10, "dosa", "Three spongy dosas with sagu", "", [], [], [("Butter", 15)]),
    ]),
    ("Meals", [
        ("South Indian Meals", 180, True, 5, "kitchen", "Rice, sambar, rasam, palya, curd, payasa", IMG_THALI, [], [], []),
        ("Curd Rice", 70, True, 4, "kitchen", "Tempered curd rice with pomegranate", "", ["Dairy"], [], []),
        ("Chicken Chettinad", 240, False, 20, "kitchen", "Pepper-forward Chettinad chicken curry", "", [],
         [("Half", 0), ("Full", 160)], []),
        ("Mutton Pepper Fry", 320, False, 25, "kitchen", "Dry roasted mutton with black pepper", "", [], [], []),
    ]),
    ("Beverages", [
        ("Filter Coffee", 30, True, 3, "beverage", "Davara-tumbler degree coffee", IMG_COFFEE, ["Dairy"],
         [("Regular", 0), ("Strong", 5)], []),
        ("Masala Chai", 25, True, 4, "beverage", "Ginger cardamom tea", "", ["Dairy"], [], []),
        ("Fresh Lime Soda", 50, True, 3, "beverage", "", "", [], [("Sweet", 0), ("Salt", 0)], []),
    ]),
    ("Desserts", [
        ("Mysore Pak", 40, True, 2, "kitchen", "Ghee-rich gram flour sweet", "", ["Dairy (ghee)"], [], []),
        ("Kesari Bath", 45, True, 5, "kitchen", "Saffron semolina halwa", "", ["Dairy", "Nuts (cashew)"], [], []),
    ]),
]


async def ensure_indexes():
    await db.users.create_index("email", unique=True)
    await db.users.create_index("id", unique=True)
    await db.login_attempts.create_index("identifier")
    await db.restaurants.create_index("slug", unique=True)
    await db.tables.create_index("qr_token", unique=True)
    await db.customers.create_index([("restaurant_id", 1), ("phone", 1)], unique=True)
    await db.otps.create_index([("restaurant_id", 1), ("phone", 1)], unique=True)
    await db.otp_events.create_index("created_at")
    existing = await db.dining_sessions.index_information()
    if "one_open_session_per_customer" in existing:
        await db.dining_sessions.drop_index("one_open_session_per_customer")
    await db.dining_sessions.update_many({"customer_ids": {"$exists": False}, "customer_id": {"$type": "string"}},
                                         [{"$set": {"customer_ids": ["$customer_id"]}}])
    await db.dining_sessions.update_many({"customer_ids": {"$exists": False}}, {"$set": {"customer_ids": []}})
    try:
        await db.dining_sessions.create_index("table_id", unique=True, name="one_open_session_per_table",
                                              partialFilterExpression={"is_open": True})
    except OperationFailure as e:
        logging.getLogger("seed").warning("Could not enforce one open session per table (close duplicates first): %s", e)
    await db.dining_sessions.create_index([("restaurant_id", 1), ("customer_ids", 1), ("is_open", 1)])
    await db.bills.update_many({"customer_ids": {"$exists": False}, "customer_id": {"$type": "string"}},
                               [{"$set": {"customer_ids": ["$customer_id"]}}])
    await db.orders.create_index([("restaurant_id", 1), ("idempotency_key", 1)], unique=True)
    await db.orders.create_index("session_id")
    await db.orders.create_index([("restaurant_id", 1), ("status", 1), ("created_at", 1)])
    await db.dining_sessions.create_index([("restaurant_id", 1), ("is_open", 1), ("updated_at", -1)])
    await db.bills.create_index([("restaurant_id", 1), ("status", 1), ("paid_at", 1)])
    await db.payments.create_index([("restaurant_id", 1), ("created_at", -1)])
    await db.service_requests.create_index([("session_id", 1), ("status", 1)])
    await db.bills.create_index("session_id", unique=True, name="one_current_bill_per_session",
                                partialFilterExpression={"is_current": True})
    await db.payments.create_index("bill_id", unique=True, name="one_success_per_bill",
                                   partialFilterExpression={"status": "SUCCESS"})
    await db.payments.create_index("idempotency_key", unique=True, partialFilterExpression={"idempotency_key": {"$type": "string"}})
    await db.payments.create_index("provider_ref", unique=True, partialFilterExpression={"provider_ref": {"$type": "string"}})
    await db.counters.create_index([("restaurant_id", 1), ("name", 1)], unique=True)
    await db.audit_logs.create_index([("restaurant_id", 1), ("created_at", -1)])


async def seed_restaurant(slug, name, tagline, address, prefix, admin, staff, n_tables, with_menu):
    r = await db.restaurants.find_one({"slug": slug})
    if r:
        return r["id"]
    rid = new_id()
    await db.restaurants.insert_one({
        "id": rid, "slug": slug, "name": name, "tagline": tagline, "address": address, "phone": "", "email": "",
        "gstin": "", "fssai": "", "upi_vpa": "", "currency": "INR", "timezone": "Asia/Kolkata", "bill_prefix": prefix,
        "kitchen_capacity": 4, "ordering_enabled": False, "stations": ["kitchen", "dosa", "beverage"],
        "opening_hours": "07:00 - 22:30", "receipt_footer": "Thank you! Visit again.", "billing": BILLING,
        "plan": "trial", "created_at": iso()})
    outlet_id = new_id()
    await db.outlets.insert_one({"id": outlet_id, "restaurant_id": rid, "name": "Main", "created_at": iso()})
    users = {}
    for (nm, email, role, pw) in [admin] + staff:
        uid = new_id()
        users[email] = uid
        await db.users.insert_one({"id": uid, "restaurant_id": rid, "name": nm, "email": email, "role": role,
                                   "password_hash": hash_password(pw), "active": True, "phone": None,
                                   "extra_perms": [], "revoked_perms": [], "created_at": iso()})
    waiters = [users[e] for (_, e, role, _) in staff if role == "waiter"]
    for i in range(1, n_tables + 1):
        wid = None
        if waiters:
            wid = waiters[0] if i <= 4 else (waiters[1] if len(waiters) > 1 and i <= 6 else None)
        await db.tables.insert_one({"id": new_id(), "restaurant_id": rid, "outlet_id": outlet_id, "label": f"T{i}",
                                    "seats": 4, "active": True, "sort": i, "qr_token": secrets.token_urlsafe(12),
                                    "assigned_waiter_id": wid, "created_at": iso()})
    if with_menu:
        for ci, (cname, items) in enumerate(MENU):
            cid = new_id()
            await db.categories.insert_one({"id": cid, "restaurant_id": rid, "name": cname, "sort": ci, "archived": False})
            for ii, (nm, price, veg, prep, station, desc, img, allergens, variants, addons) in enumerate(items):
                await db.menu_items.insert_one({
                    "id": new_id(), "restaurant_id": rid, "category_id": cid, "name": nm, "description": desc,
                    "price": price * 100, "image_url": img, "is_veg": veg, "allergens": allergens, "dietary": [],
                    "variants": [{"id": new_id(), "name": v, "price_delta": d * 100} for v, d in variants],
                    "addons": [{"id": new_id(), "name": a, "price": p * 100} for a, p in addons],
                    "prep_minutes": prep, "station": station, "available": True, "archived": False, "sort": ii,
                    "created_at": iso(), "updated_at": iso()})
    return rid


async def seed():
    await ensure_indexes()
    demo = os.environ["APP_ENV"] == "development"
    admin_email, admin_pw = os.environ["ADMIN_EMAIL"].lower(), os.environ["ADMIN_PASSWORD"]
    demo_pw = os.environ["DEMO_PASSWORD"] if demo else None
    demo_staff = [("Meera Manager", "manager@aaha.demo", "manager", demo_pw),
                  ("Ravi Waiter", "ravi@aaha.demo", "waiter", demo_pw),
                  ("Lakshmi Waiter", "lakshmi@aaha.demo", "waiter", demo_pw),
                  ("Kitchen Display", "kitchen@aaha.demo", "kitchen", demo_pw)]
    await seed_restaurant(
        "aaha-mysuru", os.environ.get("RESTAURANT_NAME", "Aaha Bhojanam Demo - Mysuru"),
        "Restaurant management", os.environ.get("RESTAURANT_ADDRESS", "Mysuru, Karnataka"), "MYS",
        ("Roshan (Owner)", admin_email, "admin", admin_pw), demo_staff if demo else [], 8, True)
    if demo:
        await seed_restaurant(
            "tiffin-room-blr", "Tiffin Room Demo - Bengaluru", "Second demo tenant", "Bengaluru, Karnataka", "BLR",
            ("Tenant Two Admin", "admin@tiffinroom.demo", "admin", demo_pw), [], 3, False)
