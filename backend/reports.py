from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from core import db


def get_timezone(tz_name):
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        # Windows Python has no system IANA database unless the tzdata package
        # is installed. India has no daylight saving time, so this fallback is exact.
        if tz_name in ("Asia/Kolkata", "Asia/Calcutta"):
            return timezone(timedelta(hours=5, minutes=30), name="IST")
        return datetime.now().astimezone().tzinfo or timezone.utc


def day_range(date_from, date_to, tz_name):
    tz = get_timezone(tz_name)
    today = datetime.now(tz).date()
    d0 = datetime.fromisoformat(date_from).date() if date_from else today
    d1 = datetime.fromisoformat(date_to).date() if date_to else d0
    if d1 < d0 or (d1 - d0).days > 92:
        from fastapi import HTTPException
        raise HTTPException(400, "Choose a date range of up to 3 months")
    start = datetime(d0.year, d0.month, d0.day, tzinfo=tz)
    end = datetime(d1.year, d1.month, d1.day, tzinfo=tz) + timedelta(days=1)
    return start.astimezone(timezone.utc).isoformat(), end.astimezone(timezone.utc).isoformat()


async def staff_names(rid):
    return {u["id"]: u["name"] async for u in db.users.find({"restaurant_id": rid}, {"_id": 0, "id": 1, "name": 1})}


async def sales_report(r, start, end, waiter_id=None):
    rid, tz = r["id"], get_timezone(r.get("timezone", "Asia/Kolkata"))
    bq = {"restaurant_id": rid, "status": "PAID", "paid_at": {"$gte": start, "$lt": end}}
    if waiter_id:
        bq["waiter_id"] = waiter_id
    bills = [b async for b in db.bills.find(bq, {"_id": 0, "total": 1, "payment.method": 1, "paid_at": 1, "waiter_id": 1,
                                                 "taxes": 1, "discount_amount": 1}).limit(20000)]
    revenue = sum(b["total"] for b in bills)
    methods, hourly, waiters = {}, {}, {}
    for b in bills:
        m = (b.get("payment") or {}).get("method", "unknown")
        methods[m] = methods.get(m, 0) + b["total"]
        h = datetime.fromisoformat(b["paid_at"]).astimezone(tz).hour
        hourly[h] = hourly.get(h, 0) + b["total"]
        w = waiters.setdefault(b.get("waiter_id") or "unassigned", {"bills": 0, "revenue": 0, "orders_entered": 0,
                                                                  "served": 0, "serve_minutes": []})
        w["bills"] += 1
        w["revenue"] += b["total"]
    oq = {"restaurant_id": rid, "created_at": {"$gte": start, "$lt": end}}
    items, cancelled, orders_count = {}, 0, 0
    async for o in db.orders.find(oq, {"_id": 0, "status": 1, "placed_by": 1, "served_by": 1, "timestamps": 1,
                                       "items.name": 1, "items.qty": 1, "items.line_total": 1, "items.voided": 1}).limit(50000):
        if o["status"] == "CANCELLED":
            cancelled += 1
            continue
        orders_count += 1
        pb = o.get("placed_by", {})
        if pb.get("type") == "staff":
            waiters.setdefault(pb["id"], {"bills": 0, "revenue": 0, "orders_entered": 0, "served": 0,
                                          "serve_minutes": []})["orders_entered"] += 1
        sb, ts = o.get("served_by"), o.get("timestamps", {})
        if sb and ts.get("ready") and ts.get("served"):
            w = waiters.setdefault(sb, {"bills": 0, "revenue": 0, "orders_entered": 0, "served": 0, "serve_minutes": []})
            w["served"] += 1
            w["serve_minutes"].append((datetime.fromisoformat(ts["served"]) - datetime.fromisoformat(ts["ready"])).total_seconds() / 60)
        for ln in o["items"]:
            if ln["voided"]:
                continue
            it = items.setdefault(ln["name"], {"name": ln["name"], "qty": 0, "revenue": 0})
            it["qty"] += ln["qty"]
            it["revenue"] += ln["line_total"]
    if waiter_id:
        waiters = {k: v for k, v in waiters.items() if k == waiter_id}
    names = await staff_names(rid)
    waiter_rows = []
    for wid, w in waiters.items():
        sm = w.pop("serve_minutes")
        waiter_rows.append({"waiter_id": wid, "name": names.get(wid, "Unassigned"), **w,
                            "avg_serve_minutes": round(sum(sm) / len(sm), 1) if sm else None})
    failed = await db.payments.count_documents({"restaurant_id": rid, "status": "FAILED", "created_at": {"$gte": start, "$lt": end}})
    return {
        "revenue": revenue, "bills_count": len(bills), "avg_bill": revenue // len(bills) if bills else 0,
        "tax_collected": sum(sum(t["amount"] for t in b["taxes"]) for b in bills),
        "discounts": sum(b["discount_amount"] for b in bills), "orders_count": orders_count,
        "cancelled_orders": cancelled, "failed_payments": failed,
        "by_method": [{"method": k, "amount": v} for k, v in methods.items()],
        "hourly": [{"hour": h, "amount": hourly.get(h, 0)} for h in range(6, 24)],
        "top_items": sorted(items.values(), key=lambda x: -x["qty"])[:8],
        "waiters": sorted(waiter_rows, key=lambda x: -x["revenue"]),
    }
