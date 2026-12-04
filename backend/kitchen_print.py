"""ESC/POS receipt and kitchen-ticket payloads for the hotel-side print bridge."""
from datetime import datetime
import textwrap
from reports import get_timezone


def kitchen_ticket(order: dict, width_mm: int = 80) -> bytes:
    columns = 32 if width_mm == 58 else 48
    placed = order.get("created_at") or datetime.now().astimezone().isoformat()
    try:
        placed = datetime.fromisoformat(placed).astimezone().strftime("%d %b %Y %I:%M %p")
    except (TypeError, ValueError):
        placed = str(placed)
    rows = ["AAHA BHOJANAM", f"ORDER #{order.get('order_no')}", f"TABLE {order.get('table_label')}", placed, "-" * columns]
    for line in order.get("items", []):
        if line.get("voided"):
            continue
        rows.extend(textwrap.wrap(f"{line.get('qty', 0)} x {line.get('name', '')}", columns) or [""])
        if line.get("variant"):
            rows.extend(textwrap.wrap(f"  {line['variant'].get('name', '')}", columns))
        if line.get("addons"):
            rows.extend(textwrap.wrap("  Add: " + ", ".join(a.get("name", "") for a in line["addons"]), columns))
        if line.get("notes"):
            rows.extend(textwrap.wrap(f"  NOTE: {line['notes']}", columns))
        rows.append("-" * columns)
    rows.extend(["KITCHEN COPY - NO PRICES", "", "", ""])
    return b"\x1b@\x1ba\x01" + "\n".join(rows).encode("cp437", errors="replace") + b"\x1ba\x00\x1dV\x00"


def kitchen_test_ticket(width_mm: int = 80) -> bytes:
    columns = 32 if width_mm == 58 else 48
    rows = ["AAHA BHOJANAM", "KITCHEN PRINTER TEST", "-" * columns, "2 x Kitchen printer test",
            f"{width_mm} mm roll selected", "KITCHEN COPY - NO PRICES", "", "", ""]
    body = "\n".join(x for row in rows for x in (textwrap.wrap(row, columns) or [""]))
    return b"\x1b@\x1ba\x01" + body.encode("cp437", errors="replace") + b"\x1ba\x00\x1dV\x00"


def bill_test_ticket(width_mm: int = 80) -> bytes:
    return bill_ticket({"bill_no": "TEST-00001", "table_label": "T1", "status": "UNPAID", "created_at": datetime.now().astimezone().isoformat(),
                        "lines": [{"name": "Printer test", "qty": 1, "line_total": 1000}], "subtotal": 1000,
                        "discount_amount": 0, "service_charge": 0, "taxes": [{"name": "CGST", "rate": 2.5, "amount": 25},
                        {"name": "SGST", "rate": 2.5, "amount": 25}], "round_off": 0, "total": 1050}, {}, width_mm)


def bill_ticket(bill: dict, restaurant: dict, width_mm: int = 80) -> bytes:
    columns = 32 if width_mm == 58 else 48
    rows = [restaurant.get("name", "Aaha Bhojanam")]
    rows.extend(x for x in [restaurant.get("address"), restaurant.get("phone") and f"Ph: {restaurant['phone']}",
                            restaurant.get("gstin") and f"GSTIN: {restaurant['gstin']}", restaurant.get("fssai") and f"FSSAI: {restaurant['fssai']}"] if x)
    stamp = bill.get("paid_at") or bill.get("created_at")
    if stamp:
        try:
            stamp = datetime.fromisoformat(stamp).astimezone(get_timezone(restaurant.get("timezone", "Asia/Kolkata"))).strftime("%d %b %Y %I:%M %p")
        except (TypeError, ValueError):
            pass
    rows.extend(["-" * columns, "TAX INVOICE / RECEIPT" if bill.get("status") == "PAID" else "TAX INVOICE / BILL",
                 f"Bill: {bill.get('bill_no', '')}", f"Table: {bill.get('table_label', '')}", stamp or "", "-" * columns])
    for line in bill.get("lines", []):
        name = line.get("name", "")
        if line.get("variant"):
            name += f" ({line['variant'].get('name', '')})"
        rows.extend(textwrap.wrap(f"{line.get('qty', 0)} x {name}", columns) or [""])
        rows.extend(textwrap.wrap(f"  Rs. {line.get('line_total', 0) / 100:,.2f}", columns))
        addons = ", ".join(a.get("name", "") for a in line.get("addons", []))
        if addons:
            rows.extend(textwrap.wrap(f"  + {addons}", columns))
    rows.append("-" * columns)
    def money_row(label, amount):
        right = f"Rs. {amount / 100:,.2f}"
        left = label[:max(1, columns - len(right) - 1)]
        return f"{left:<{columns-len(right)-1}} {right}"
    rows.append(money_row("Subtotal", bill.get("subtotal", 0)))
    if bill.get("discount_amount"):
        rows.append(money_row("Discount", -bill["discount_amount"]))
    if bill.get("service_charge"):
        rows.append(money_row("Service charge", bill["service_charge"]))
    rows.extend(money_row(f"{t['name']} @ {t['rate']}%", t["amount"]) for t in bill.get("taxes", []))
    if bill.get("round_off"):
        rows.append(money_row("Round off", bill["round_off"]))
    rows.extend(["-" * columns, money_row("TOTAL", bill.get("total", 0)), "-" * columns])
    if bill.get("status") == "PAID":
        rows.extend([f"Paid via: {(bill.get('payment') or {}).get('method', '').upper()}", "PAID"])
    else:
        rows.append("PAYMENT DUE")
    rows.extend([restaurant.get("receipt_footer") or "Thank you! Visit again.", "", "", ""])
    body = "\n".join(x for row in rows for x in (textwrap.wrap(str(row), columns) or [""]))
    return b"\x1b@\x1ba\x01" + body.encode("cp437", errors="replace") + b"\x1ba\x00\x1dV\x00"
