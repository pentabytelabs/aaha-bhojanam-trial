import { useRef, useState } from "react";
import { toast } from "sonner";
import { QRCodeSVG } from "qrcode.react";
import { Eye, Printer } from "lucide-react";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from "../../components/ui/dialog";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Label } from "../../components/ui/label";
import { Spinner, BillBreakdown } from "../../components/shared";
import { staffApi, errMsg, newKey, viewPdf, printBill } from "../../lib/api";
import { inr } from "../../lib/format";

export const upiUri = (payee, bill) =>
  `upi://pay?pa=${encodeURIComponent(payee.upi_vpa)}&pn=${encodeURIComponent(payee.name)}&am=${(bill.total / 100).toFixed(2)}&cu=INR&tn=${encodeURIComponent(bill.bill_no)}`;

export function UpiQr({ payee, bill, size = 180 }) {
  if (!payee?.upi_vpa)
    return <p className="text-sm text-orange-800 bg-orange-50 rounded-lg p-3" data-testid="upi-qr-missing">Add the restaurant's UPI ID in Manage → Settings to show a UPI QR here.</p>;
  return (
    <div className="flex flex-col items-center gap-1" data-testid="restaurant-upi-qr">
      <div className="bg-white p-2 border rounded-xl"><QRCodeSVG value={upiUri(payee, bill)} size={size} /></div>
      <p className="text-xs text-stone-500">Scan with any UPI app · <span className="num">{payee.upi_vpa}</span></p>
    </div>
  );
}

export function GuestBillDialog({ open, onOpenChange, bill, payee }) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md max-h-[92vh] overflow-y-auto" data-testid="guest-bill-dialog">
        <DialogHeader>
          <DialogTitle className="text-center">{payee?.name}</DialogTitle>
          <DialogDescription className="text-center">Bill {bill.bill_no} · Table {bill.table_label}</DialogDescription>
        </DialogHeader>
        <ul className="text-sm space-y-1 border-b border-dashed pb-2">
          {bill.lines.map((l) => (
            <li key={l.line_id} className="flex justify-between gap-2">
              <span>{l.qty} × {l.name}{l.variant ? ` (${l.variant.name})` : ""}{l.addons?.length ? ` + ${l.addons.map((a) => a.name).join(", ")}` : ""}</span>
              <span className="num">{inr(l.line_total)}</span>
            </li>
          ))}
        </ul>
        <BillBreakdown totals={bill} testid="guest-bill-breakdown" />
        {bill.status === "UNPAID" ? <UpiQr payee={payee} bill={bill} /> : <p className="text-center font-semibold text-emerald-800">Paid · thank you!</p>}
        <div className="no-print grid grid-cols-2 gap-2">
          <Button type="button" variant="outline" onClick={() => viewPdf(staffApi, `/staff/bills/${bill.id}/pdf`).catch((e) => toast.error(errMsg(e)))} data-testid="guest-bill-view-pdf-button"><Eye className="h-4 w-4 mr-1" /> View PDF</Button>
          <Button type="button" onClick={() => printBill(staffApi, bill.id).then(({ data }) => toast.success(`Bill sent to ${data.printer}`)).catch((e) => toast.error(errMsg(e)))} data-testid="guest-bill-print-button"><Printer className="h-4 w-4 mr-1" /> Print bill</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

export function PaymentDialog({ open, onOpenChange, bill, payee, onDone }) {
  const [method, setMethod] = useState("cash");
  const [tendered, setTendered] = useState("");
  const [reference, setReference] = useState("");
  const [busy, setBusy] = useState(false);
  const keyRef = useRef(newKey());
  const tenderedPaise = Math.round(parseFloat(tendered || "0") * 100);
  const change = tenderedPaise - bill.total;
  const submit = async () => {
    setBusy(true);
    try {
      await staffApi.post(`/staff/bills/${bill.id}/payments`, {
        method, amount_tendered: method === "cash" ? parseFloat(tendered) : null, reference: method !== "cash" ? reference : null, idempotency_key: keyRef.current,
      });
      toast.success(`${method.toUpperCase()} payment recorded · ${bill.bill_no} closed`);
      keyRef.current = newKey();
      onDone();
      onOpenChange(false);
    } catch (e) {
      toast.error(errMsg(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-sm" data-testid="payment-dialog">
        <DialogHeader>
          <DialogTitle>Record payment · <span className="num">{inr(bill.total)}</span></DialogTitle>
          <DialogDescription>Bill {bill.bill_no}. Only record after you have received the money.</DialogDescription>
        </DialogHeader>
        <div className="grid grid-cols-3 gap-2">
          {["cash", "upi", "card"].map((m) => (
            <button key={m} onClick={() => setMethod(m)} data-testid={`payment-method-${m}`}
              className={`border rounded-lg py-2 font-semibold ${m === "upi" ? "uppercase" : "capitalize"} ${method === m ? "border-amber-600 bg-amber-50" : ""}`}>{m}</button>
          ))}
        </div>
        {method === "cash" ? (
          <div className="space-y-2">
            <Label>Amount tendered (₹)</Label>
            <Input type="number" inputMode="decimal" value={tendered} onChange={(e) => setTendered(e.target.value)} data-testid="payment-tendered-input" />
            {tendered && <p className={`text-sm num ${change < 0 ? "text-orange-700" : "text-emerald-800"}`} data-testid="payment-change">{change < 0 ? `Short by ${inr(-change)}` : `Return change ${inr(change)}`}</p>}
          </div>
        ) : method === "upi" ? (
          <div className="space-y-2">
            <UpiQr payee={payee} bill={bill} size={150} />
            <Label>UPI transaction ID / UTR (from the guest's payment screen)</Label>
            <Input value={reference} onChange={(e) => setReference(e.target.value)} placeholder="e.g. 4129 8812 3301" data-testid="payment-reference-input" />
            <p className="text-xs text-stone-500">Confirm the amount has reached the restaurant's account before recording.</p>
          </div>
        ) : (
          <div className="space-y-2">
            <Label>Card terminal approval code / reference</Label>
            <Input value={reference} onChange={(e) => setReference(e.target.value)} placeholder="e.g. APPR 482913" data-testid="payment-reference-input" />
          </div>
        )}
        <DialogFooter>
          <Button disabled={busy || (method === "cash" ? change < 0 || !tendered : reference.trim().length < 3)} onClick={submit}
            className="bg-emerald-700 hover:bg-emerald-800 w-full" data-testid="payment-confirm-button">
            {busy && <Spinner />} Confirm payment received
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function DiscountDialog({ open, onOpenChange, bill, onDone }) {
  const [type, setType] = useState("percent");
  const [value, setValue] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    setBusy(true);
    try {
      await staffApi.post(`/staff/bills/${bill.id}/discount`, { type, value: parseFloat(value || "0"), reason });
      toast.success("Discount applied");
      onDone();
      onOpenChange(false);
    } catch (e) {
      toast.error(errMsg(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-sm" data-testid="discount-dialog">
        <DialogHeader><DialogTitle>Apply discount</DialogTitle><DialogDescription>Recorded in the audit log. Set 0 to remove.</DialogDescription></DialogHeader>
        <div className="grid grid-cols-2 gap-2">
          {[["percent", "Percent %"], ["amount", "Flat ₹"]].map(([k, l]) => (
            <button key={k} onClick={() => setType(k)} className={`border rounded-lg py-2 text-sm font-semibold ${type === k ? "border-amber-600 bg-amber-50" : ""}`} data-testid={`discount-type-${k}`}>{l}</button>
          ))}
        </div>
        <Input type="number" value={value} onChange={(e) => setValue(e.target.value)} placeholder="Value" data-testid="discount-value-input" />
        <Input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Reason (required)" data-testid="discount-reason-input" />
        <DialogFooter><Button disabled={busy || reason.trim().length < 3 || value === ""} onClick={submit} data-testid="discount-confirm-button">{busy && <Spinner />} Apply</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
