import os
import sys
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")
os.environ.setdefault("DB_NAME", "unit_test_unused")
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("JWT_SECRET", "x" * 32)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core import compute_totals, compute_eta, rhu  # noqa: E402

GST5 = {"taxes": [{"name": "CGST", "rate": 2.5}, {"name": "SGST", "rate": 2.5}], "service_charge_pct": 0,
        "rounding": "nearest_rupee"}


def test_half_up_rounding():
    assert rhu(2.5) == 3 and rhu(3.5) == 4 and rhu(2.4) == 2


def test_gst_5pct_with_round_off():
    t = compute_totals(31000, GST5)  # Rs 310
    assert [x["amount"] for x in t["taxes"]] == [775, 775]
    assert t["total"] == 32600 and t["round_off"] == 50


def test_percent_discount_and_service_charge():
    cfg = {**GST5, "service_charge_pct": 10}
    t = compute_totals(20000, cfg, {"type": "percent", "value": 10})
    assert t["discount_amount"] == 2000 and t["taxable_amount"] == 18000
    assert t["service_charge"] == 1800
    assert t["taxes"][0]["amount"] == 495
    assert t["total"] == 20800 and t["round_off"] == 10


def test_amount_discount_capped_and_no_rounding():
    t = compute_totals(5000, {"taxes": [], "rounding": "none"}, {"type": "amount", "value": 80})
    assert t["discount_amount"] == 5000 and t["total"] == 0 and t["round_off"] == 0


def test_no_tax_config():
    t = compute_totals(12345, {"taxes": [], "rounding": "none"})
    assert t["total"] == 12345


def test_eta_logic():
    assert compute_eta([{"prep_minutes": None}], 0, 4) is None
    e = compute_eta([{"prep_minutes": 12}, {"prep_minutes": 5}], 9, 4)
    assert e == {"min": 18, "max": 25}
