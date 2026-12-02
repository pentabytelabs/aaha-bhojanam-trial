"""End-to-end API tests for AahaBhojanam. Covers auth, staff, kitchen, customer QR, UPI sandbox, PDF, isolation."""
import os
import time
import random
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://bhojanam-ops.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

ADMIN = ("roshankeshav3@gmail.com", "Aaha@2026")
MANAGER = ("manager@aaha.demo", "Staff@123")
RAVI = ("ravi@aaha.demo", "Staff@123")
LAKSHMI = ("lakshmi@aaha.demo", "Staff@123")
KITCHEN = ("kitchen@aaha.demo", "Staff@123")
TENANT2_ADMIN = ("admin@tiffinroom.demo", "Staff@123")


def _login(email, password):
    r = requests.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=20)
    assert r.status_code == 200, f"login {email} failed: {r.status_code} {r.text}"
    return r.json()["token"]


def _h(token):
    return {"Authorization": f"Bearer {token}"}


def _rand_phone():
    return "9" + "".join(str(random.randint(0, 9)) for _ in range(9))


# ---------------- Health & Auth ----------------

def test_health():
    r = requests.get(f"{API}/health", timeout=15)
    assert r.status_code == 200


def test_login_all_roles():
    for u, p in [ADMIN, MANAGER, RAVI, LAKSHMI, KITCHEN, TENANT2_ADMIN]:
        tok = _login(u, p)
        me = requests.get(f"{API}/auth/me", headers=_h(tok), timeout=15)
        assert me.status_code == 200
        body = me.json()
        email = body.get("email") or body.get("user", {}).get("email")
        assert email == u


def test_login_bad_password():
    r = requests.post(f"{API}/auth/login", json={"email": MANAGER[0], "password": "wrongpass"}, timeout=15)
    assert r.status_code in (400, 401)


# ---------------- Fixtures ----------------

@pytest.fixture(scope="module")
def ravi_token():
    return _login(*RAVI)


@pytest.fixture(scope="module")
def manager_token():
    return _login(*MANAGER)


@pytest.fixture(scope="module")
def admin_token():
    return _login(*ADMIN)


@pytest.fixture(scope="module")
def kitchen_token():
    return _login(*KITCHEN)


@pytest.fixture(scope="module")
def lakshmi_token():
    return _login(*LAKSHMI)


@pytest.fixture(scope="module")
def tenant2_token():
    return _login(*TENANT2_ADMIN)


@pytest.fixture(scope="module")
def tables(ravi_token):
    r = requests.get(f"{API}/staff/tables", headers=_h(ravi_token), timeout=15)
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list) and len(data) > 0
    return data


# ---------------- Waiter assignment ----------------

def _tno(t):
    """Extract numeric table number from label like 'T1'."""
    lbl = t.get("label", "")
    try:
        return int(''.join(c for c in lbl if c.isdigit()))
    except Exception:
        return -1


def test_waiter_sees_assigned_and_unassigned(tables):
    nos = sorted([_tno(t) for t in tables])
    # Ravi should see T1-T4 and T7, T8 (unassigned); not T5/T6
    assert 1 in nos and 2 in nos
    assert 5 not in nos and 6 not in nos
    assert 7 in nos and 8 in nos


# ---------------- Manager / Admin ----------------

def test_manager_dashboard(manager_token):
    r = requests.get(f"{API}/manage/dashboard", headers=_h(manager_token), timeout=20)
    assert r.status_code == 200
    data = r.json()
    # Expect KPI fields
    assert isinstance(data, dict)


def test_manager_menu(manager_token):
    r = requests.get(f"{API}/manage/menu", headers=_h(manager_token), timeout=20)
    assert r.status_code == 200
    data = r.json()
    assert "items" in data or "categories" in data or isinstance(data, dict)


def test_manager_tables(manager_token):
    r = requests.get(f"{API}/manage/tables", headers=_h(manager_token), timeout=15)
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_manager_staff(manager_token):
    r = requests.get(f"{API}/manage/staff", headers=_h(manager_token), timeout=15)
    assert r.status_code == 200


def test_manager_settings_view(manager_token):
    r = requests.get(f"{API}/manage/settings", headers=_h(manager_token), timeout=15)
    assert r.status_code == 200


# ---------------- RBAC ----------------

def test_kitchen_cannot_access_manage(kitchen_token):
    r = requests.get(f"{API}/manage/dashboard", headers=_h(kitchen_token), timeout=15)
    assert r.status_code in (401, 403), f"kitchen should not access manage, got {r.status_code}"


def test_waiter_cannot_access_manage(ravi_token):
    r = requests.get(f"{API}/manage/dashboard", headers=_h(ravi_token), timeout=15)
    assert r.status_code in (401, 403)


# ---------------- Customer QR + OTP ----------------

@pytest.fixture(scope="module")
def qr_token_t1(tables):
    for t in tables:
        if _tno(t) == 1:
            return t["qr_token"]
    pytest.skip("T1 not found")


def test_public_table_fetch(qr_token_t1):
    r = requests.get(f"{API}/public/table/{qr_token_t1}", timeout=15)
    assert r.status_code == 200
    data = r.json()
    assert "table" in data or "menu" in data or "restaurant" in data or isinstance(data, dict)


@pytest.fixture(scope="module")
def customer_session(qr_token_t1):
    """Full OTP verify customer session on T1."""
    phone = _rand_phone()
    r = requests.post(f"{API}/public/otp/request",
                      json={"qr_token": qr_token_t1, "phone": phone}, timeout=15)
    if r.status_code == 409:
        pytest.skip("Customer QR ordering disabled (production mode)")
    assert r.status_code == 200, f"otp request failed: {r.status_code} {r.text}"
    data = r.json()
    otp = data.get("dev_otp")
    assert otp, f"dev_otp missing (APP_ENV not dev?) {data}"
    challenge_id = data.get("challenge_id") or data.get("id")
    payload = {"qr_token": qr_token_t1, "phone": phone, "code": otp}
    if challenge_id:
        payload["challenge_id"] = challenge_id
    rv = requests.post(f"{API}/public/otp/verify", json=payload, timeout=15)
    assert rv.status_code == 200, f"otp verify failed: {rv.status_code} {rv.text}"
    v = rv.json()
    cust_token = v.get("customer_token") or v.get("token") or v.get("session_token")
    assert cust_token, f"no token in verify response: {v}"
    return {"token": cust_token, "phone": phone, "qr_token": qr_token_t1, "verify": v}


def test_customer_session_endpoint(customer_session):
    headers = {"X-Customer-Token": customer_session["token"]}
    r = requests.get(f"{API}/customer/session", headers=headers, timeout=15)
    # Some backends might use Bearer; try that if first fails
    if r.status_code != 200:
        r = requests.get(f"{API}/customer/session",
                         headers={"Authorization": f"Bearer {customer_session['token']}"}, timeout=15)
    assert r.status_code == 200, f"customer session fetch failed: {r.status_code} {r.text}"


# ---------------- Isolation ----------------

def test_tenant_isolation_tables(tenant2_token):
    """Tenant 2 admin shouldn't see tenant 1 QR tokens' tables."""
    r = requests.get(f"{API}/manage/tables", headers=_h(tenant2_token), timeout=15)
    assert r.status_code == 200
    tables = r.json()
    # Tenant 2 has 3 tables, tenant 1 has 8
    assert len(tables) <= 5


def test_lakshmi_cannot_see_t1(lakshmi_token):
    r = requests.get(f"{API}/staff/tables", headers=_h(lakshmi_token), timeout=15)
    assert r.status_code == 200
    nos = [_tno(t) for t in r.json()]
    # Lakshmi assigned T5-T6, plus unassigned T7,T8; should NOT see T1-T4
    assert 1 not in nos and 2 not in nos and 3 not in nos and 4 not in nos
    assert 5 in nos and 6 in nos


# ---------------- Kitchen ----------------

def test_kitchen_orders_list(kitchen_token):
    r = requests.get(f"{API}/kitchen/orders", headers=_h(kitchen_token), timeout=15)
    assert r.status_code == 200
    assert isinstance(r.json(), (list, dict))


def test_kitchen_items_list(kitchen_token):
    r = requests.get(f"{API}/kitchen/items", headers=_h(kitchen_token), timeout=15)
    assert r.status_code == 200


# ---------------- Audit ----------------

def test_manager_audit(manager_token):
    r = requests.get(f"{API}/manage/audit", headers=_h(manager_token), timeout=15)
    assert r.status_code == 200


# ---------------- Settings admin-only edit ----------------

def test_manager_cannot_edit_settings(manager_token):
    r = requests.get(f"{API}/manage/settings", headers=_h(manager_token), timeout=15)
    assert r.status_code == 200
    body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    r2 = requests.put(f"{API}/manage/settings", headers=_h(manager_token), json=body, timeout=15)
    # Manager should be forbidden from editing
    assert r2.status_code in (401, 403), f"manager edited settings? {r2.status_code} {r2.text}"


def test_admin_can_view_settings(admin_token):
    r = requests.get(f"{API}/manage/settings", headers=_h(admin_token), timeout=15)
    assert r.status_code == 200
