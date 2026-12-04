"""Windows RAW/ESC-POS ticket printing for the local hotel server."""
from datetime import datetime
import sys
import textwrap
from reports import get_timezone


def available_printers():
    if sys.platform != "win32":
        return []
    import win32print
    flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
    return sorted({p[2] for p in win32print.EnumPrinters(flags) if p[2]})


def _send(printer_name: str, payload: bytes):
    if sys.platform != "win32":
        raise RuntimeError("Automatic printing is available when the app runs on the manager's Windows computer")
    import win32print
    handle = win32print.OpenPrinter(printer_name)
    try:
        job = win32print.StartDocPrinter(handle, 1, ("Aaha Bhojanam kitchen ticket", None, "RAW"))
        try:
            win32print.StartPagePrinter(handle)
            win32print.WritePrinter(handle, payload)
            win32print.EndPagePrinter(handle)
        finally:
            win32print.EndDocPrinter(handle)
    finally:
        win32print.ClosePrinter(handle)


def print_order(printer_name: str, order: dict, paper_width: str = "80"):
    width = int(paper_width) if paper_width in ("58", "80") else 80
    _print_kitchen_thermal(printer_name, order, width)


def print_test(printer_name: str, paper_width: str = "80"):
    columns = 32 if paper_width == "58" else 48
    rows = ["AAHA BHOJANAM", "KITCHEN PRINTER TEST", "--------------------------------",
            "2 x Kitchen printer test", f"{paper_width} mm roll selected", "KITCHEN COPY - NO PRICES", "", "", ""]
    wrapped = []
    for row in rows:
        wrapped.extend(textwrap.wrap(row, columns) or [""])
    payload = "\n".join(wrapped)
    _send(printer_name, b"\x1b@\x1ba\x01" + payload.encode("cp437", errors="replace") + b"\x1ba\x00\x1dV\x00")


def _print_kitchen_thermal(printer_name: str, order: dict, width_mm: int):
    columns = 32 if width_mm == 58 else 48
    placed = order.get("created_at") or datetime.now().astimezone().isoformat()
    try:
        placed = datetime.fromisoformat(placed).astimezone().strftime("%d %b %Y %I:%M %p")
    except (TypeError, ValueError):
        placed = str(placed)
    rows = ["AAHA BHOJANAM", f"ORDER #{order.get('order_no')}", f"TABLE {order.get('table_label')}", placed,
            "--------------------------------"]
    for line in order.get("items", []):
        if line.get("voided"):
            continue
        rows.extend(textwrap.wrap(f"{line.get('qty', 0)} x {line.get('name', '')}", columns) or [""])
        if line.get("variant"):
            rows.extend(textwrap.wrap(f"  {line['variant'].get('name', '')}", columns))
        if line.get("addons"):
            addons = ", ".join(a.get("name", "") for a in line["addons"])
            rows.extend(textwrap.wrap(f"  Add: {addons}", columns))
        if line.get("notes"):
            rows.extend(textwrap.wrap(f"  NOTE: {line['notes']}", columns))
        rows.append("--------------------------------")
    rows.extend(["KITCHEN COPY - NO PRICES", "", "", ""])
    payload = "\n".join(rows).encode("cp437", errors="replace")
    _send(printer_name, b"\x1b@\x1ba\x01" + payload + b"\x1ba\x00\x1dV\x00")


def print_bill_test(printer_name: str, width_mm: int = 80):
    columns = 32 if width_mm == 58 else 48
    rows = ["AAHA BHOJANAM", "TAX INVOICE / TEST BILL", "--------------------------------",
            "Bill: TEST-00001", "Table: T1", "1 x Printer test", "Subtotal            Rs. 10.00",
            "CGST                 Rs. 0.25", "SGST                 Rs. 0.25", "TOTAL               Rs. 10.50",
            "PAYMENT DUE", "--------------------------------", "Printer setup test"]
    payload = _format_bill_rows(rows, columns)
    _send(printer_name, b"\x1b@\x1ba\x01" + payload + b"\n\n\n\x1dV\x00")


def print_bill(printer_name: str, bill: dict, restaurant: dict, width_mm: int = 80):
    columns = 32 if width_mm == 58 else 48
    tz = get_timezone(restaurant.get("timezone", "Asia/Kolkata"))
    stamp = bill.get("paid_at") or bill.get("created_at")
    when = datetime.fromisoformat(stamp).astimezone(tz).strftime("%d %b %Y %I:%M %p") if stamp else ""
    title = "TAX INVOICE / RECEIPT" if bill.get("status") == "PAID" else "TAX INVOICE / BILL"
    rows = [restaurant.get("name", "Restaurant")]
    rows.extend(x for x in [restaurant.get("address"), restaurant.get("phone") and f"Ph: {restaurant['phone']}",
                            restaurant.get("gstin") and f"GSTIN: {restaurant['gstin']}",
                            restaurant.get("fssai") and f"FSSAI: {restaurant['fssai']}"] if x)
    rows.extend(["--------------------------------", title, f"Bill: {bill['bill_no']}", f"Table: {bill['table_label']}", when,
                 "--------------------------------"])
    for line in bill.get("lines", []):
        name = line.get("name", "")
        if line.get("variant"):
            name += f" ({line['variant'].get('name', '')})"
        rows.extend(textwrap.wrap(f"{line.get('qty', 0)} x {name}", columns) or [""])
        rows.extend(textwrap.wrap(f"  {money_rs(line.get('line_total', 0))}", columns))
        addons = ", ".join(a.get("name", "") for a in line.get("addons", []))
        if addons:
            rows.extend(textwrap.wrap(f"  + {addons}", columns))
    rows.append("--------------------------------")
    rows.append(_money_row("Subtotal", bill.get("subtotal", 0), columns))
    if bill.get("discount_amount"):
        rows.append(_money_row("Discount", -bill["discount_amount"], columns))
    if bill.get("service_charge"):
        rows.append(_money_row(f"Service charge ({bill.get('service_charge_pct', 0)}%)", bill["service_charge"], columns))
    for tax in bill.get("taxes", []):
        rows.append(_money_row(f"{tax['name']} @ {tax['rate']}%", tax["amount"], columns))
    if bill.get("round_off"):
        rows.append(_money_row("Round off", bill["round_off"], columns))
    rows.extend(["--------------------------------", _money_row("TOTAL", bill.get("total", 0), columns)])
    if bill.get("status") == "PAID":
        payment = bill.get("payment") or {}
        rows.extend([f"Paid by: {(payment.get('method') or '').upper()}", "PAYMENT STATUS: PAID"])
        reference = payment.get("provider_ref") or payment.get("reference")
        if reference:
            rows.append(f"Ref: {reference}")
    else:
        rows.append("PAYMENT DUE")
    rows.extend(["--------------------------------", restaurant.get("receipt_footer") or "Thank you! Visit again."])
    payload = _format_bill_rows(rows, columns)
    _send(printer_name, b"\x1b@\x1ba\x01" + payload + b"\n\n\n\x1dV\x00")


def money_rs(paise):
    return f"Rs. {paise / 100:,.2f}"


def _money_row(label, paise, columns):
    right = money_rs(paise)
    available = max(1, columns - len(right) - 1)
    return f"{label[:available]:<{available}} {right}"


def _format_bill_rows(rows, columns):
    out = []
    for row in rows:
        if row.startswith("AAHA BHOJANAM") or row.startswith("TAX INVOICE") or row.startswith("TOTAL"):
            out.append("\x1bE\x01" + row[:columns] + "\x1bE\x00")
        else:
            out.extend(textwrap.wrap(str(row), columns) or [""])
    return "\n".join(out).encode("cp437", errors="replace")
