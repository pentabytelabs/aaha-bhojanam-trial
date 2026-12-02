"""Iteration 3: billing blocked until all orders served (ghost ticket fix), force-close cancels active orders,
receipt after payment, kitchen availability flagging + waiter void, dashboard range guard, sessions orders_count."""
import os
import uuid
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
CREATED = []  # session ids created by this module (all closed/cancelled at the end)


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
def items(H):
    m = requests.get(f"{API}/staff/menu", headers=H["ravi"], timeout=15).json()
    return [i for i in m["items"] if i["available"] and not i.get("variants") and not i.get("addons")]


@pytest.fixture(scope="module", autouse=True)
def cleanup(H):
    yield
    for sid in CREATED:
        d = requests.get(f"{API}/staff/sessions/{sid}", headers=H["manager"], timeout=15).json()
        if d["session"]["is_open"]:
            requests.post(f"{API}/staff/sessions/{sid}/force-close", headers=H["manager"],
                          json={"reason": "TEST cleanup iteration 3"}, timeout=15)


def open_session(H, label):
    ts = requests.get(f"{API}/staff/tables", headers=H["ravi"], timeout=15).json()
    t = next(t for t in ts if t["occupancy"] == "free")
    s = requests.post(f"{API}/staff/sessions", headers=H["ravi"], json={"table_id": t["id"], "customer_name": f"TEST_{label}"}, timeout=15)
    assert s.status_code == 200, s.text
    CREATED.append(s.json()["id"])
    return s.json()


def place(H, sid, item, qty=1):
    o = requests.post(f"{API}/staff/sessions/{sid}/orders", headers=H["ravi"],
                      json={"items": [{"item_id": item["id"], "qty": qty}], "idempotency_key": uuid.uuid4().hex}, timeout=15)
    assert o.status_code == 200, o.text
    return o.json()


def kstatus(H, oid, st):
    return requests.post(f"{API}/kitchen/orders/{oid}/status", headers=H["kitchen"], json={"status": st}, timeout=15)


def kitchen_ids(H):
    return {o["id"] for o in requests.get(f"{API}/kitchen/orders", headers=H["kitchen"], timeout=15).json()["orders"]}


# FIX 1: bill blocked while any order is unserved
class TestBillRequiresServed:
    def test_bill_409_each_state_then_ok(self, H, items):
        s = open_session(H, "fix1")
        o = place(H, s["id"], items[0], 2)
        for st in (None, "ACCEPTED", "PREPARING", "READY"):
            if st:
                assert kstatus(H, o["id"], st).status_code == 200
            r = requests.post(f"{API}/staff/sessions/{s['id']}/bill", headers=H["ravi"], timeout=15)
            assert r.status_code == 409, (st, r.text)
            assert f"#{o['order_no']}" in r.json()["detail"] and "not served" in r.json()["detail"]
        assert requests.post(f"{API}/staff/orders/{o['id']}/serve", headers=H["ravi"], timeout=15).status_code == 200
        assert o["id"] not in kitchen_ids(H)
        b = requests.post(f"{API}/staff/sessions/{s['id']}/bill", headers=H["ravi"], timeout=15)
        assert b.status_code == 200, b.text
        bill = b.json()
        assert bill["status"] == "UNPAID" and bill["subtotal"] == items[0]["price"] * 2
        # FIX 2: record UPI, session closed, bill PAID still returned in detail, PDF downloadable
        p = requests.post(f"{API}/staff/bills/{bill['id']}/payments", headers=H["ravi"],
                          json={"method": "upi", "reference": "TESTUTR3001", "idempotency_key": uuid.uuid4().hex}, timeout=15)
        assert p.status_code == 200, p.text
        d = requests.get(f"{API}/staff/sessions/{s['id']}", headers=H["ravi"], timeout=15).json()
        assert d["session"]["status"] == "CLOSED" and d["session"]["is_open"] is False
        assert d["bill"] and d["bill"]["status"] == "PAID" and d["bill"]["payment"]["reference"] == "TESTUTR3001"
        pdf = requests.get(f"{API}/staff/bills/{bill['id']}/pdf", headers=H["ravi"], timeout=20)
        assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
        perf = requests.get(f"{API}/staff/me/performance", headers=H["ravi"], timeout=15).json()
        assert perf["bills"] >= 1 and perf["revenue"] >= bill["total"]

    def test_cancelled_order_does_not_block(self, H, items):
        s = open_session(H, "fix1cancel")
        o1 = place(H, s["id"], items[0])
        o2 = place(H, s["id"], items[1])
        for st in ("ACCEPTED", "READY"):
            assert kstatus(H, o1["id"], st).status_code == 200
        assert requests.post(f"{API}/staff/orders/{o1['id']}/serve", headers=H["ravi"], timeout=15).status_code == 200
        assert requests.post(f"{API}/staff/orders/{o2['id']}/cancel", headers=H["ravi"], json={"reason": "TEST cancel"}, timeout=15).status_code == 200
        b = requests.post(f"{API}/staff/sessions/{s['id']}/bill", headers=H["ravi"], timeout=15)
        assert b.status_code == 200, b.text
        assert b.json()["subtotal"] == items[0]["price"]
        p = requests.post(f"{API}/staff/bills/{b.json()['id']}/payments", headers=H["ravi"],
                          json={"method": "card", "reference": "TESTAPPR1", "idempotency_key": uuid.uuid4().hex}, timeout=15)
        assert p.status_code == 200, p.text


# Exceptional close cancels active orders -> vanish from kitchen
class TestForceClose:
    def test_force_close_cancels_active(self, H, items):
        s = open_session(H, "forceclose")
        o1 = place(H, s["id"], items[0])
        o2 = place(H, s["id"], items[1])
        assert kstatus(H, o2["id"], "PREPARING").status_code == 200
        ids = kitchen_ids(H)
        assert o1["id"] in ids and o2["id"] in ids
        # waiter cannot force close
        r = requests.post(f"{API}/staff/sessions/{s['id']}/force-close", headers=H["ravi"], json={"reason": "TEST nope"}, timeout=15)
        assert r.status_code == 403
        r = requests.post(f"{API}/staff/sessions/{s['id']}/force-close", headers=H["manager"], json={"reason": "TEST walkout"}, timeout=15)
        assert r.status_code == 200, r.text
        ids = kitchen_ids(H)
        assert o1["id"] not in ids and o2["id"] not in ids
        d = requests.get(f"{API}/staff/sessions/{s['id']}", headers=H["manager"], timeout=15).json()
        assert d["session"]["status"] == "CLOSED_EXCEPTION"
        assert all(o["status"] == "CANCELLED" for o in d["orders"])
        dash = requests.get(f"{API}/manage/dashboard", headers=H["manager"], timeout=15).json()
        assert isinstance(dash["active_orders"], int)


# Kitchen availability OFF flags open orders; waiter removes flagged line
class TestAvailability:
    def test_flag_and_void(self, H, items):
        it = items[2]
        s = open_session(H, "avail")
        o = place(H, s["id"], it)
        assert kstatus(H, o["id"], "ACCEPTED").status_code == 200
        try:
            r = requests.post(f"{API}/kitchen/items/{it['id']}/availability", headers=H["kitchen"],
                              json={"available": False, "reason": "TEST out"}, timeout=15)
            assert r.status_code == 200 and r.json()["affected_orders"] >= 1
            d = requests.get(f"{API}/staff/sessions/{s['id']}", headers=H["ravi"], timeout=15).json()
            ln = d["orders"][0]["items"][0]
            assert ln["unavailable_flag"] is True
            assert any(q["type"] == "item_unavailable" and q["status"] == "OPEN" for q in d["requests"])
            assert kstatus(H, o["id"], "READY").status_code == 409
            # placing new order with unavailable item -> 409
            r = requests.post(f"{API}/staff/sessions/{s['id']}/orders", headers=H["ravi"],
                              json={"items": [{"item_id": it["id"], "qty": 1}], "idempotency_key": uuid.uuid4().hex}, timeout=15)
            assert r.status_code == 409
            # waiter (no orders.cancel) can void flagged line on ACCEPTED order
            r = requests.post(f"{API}/staff/orders/{o['id']}/lines/{ln['line_id']}/void", headers=H["ravi"],
                              json={"reason": "TEST unavailable"}, timeout=15)
            assert r.status_code == 200, r.text
            d = requests.get(f"{API}/staff/sessions/{s['id']}", headers=H["ravi"], timeout=15).json()
            assert d["orders"][0]["items"][0]["voided"] is True
            assert all(q["status"] == "RESOLVED" for q in d["requests"] if q["type"] == "item_unavailable")
            print("order status after voiding only line:", d["orders"][0]["status"])
        finally:
            requests.post(f"{API}/kitchen/items/{it['id']}/availability", headers=H["kitchen"],
                          json={"available": True, "reason": "TEST restock"}, timeout=15)


# Dashboard range guard + sessions orders_count + isolation
class TestManage:
    def test_dashboard_ranges(self, H):
        assert requests.get(f"{API}/manage/dashboard", headers=H["manager"], timeout=15).status_code == 200
        r = requests.get(f"{API}/manage/dashboard", headers=H["manager"], params={"date_from": "2026-01-01", "date_to": "2026-06-30"}, timeout=15)
        assert r.status_code == 400 and "3 months" in r.json()["detail"]
        r = requests.get(f"{API}/manage/dashboard", headers=H["manager"], params={"date_from": "2026-12-10", "date_to": "2026-12-01"}, timeout=15)
        assert r.status_code == 400

    def test_sessions_orders_count(self, H):
        r = requests.get(f"{API}/manage/sessions", headers=H["manager"], params={"state": "closed"}, timeout=15)
        assert r.status_code == 200
        mine = [x for x in r.json() if x["id"] in CREATED]
        assert mine and all("orders_count" in x for x in mine)
        print([(x["label"], x["status"], x["orders_count"]) for x in mine])

    def test_isolation(self, H):
        for sid in CREATED[:2]:
            assert requests.get(f"{API}/staff/sessions/{sid}", headers=H["t2"], timeout=15).status_code == 404
        assert requests.get(f"{API}/manage/dashboard", headers=H["kitchen"], timeout=15).status_code == 403
