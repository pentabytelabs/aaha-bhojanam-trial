import os
import uuid
import requests

B = os.environ.get("API", "http://localhost:8001") + "/api"


def tok(email, pw="Staff@123"):
    return {"Authorization": "Bearer " + requests.post(f"{B}/auth/login", json={"email": email, "password": pw}).json()["token"]}


def test_one_open_session_per_table():
    w, m = tok("ravi@aaha.demo"), tok("manager@aaha.demo")
    tables = requests.get(f"{B}/staff/tables", headers=w).json()
    free = [t for t in tables if t["occupancy"] == "free"][:2]
    t1, t2 = free
    a = requests.post(f"{B}/staff/sessions", json={"table_id": t1["id"], "customer_phone": "9000000101", "customer_name": "TEST_A"}, headers=w).json()
    b = requests.post(f"{B}/staff/sessions", json={"table_id": t1["id"], "customer_phone": "9000000102", "customer_name": "TEST_B"}, headers=w).json()
    c = requests.post(f"{B}/staff/sessions", json={"table_id": t1["id"]}, headers=w).json()
    assert a["id"] == b["id"] == c["id"]
    assert len(b["customer_ids"]) == 2
    clash = requests.post(f"{B}/staff/sessions", json={"table_id": t2["id"], "customer_phone": "9000000101"}, headers=w)
    assert clash.status_code == 409
    item = next(i for i in requests.get(f"{B}/staff/menu", headers=w).json()["items"] if i["available"] and not i["variants"])
    requests.post(f"{B}/staff/sessions/{a['id']}/orders", json={"items": [{"item_id": item["id"], "qty": 1}], "idempotency_key": uuid.uuid4().hex}, headers=w)
    tables = requests.get(f"{B}/staff/tables", headers=w).json()
    assert len(next(t for t in tables if t["id"] == t1["id"])["sessions"]) == 1
    assert requests.post(f"{B}/staff/sessions/{a['id']}/force-close", json={"reason": "TEST cleanup"}, headers=m).status_code == 200
    d = requests.post(f"{B}/staff/sessions", json={"table_id": t1["id"], "customer_phone": "9000000101"}, headers=w).json()
    assert d["id"] != a["id"]
    requests.post(f"{B}/staff/sessions/{d['id']}/cancel-empty", headers=w)
