import os
import uuid
import requests

B = os.environ.get("API", "http://localhost:8001") + "/api"


def tok(email, pw="Staff@123"):
    return {"Authorization": "Bearer " + requests.post(f"{B}/auth/login", json={"email": email, "password": pw}).json()["token"]}


def test_otp_optional_guest_flow():
    m, w = tok("manager@aaha.demo"), tok("ravi@aaha.demo")
    before = requests.get(f"{B}/manage/ordering", headers=m).json()
    try:
        assert requests.post(f"{B}/manage/ordering", json={"enabled": True, "otp_required": True}, headers=m).status_code == 400
        st = requests.post(f"{B}/manage/ordering", json={"enabled": True, "otp_required": False}, headers=m).json()
        assert st["enabled"] and not st["otp_required"]
        assert requests.post(f"{B}/manage/ordering", json={"otp_required": True}, headers=m).status_code == 400
        free = [t for t in requests.get(f"{B}/staff/tables", headers=w).json() if t["occupancy"] == "free"][:2]
        qr1, qr2 = free[0]["qr_token"], free[1]["qr_token"]
        pub = requests.get(f"{B}/public/table/{qr1}").json()
        assert pub["restaurant"]["otp_required"] is False
        item = next(i for i in pub["items"] if i["available"] and not i["variants"])
        ga = {"Authorization": "Bearer " + requests.post(f"{B}/public/guest/start", json={"qr_token": qr1, "phone": "9000000201", "name": "TEST_GA"}).json()["token"]}
        gb = {"Authorization": "Bearer " + requests.post(f"{B}/public/guest/start", json={"qr_token": qr1, "phone": "9000000202"}).json()["token"]}
        body = lambda qr: {"qr_token": qr, "items": [{"item_id": item["id"], "qty": 1}], "idempotency_key": uuid.uuid4().hex}
        oa = requests.post(f"{B}/customer/orders", json=body(qr1), headers=ga).json()
        ob = requests.post(f"{B}/customer/orders", json=body(qr1), headers=gb).json()
        assert oa["session_id"] == ob["session_id"]
        assert requests.post(f"{B}/customer/orders", json=body(qr2), headers=ga).status_code == 403
        sb = requests.get(f"{B}/customer/session", headers=gb).json()["active"]
        assert len(sb["orders"]) == 2 and len(sb["session"]["customer_ids"]) == 2
        assert requests.post(f"{B}/staff/sessions/{oa['session_id']}/force-close", json={"reason": "TEST cleanup"}, headers=m).status_code == 200
    finally:
        requests.post(f"{B}/manage/ordering", json={"enabled": False, "otp_required": True}, headers=m)
        requests.post(f"{B}/manage/ordering", json={"enabled": before["enabled"], "otp_required": before["otp_required"]}, headers=m)
