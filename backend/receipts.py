import os
from io import BytesIO
from datetime import datetime
from reports import get_timezone
from reportlab.lib.pagesizes import mm
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

FONT, BOLD, CUR = "Helvetica", "Helvetica-Bold", "Rs."
_dv = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
if os.path.exists(_dv):
    pdfmetrics.registerFont(TTFont("DejaVu", _dv))
    pdfmetrics.registerFont(TTFont("DejaVuB", _dv.replace("DejaVuSans.ttf", "DejaVuSans-Bold.ttf")))
    FONT, BOLD, CUR = "DejaVu", "DejaVuB", "₹"


def money(p):
    return f"{CUR}{p / 100:,.2f}"


def build_receipt_pdf(bill, r):
    lines = bill["lines"]
    width = 80 * mm
    height = (120 + len(lines) * 9 + len(bill["taxes"]) * 5) * mm / 2 + 60 * mm
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=(width, height))
    y = height - 10 * mm
    x0, x1 = 5 * mm, width - 5 * mm

    def text(t, size=8, bold=False, align="left", dy=4.2):
        nonlocal y
        c.setFont(BOLD if bold else FONT, size)
        if align == "center":
            c.drawCentredString(width / 2, y, t)
        else:
            c.drawString(x0, y, t)
        y -= dy * mm

    def row(left, right, size=8, bold=False):
        nonlocal y
        c.setFont(BOLD if bold else FONT, size)
        c.drawString(x0, y, left[:38])
        c.drawRightString(x1, y, right)
        y -= 4.2 * mm

    def rule():
        nonlocal y
        c.setDash(1, 2)
        c.line(x0, y + 2 * mm, x1, y + 2 * mm)
        c.setDash()
        y -= 1.5 * mm

    tz = get_timezone(r.get("timezone", "Asia/Kolkata"))
    is_paid = bill.get("status") == "PAID"
    issued = datetime.fromisoformat(bill.get("paid_at") or bill["created_at"]).astimezone(tz)
    text(r["name"], 11, True, "center", 5.5)
    for part in [r.get("address"), r.get("phone") and f"Ph: {r['phone']}", r.get("gstin") and f"GSTIN: {r['gstin']}",
                 r.get("fssai") and f"FSSAI: {r['fssai']}"]:
        if part:
            text(part, 7, False, "center", 3.8)
    rule()
    text("TAX INVOICE / RECEIPT" if is_paid else "TAX INVOICE / BILL", 8, True, "center")
    row(f"Bill: {bill['bill_no']}", issued.strftime("%d %b %Y %I:%M %p"))
    row(f"Table: {bill['table_label']}", bill.get("session_label") or "")
    rule()
    row("Item", "Amount", 7, True)
    for ln in lines:
        name = ln["name"] + (f" ({ln['variant']['name']})" if ln.get("variant") else "")
        row(name, money(ln["line_total"]))
        extras = ", ".join(a["name"] for a in ln.get("addons", []))
        text(f"  {ln['qty']} x {money(ln['unit_price'])}" + (f"  + {extras}" if extras else ""), 6.5, dy=3.6)
    rule()
    row("Subtotal", money(bill["subtotal"]))
    if bill["discount_amount"]:
        row("Discount", "-" + money(bill["discount_amount"]))
    if bill["service_charge"]:
        row(f"Service charge ({bill['service_charge_pct']}%)", money(bill["service_charge"]))
    for t in bill["taxes"]:
        row(f"{t['name']} @ {t['rate']}%", money(t["amount"]))
    if bill["round_off"]:
        row("Round off", ("+" if bill["round_off"] > 0 else "-") + money(abs(bill["round_off"])))
    rule()
    row("TOTAL", money(bill["total"]), 10, True)
    rule()
    if is_paid:
        p = bill.get("payment") or {}
        row("Payment method", (p.get("method") or "").upper())
        row("Payment status", "VERIFIED - PAID")
        ref = p.get("provider_ref") or p.get("reference")
        if ref:
            row("Reference", str(ref))
    else:
        row("Payment status", "PAYMENT DUE")
    y -= 2 * mm
    text(r.get("receipt_footer") or "Thank you! Visit again.", 7, False, "center")
    text("Powered by AahaBhojanam - paperless dining", 6, False, "center")
    c.showPage()
    c.save()
    return buf.getvalue()
