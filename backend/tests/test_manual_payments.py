"""Iteration 2: production-mode checks - customer ordering off, settings guards, waiter manual payments (cash/upi/card),
empty-session cancel, kitchen flow, receipts, dashboard breakdown, RBAC and tenant isolation."""
import os
import time
import uuid
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
SETTINGS_KEYS = ("name", "tagline", "address", "phone", "email", "gstin", "fssai", "upi_vpa", "bill_prefix", "timezone",
                 "kitchen_capacity", "ordering_enabled", "stations", "opening_hours", "receipt_footer", "billing")


def login(email, pw="Staff@123"):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": pw}, timeout=20)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="module")
def H():
    return {"admin": login("roshankeshav3@gmail.com", "Aaha@2026"), "ravi": login("ravi@aaha.demo"),
            "kitchen": login("kitchen@aaha.demo"), "manager": login("manager@aaha.demo"),
            "t2": login("admin@tiffinroom.demo")}


@pytest.fixture(scope="module")
def item(H):
    m = requests.get(f"{API}/staff/menu", headers=H["ravi"], timeout=15).json()
    return next(i for i in m["items"] if i["available"] and not i.get("variants"))


@pytest.fixture(scope="module", autouse=True)
def restore_settings(H):
    """Snapshot restaurant settings and restore them after the module (tests set a demo UPI ID)."""
    orig = requests.get(f"{API}/manage/settings", headers=H["admin"], timeout=15).json()
    yield
    requests.put(f"{API}/manage/settings", headers=H["admin"], json=settings_body(orig, ordering_enabled=False), timeout=15)


def free_table(H):
    ts = requests.get(f"{API}/staff/tables", headers=H["ravi"], timeout=15).json()
    return next(t for t in ts if t["occupancy"] == "free")


def settings_body(s, **over):
    b = {k: s.get(k) for k in SETTINGS_KEYS}
    b["billing"] = {k: s["billing"].get(k) for k in ("taxes", "service_charge_pct", "rounding")}
    b = {k: v for k, v in b.items() if v is not None}
    b.update(over)
    return b


# ---- Customer side ordering OFF ----
class TestCustomerOff:
    def test_public_menu_ordering_disabled(self, H):
        t = free_table(H)
        r = requests.get(f"{API}/public/table/{t['qr_token']}", timeout=15)
        print(r.status_code, str(r.json())[:300])
        assert r.status_code == 200
        assert r.json()["restaurant"]["ordering_enabled"] is False

    def test_otp_request_409(self, H):
        t = free_table(H)
        r = requests.post(f"{API}/public/otp/request", json={"qr_token": t["qr_token"], "phone": "9876500011"}, timeout=15)
        assert r.status_code == 409, r.text

    def test_customer_upi_not_usable(self):
        r = requests.post(f"{API}/customer/payments/upi", json={"bill_id": "x"}, timeout=15)
        assert r.status_code in (401, 403, 409, 503)


# ---- Settings guards ----
class TestSettings:
    def test_settings_guards(self, H):
        s = requests.get(f"{API}/manage/settings", headers=H["admin"], timeout=15).json()
        # iteration 3: friendly labels
        assert "integrations" in s and "Off" in s["integrations"]["Customer QR ordering"]
        assert "Manual" in s["integrations"]["Payments"]
        assert {"Receipts", "Email", "WhatsApp"} <= set(s["integrations"])
        orig_vpa = s.get("upi_vpa") or ""
        r = requests.put(f"{API}/manage/settings", headers=H["admin"], json=settings_body(s, ordering_enabled=True), timeout=15)
        assert r.status_code == 400 and "SMS OTP provider" in r.json()["detail"]
        r = requests.put(f"{API}/manage/settings", headers=H["admin"], json=settings_body(s, ordering_enabled=False, upi_vpa="abc"), timeout=15)
        assert r.status_code == 400 and "UPI" in r.json()["detail"]
        r = requests.put(f"{API}/manage/settings", headers=H["admin"], json=settings_body(s, ordering_enabled=False, upi_vpa="aahabhojanam@okaxis"), timeout=15)
        assert r.status_code == 200, r.text
        assert r.json()["upi_vpa"] == "aahabhojanam@okaxis"
        # manager cannot change settings
        r = requests.put(f"{API}/manage/settings", headers=H["manager"], json=settings_body(s, ordering_enabled=False), timeout=15)
        assert r.status_code == 403
        print("original upi_vpa:", repr(orig_vpa))


# ---- Waiter full manual flow ----
def run_flow(H, item, method, pay_body):
    t = free_table(H)
    s = requests.post(f"{API}/staff/sessions", headers=H["ravi"], json={"table_id": t["id"], "customer_name": f"TEST_{method}"}, timeout=15).json()
    sid = s["id"]
    o = requests.post(f"{API}/staff/sessions/{sid}/orders", headers=H["ravi"],
                      json={"items": [{"item_id": item["id"], "qty": 2}], "idempotency_key": uuid.uuid4().hex}, timeout=15)
    assert o.status_code == 200, o.text
    oid = o.json()["id"]
    ko = requests.get(f"{API}/kitchen/orders", headers=H["kitchen"], timeout=15).json()["orders"]
    assert any(x["id"] == oid for x in ko)
    for st in ("ACCEPTED", "PREPARING", "READY"):
        r = requests.post(f"{API}/kitchen/orders/{oid}/status", headers=H["kitchen"], json={"status": st}, timeout=15)
        assert r.status_code == 200, r.text
    assert requests.post(f"{API}/staff/orders/{oid}/serve", headers=H["ravi"], timeout=15).status_code == 200
    b = requests.post(f"{API}/staff/sessions/{sid}/bill", headers=H["ravi"], timeout=15).json()
    d = requests.get(f"{API}/staff/sessions/{sid}", headers=H["ravi"], timeout=15).json()
    assert d["payee"]["upi_vpa"] == "aahabhojanam@okaxis"
    key = uuid.uuid4().hex
    p = requests.post(f"{API}/staff/bills/{b['id']}/payments", headers=H["ravi"], json={**pay_body, "idempotency_key": key}, timeout=15)
    return t, sid, b, p


class TestWaiterPayments:
    def test_upi_requires_reference(self, H, item):
        t, sid, b, p = run_flow(H, item, "upi", {"method": "upi", "reference": None})
        assert p.status_code == 400 and "UTR" in p.json()["detail"]
        p = requests.post(f"{API}/staff/bills/{b['id']}/payments", headers=H["ravi"],
                          json={"method": "upi", "reference": "UTR998877", "idempotency_key": uuid.uuid4().hex}, timeout=15)
        assert p.status_code == 200, p.text
        bills = requests.get(f"{API}/manage/bills", headers=H["manager"], timeout=15).json()
        bb = next(x for x in bills if x["id"] == b["id"])
        assert bb["status"] == "PAID"
        sess = requests.get(f"{API}/staff/sessions/{sid}", headers=H["ravi"], timeout=15).json()["session"]
        assert sess["is_open"] is False
        pdf = requests.get(f"{API}/staff/bills/{b['id']}/pdf", headers=H["ravi"], timeout=20)
        assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
        # second payment -> 409
        p2 = requests.post(f"{API}/staff/bills/{b['id']}/payments", headers=H["ravi"],
                           json={"method": "cash", "amount_tendered": 10000, "idempotency_key": uuid.uuid4().hex}, timeout=15)
        assert p2.status_code == 409
        pays = requests.get(f"{API}/manage/payments", headers=H["manager"], timeout=15).json()
        pp = next(x for x in pays if x["bill_id"] == b["id"])
        assert pp["method"] == "upi" and pp["provider"] == "in_person" and pp["reference"] == "UTR998877"
        dash = requests.get(f"{API}/manage/dashboard", headers=H["manager"], timeout=15).json()
        print("dashboard keys:", list(dash.keys()), "methods:", dash.get("by_method") or dash.get("methods"))
        assert "upi" in str(dash).lower()

    def test_cash_change(self, H, item):
        t, sid, b, p = run_flow(H, item, "cash", {"method": "cash", "amount_tendered": (b_total := 0)})
        assert p.status_code == 400
        tend = b["total"] / 100 + 50
        p = requests.post(f"{API}/staff/bills/{b['id']}/payments", headers=H["ravi"],
                          json={"method": "cash", "amount_tendered": tend, "idempotency_key": uuid.uuid4().hex}, timeout=15)
        assert p.status_code == 200, p.text
        pays = requests.get(f"{API}/manage/payments", headers=H["manager"], timeout=15).json()
        pp = next(x for x in pays if x["bill_id"] == b["id"])
        assert pp["change_returned"] == 5000

    def test_card_reference(self, H, item):
        t, sid, b, p = run_flow(H, item, "card", {"method": "card", "reference": "APPR4829"})
        assert p.status_code == 200, p.text

    def test_idempotent_payment(self, H, item):
        t, sid, b, _ = run_flow(H, item, "idem", {"method": "card", "reference": "x"})
        key = uuid.uuid4().hex
        body = {"method": "card", "reference": "IDEM123", "idempotency_key": key}
        p1 = requests.post(f"{API}/staff/bills/{b['id']}/payments", headers=H["ravi"], json=body, timeout=15)
        p2 = requests.post(f"{API}/staff/bills/{b['id']}/payments", headers=H["ravi"], json=body, timeout=15)
        assert p1.status_code == 200 and p2.status_code == 200


class TestCancelEmpty:
    def test_cancel_empty(self, H, item):
        t = free_table(H)
        s = requests.post(f"{API}/staff/sessions", headers=H["ravi"], json={"table_id": t["id"], "customer_name": "TEST_empty"}, timeout=15).json()
        r = requests.post(f"{API}/staff/sessions/{s['id']}/cancel-empty", headers=H["ravi"], timeout=15)
        assert r.status_code == 200
        d = requests.get(f"{API}/staff/sessions/{s['id']}", headers=H["ravi"], timeout=15).json()
        assert d["session"]["status"] == "CANCELLED" and d["session"]["is_open"] is False
        ts = requests.get(f"{API}/staff/tables", headers=H["ravi"], timeout=15).json()
        assert next(x for x in ts if x["id"] == t["id"])["occupancy"] == "free"
        r = requests.post(f"{API}/staff/sessions/{s['id']}/cancel-empty", headers=H["ravi"], timeout=15)
        assert r.status_code == 400

    def test_cancel_with_orders_409(self, H, item):
        t = free_table(H)
        s = requests.post(f"{API}/staff/sessions", headers=H["ravi"], json={"table_id": t["id"], "customer_name": "TEST_nonempty"}, timeout=15).json()
        requests.post(f"{API}/staff/sessions/{s['id']}/orders", headers=H["ravi"],
                      json={"items": [{"item_id": item["id"], "qty": 1}], "idempotency_key": uuid.uuid4().hex}, timeout=15)
        r = requests.post(f"{API}/staff/sessions/{s['id']}/cancel-empty", headers=H["ravi"], timeout=15)
        assert r.status_code == 409
        # cleanup: cancel the PLACED order then remove the session
        o = requests.get(f"{API}/staff/sessions/{s['id']}", headers=H["ravi"], timeout=15).json()["orders"][0]
        assert requests.post(f"{API}/staff/orders/{o['id']}/cancel", headers=H["ravi"], json={"reason": "TEST cleanup"}, timeout=15).status_code == 200
        assert requests.post(f"{API}/staff/sessions/{s['id']}/cancel-empty", headers=H["ravi"], timeout=15).status_code == 200


class TestRbacIsolation:
    def test_kitchen_no_manage(self, H):
        for p in ("dashboard", "bills", "settings", "staff"):
            assert requests.get(f"{API}/manage/{p}", headers=H["kitchen"], timeout=15).status_code == 403

    def test_tenant_isolation(self, H):
        bills = requests.get(f"{API}/manage/bills", headers=H["manager"], timeout=15).json()
        b = bills[0]
        assert requests.get(f"{API}/staff/sessions/{b['session_id']}", headers=H["t2"], timeout=15).status_code == 404
        assert requests.get(f"{API}/staff/bills/{b['id']}/pdf", headers=H["t2"], timeout=15).status_code == 404
        assert all(x["id"] != b["id"] for x in requests.get(f"{API}/manage/bills", headers=H["t2"], timeout=15).json())
