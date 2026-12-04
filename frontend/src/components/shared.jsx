import { useState } from "react";
import { Loader2 } from "lucide-react";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from "./ui/dialog";
import { Button } from "./ui/button";
import { Textarea } from "./ui/textarea";
import { inr } from "../lib/format";

export const VegMark = ({ veg, size = 14 }) => (
  <span
    data-testid={veg ? "veg-mark" : "nonveg-mark"}
    title={veg ? "Vegetarian" : "Non-vegetarian"}
    className={`inline-flex items-center justify-center border-2 rounded-[3px] shrink-0 ${veg ? "border-emerald-600" : "border-rose-600"}`}
    style={{ width: size, height: size }}
  >
    <span className={`rounded-full ${veg ? "bg-emerald-600" : "bg-rose-600"}`} style={{ width: size / 2.4, height: size / 2.4 }} />
  </span>
);

const TONES = {
  PLACED: "bg-amber-100 text-amber-800 border-amber-300",
  ACCEPTED: "bg-sky-100 text-sky-800 border-sky-300",
  PREPARING: "bg-orange-100 text-orange-800 border-orange-300",
  READY: "bg-emerald-100 text-emerald-800 border-emerald-400",
  SERVED: "bg-stone-100 text-stone-700 border-stone-300",
  CANCELLED: "bg-stone-100 text-stone-400 border-stone-200 line-through",
  ACTIVE: "bg-emerald-50 text-emerald-800 border-emerald-300",
  BILL_REQUESTED: "bg-amber-100 text-amber-900 border-amber-400",
  BILLING: "bg-orange-100 text-orange-800 border-orange-300",
  PAYMENT_PENDING: "bg-sky-100 text-sky-800 border-sky-300",
  CLOSED: "bg-stone-100 text-stone-700 border-stone-300",
  CLOSED_EXCEPTION: "bg-rose-100 text-rose-800 border-rose-300",
  UNPAID: "bg-amber-100 text-amber-900 border-amber-400",
  PAID: "bg-emerald-100 text-emerald-800 border-emerald-400",
  VOID: "bg-stone-100 text-stone-400 border-stone-200",
  CLOSED_UNPAID: "bg-rose-100 text-rose-800 border-rose-300",
  SUCCESS: "bg-emerald-100 text-emerald-800 border-emerald-400",
  PENDING: "bg-sky-100 text-sky-800 border-sky-300",
  FAILED: "bg-rose-100 text-rose-800 border-rose-300",
  EXPIRED: "bg-stone-100 text-stone-500 border-stone-300",
};

export const StatusPill = ({ status, testid }) => (
  <span data-testid={testid || `status-pill-${(status || "").toLowerCase()}`}
    className={`inline-flex items-center px-2 py-0.5 rounded-full border text-[11px] font-semibold tracking-wide uppercase whitespace-nowrap ${TONES[status] || "bg-stone-100 text-stone-700 border-stone-300"}`}>
    {(status || "").replace(/_/g, " ")}
  </span>
);

export const Empty = ({ title, hint, testid }) => (
  <div data-testid={testid || "empty-state"} className="border border-dashed border-amber-900/20 rounded-xl p-8 text-center bg-white/60">
    <p className="font-display font-semibold text-stone-700">{title}</p>
    {hint && <p className="text-sm text-stone-500 mt-1">{hint}</p>}
  </div>
);

export const Spinner = () => <Loader2 className="h-4 w-4 animate-spin" />;

export function BillBreakdown({ totals, testid = "bill-breakdown" }) {
  if (!totals) return null;
  const Row = ({ label, value, strong, id }) => (
    <div className={`flex justify-between ${strong ? "font-semibold text-stone-900 text-base pt-2 border-t border-dashed border-amber-900/20 mt-1" : "text-stone-600 text-sm"}`} data-testid={id}>
      <span>{label}</span>
      <span className="num">{value}</span>
    </div>
  );
  return (
    <div className="space-y-1" data-testid={testid}>
      <Row label="Subtotal" value={inr(totals.subtotal)} id="bill-subtotal" />
      {totals.discount_amount > 0 && <Row label="Discount" value={`- ${inr(totals.discount_amount)}`} id="bill-discount" />}
      {totals.service_charge > 0 && <Row label={`Service charge (${totals.service_charge_pct}%)`} value={inr(totals.service_charge)} id="bill-service" />}
      {totals.taxes.map((t) => (
        <Row key={t.name} label={`${t.name} @ ${t.rate}%`} value={inr(t.amount)} id={`bill-tax-${t.name.toLowerCase()}`} />
      ))}
      {totals.round_off !== 0 && <Row label="Round off" value={inr(totals.round_off)} id="bill-roundoff" />}
      <Row label="Total" value={inr(totals.total)} strong id="bill-total" />
    </div>
  );
}

export function ReasonDialog({ open, onOpenChange, title, description, confirmLabel = "Confirm", onConfirm, testid = "reason-dialog", destructive }) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    setBusy(true);
    try {
      await onConfirm(reason.trim());
      setReason("");
      onOpenChange(false);
    } finally {
      setBusy(false);
    }
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent data-testid={testid}>
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          {description && <DialogDescription>{description}</DialogDescription>}
        </DialogHeader>
        <Textarea data-testid={`${testid}-input`} placeholder="Reason (required, recorded in audit log)" value={reason} onChange={(e) => setReason(e.target.value)} />
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)} data-testid={`${testid}-cancel`}>Cancel</Button>
          <Button data-testid={`${testid}-confirm`} disabled={reason.trim().length < 3 || busy} onClick={submit}
            className={destructive ? "bg-orange-700 hover:bg-orange-800" : ""}>
            {busy && <Spinner />} {confirmLabel}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
