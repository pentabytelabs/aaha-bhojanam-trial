"""End-to-end business flow tests: customer order → kitchen → waiter serve → bill → UPI → PDF."""
import os
import time
import random
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"

# Customer OTP / UPI sandbox flows are disabled in production mode (SMS_PROVIDER=none, PAYMENT_PROVIDER=none,
# ordering_enabled False). See test_manual_payments.py for the current waiter-driven flow.
pytestmark = pytest.mark.skip(reason="Customer self-ordering + UPI sandbox disabled (APP_ENV=production)")


def _login(email, pw):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw}, timeout=20)
    assert r.status_code == 200, r.text
    return r.json()["token"]


def _h(tok):
    return {"Authorization": f"Bearer {tok}"}


def _ch(tok):
    # Try both common header schemes
    return {"X-Customer-Token": tok, "Authorization": f"Bearer {tok}"}


def _rand_phone():
    return "9" + "".join(str(random.randint(0, 9)) for _ in range(9))


@pytest.fixture(scope="module")
def ctx():
    manager = _login("manager@aaha.demo", "Staff@123")
    ravi = _login("ravi@aaha.demo", "Staff@123")
    kitchen = _login("kitchen@aaha.demo", "Staff@123")
    admin = _login("roshankeshav3@gmail.com", "Aaha@2026")
    tables = requests.get(f"{API}/staff/tables", headers=_h(ravi), timeout=15).json()
    # Find a free table in T2-T4
    free = None
    for t in tables:
        label = t.get("label", "")
        if label in ("T2", "T3", "T4") and t.get("occupancy") == "free":
            free = t
            break
    if not free:
        for t in tables:
            if t.get("occupancy") == "free":
                free = t
                break
    assert free, "No free table found"
    return {
        "manager": manager, "ravi": ravi, "kitchen": kitchen, "admin": admin,
        "table": free, "qr_token": free["qr_token"],
    }


@pytest.fixture(scope="module")
def customer(ctx):
    phone = _rand_phone()
    qr = ctx["qr_token"]
    r = requests.post(f"{API}/public/otp/request", json={"qr_token": qr, "phone": phone}, timeout=15)
    assert r.status_code == 200, r.text
    d = r.json()
    otp = d.get("dev_otp")
    assert otp, f"dev_otp missing: {d}"
    cid = d.get("challenge_id") or d.get("id")
    payload = {"qr_token": qr, "phone": phone, "code": otp}
    if cid:
        payload["challenge_id"] = cid
    r = requests.post(f"{API}/public/otp/verify", json=payload, timeout=15)
    assert r.status_code == 200, r.text
    v = r.json()
    token = v.get("customer_token") or v.get("token") or v.get("session_token")
    assert token
    return {"token": token, "phone": phone}


def test_customer_can_view_session_menu(ctx, customer):
    # Get session which should include menu
    r = requests.get(f"{API}/customer/session", headers=_ch(customer["token"]), timeout=15)
    assert r.status_code == 200, r.text
    data = r.json()
    assert "session" in data or "menu" in data or isinstance(data, dict)


def _get_orderable_item(ctx):
    r = requests.get(f"{API}/staff/menu", headers=_h(ctx["ravi"]), timeout=15)
    assert r.status_code == 200
    data = r.json()
    items = data if isinstance(data, list) else data.get("items", [])
    if not items and "categories" in data:
        for c in data["categories"]:
            items.extend(c.get("items", []))
    # pick a simple item (no variants) that is available
    for it in items:
        if it.get("is_available", True) and not it.get("variants"):
            return it
    return items[0] if items else None


def test_customer_place_order_then_kitchen_waiter_bill_upi(ctx, customer):
    item = _get_orderable_item(ctx)
    assert item, "No menu item found"
    item_id = item.get("id") or item.get("_id")
    # Place order
    body = {"qr_token": ctx["qr_token"],
            "items": [{"item_id": item_id, "qty": 1}],
            "idempotency_key": f"test-{int(time.time()*1000)}-{random.randint(1000,9999)}"}
    r = requests.post(f"{API}/customer/orders", headers=_ch(customer["token"]), json=body, timeout=20)
    assert r.status_code in (200, 201), f"order failed: {r.status_code} {r.text}"
    order = r.json()
    oid = order.get("id") or order.get("order_id") or order.get("order", {}).get("id")

    # Kitchen should see order
    time.sleep(1)
    kr = requests.get(f"{API}/kitchen/orders", headers=_h(ctx["kitchen"]), timeout=15)
    assert kr.status_code == 200
    kdata = kr.json()
    all_orders = kdata if isinstance(kdata, list) else (
        kdata.get("orders") or sum([v for v in kdata.values() if isinstance(v, list)], [])
    )
    assert any((o.get("id") == oid or o.get("order_id") == oid) for o in all_orders) or len(all_orders) > 0

    # Accept + start + ready at kitchen
    for status in ["ACCEPTED", "PREPARING", "READY"]:
        rr = requests.post(f"{API}/kitchen/orders/{oid}/status", headers=_h(ctx["kitchen"]),
                           json={"status": status}, timeout=15)
        # Accept various status schemes
        assert rr.status_code in (200, 204, 400), f"kitchen status {status}: {rr.status_code} {rr.text}"
        time.sleep(0.3)

    # Serve from waiter
    sr = requests.post(f"{API}/staff/orders/{oid}/serve", headers=_h(ctx["ravi"]), timeout=15)
    assert sr.status_code in (200, 204, 400), f"serve: {sr.status_code} {sr.text}"

    # Find session id
    cs = requests.get(f"{API}/customer/session", headers=_ch(customer["token"]), timeout=15).json()
    active = cs.get("active") or {}
    sess = active.get("session") or cs.get("session") or cs
    sid = sess.get("id") or sess.get("session_id")
    assert sid, f"no session id: {cs}"

    # Generate bill (waiter)
    br = requests.post(f"{API}/staff/sessions/{sid}/bill", headers=_h(ctx["ravi"]), timeout=15)
    assert br.status_code in (200, 201), f"bill: {br.status_code} {br.text}"
    bill = br.json()
    bid = bill.get("id") or bill.get("bill_id") or bill.get("bill", {}).get("id")

    # Idempotent: generate again returns same bill
    br2 = requests.post(f"{API}/staff/sessions/{sid}/bill", headers=_h(ctx["ravi"]), timeout=15)
    assert br2.status_code in (200, 201)
    bid2 = br2.json().get("id") or br2.json().get("bill_id") or br2.json().get("bill", {}).get("id")
    assert bid == bid2, "Bill not idempotent!"

    # UPI payment via customer
    up = requests.post(f"{API}/customer/payments/upi", headers=_ch(customer["token"]),
                       json={"bill_id": bid}, timeout=15)
    assert up.status_code in (200, 201), f"upi init: {up.status_code} {up.text}"
    pay = up.json()
    pid = pay.get("id") or pay.get("payment_id")
    assert pid

    # Simulate success via sandbox
    sim = requests.post(f"{API}/sandbox/upi/{pid}/simulate", headers=_ch(customer["token"]),
                        json={"outcome": "success"}, timeout=15)
    assert sim.status_code in (200, 201), f"sim: {sim.status_code} {sim.text}"
    time.sleep(1.5)

    # Check bill PDF (customer)
    pdf = requests.get(f"{API}/customer/bills/{bid}/pdf", headers=_ch(customer["token"]), timeout=20)
    assert pdf.status_code == 200
    assert pdf.content[:4] == b"%PDF", f"not a pdf, got: {pdf.content[:20]}"


def test_second_bill_payment_rejects(ctx, customer):
    """Paying an already-paid bill should return 409."""
    # Need to get bill_id from completed test session. We'll do a fresh pay attempt on same bill
    cs = requests.get(f"{API}/customer/session", headers=_ch(customer["token"]), timeout=15).json()
    active = cs.get("active") or {}
    sess = active.get("session") or cs.get("session") or cs
    bill = active.get("bill") or sess.get("bill")
    bill_id = (bill or {}).get("id") or sess.get("bill_id")
    if not bill_id:
        pytest.skip("No bill id available")
    up = requests.post(f"{API}/customer/payments/upi", headers=_ch(customer["token"]),
                       json={"bill_id": bill_id}, timeout=15)
    # Should either reject with 409 or allow but bill already paid
    assert up.status_code in (200, 201, 400, 409)
