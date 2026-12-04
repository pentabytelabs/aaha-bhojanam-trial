import { useState } from "react";
import { toast } from "sonner";
import { Eye, Printer } from "lucide-react";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "../../components/ui/dialog";
import { Button } from "../../components/ui/button";
import { StatusPill, BillBreakdown, Spinner } from "../../components/shared";
import { staffApi, errMsg, viewPdf, printBill } from "../../lib/api";
import { inr, fmtDateTime } from "../../lib/format";
import { usePoll } from "../../hooks/usePoll";
import { PageHead } from "./ManageLayout";

const BILL_STATUSES = ["", "UNPAID", "PAID", "VOID", "CLOSED_UNPAID"];
const PAY_STATUSES = ["", "PENDING", "SUCCESS", "FAILED", "CANCELLED", "EXPIRED"];

function BillDialog({ bill, onClose }) {
  return (
    <Dialog open onOpenChange={onClose}>
      <DialogContent className="max-w-md" data-testid="bill-detail-dialog">
        <DialogHeader><DialogTitle>{bill.bill_no} · Table {bill.table_label}</DialogTitle></DialogHeader>
        <div className="flex items-center gap-2 text-sm text-stone-600"><StatusPill status={bill.status} /> {bill.session_label} · {bill.waiter_name || "—"}</div>
        <ul className="text-sm space-y-1 border-b border-dashed pb-2">
          {bill.lines.map((l) => <li key={l.line_id} className="flex justify-between"><span>{l.qty} × {l.name}{l.variant ? ` (${l.variant.name})` : ""}</span><span className="num">{inr(l.line_total)}</span></li>)}
        </ul>
        <BillBreakdown totals={bill} testid="manager-bill-breakdown" />
        {bill.discount_reason && <p className="text-xs text-stone-500">Discount: {bill.discount_reason}</p>}
        {bill.void_reason && <p className="text-xs text-stone-500">Voided: {bill.void_reason}</p>}
        {bill.closure_reason && <p className="text-xs text-orange-700">Closed unpaid: {bill.closure_reason}</p>}
        {bill.payment && <p className="text-xs text-stone-600">Paid via {bill.payment.method.toUpperCase()} · {bill.payment.provider_ref || bill.payment.reference || ""} · {fmtDateTime(bill.paid_at)}</p>}
        {["UNPAID", "PAID"].includes(bill.status) && (
          <div className="grid grid-cols-2 gap-2 pt-2">
            <Button variant="outline" onClick={() => viewPdf(staffApi, `/staff/bills/${bill.id}/pdf`).catch((e) => toast.error(errMsg(e)))} data-testid={`manager-bill-view-pdf-button-${bill.bill_no.toLowerCase()}`}>
              <Eye className="h-4 w-4 mr-1" /> View PDF
            </Button>
            <Button onClick={() => printBill(staffApi, bill.id).then(({ data }) => toast.success(`Bill sent to ${data.printer}`)).catch((e) => toast.error(errMsg(e)))} data-testid={`manager-bill-print-button-${bill.bill_no.toLowerCase()}`}>
              <Printer className="h-4 w-4 mr-1" /> Print bill
            </Button>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

const Filter = ({ value, onChange, options, testid }) => (
  <select value={value} onChange={(e) => onChange(e.target.value)} className="h-9 border rounded-md px-2 text-sm bg-white" data-testid={testid}>
    {options.map((o) => <option key={o} value={o}>{o || "All statuses"}</option>)}
  </select>
);

export default function Bills() {
  const [tab, setTab] = useState("bills");
  const [bs, setBs] = useState("");
  const [ps, setPs] = useState("");
  const [sel, setSel] = useState(null);
  const bills = usePoll(() => staffApi.get("/manage/bills", { params: bs ? { status: bs } : {} }).then((r) => r.data), 10000, bs);
  const pays = usePoll(() => staffApi.get("/manage/payments", { params: ps ? { status: ps } : {} }).then((r) => r.data), 10000, ps);
  const reconcile = async (p) => {
    try {
      const { data } = await staffApi.post(`/manage/payments/${p.id}/reconcile`);
      toast.success(`Payment is ${data.status}`);
      pays.reload();
    } catch (e) {
      toast.error(errMsg(e));
    }
  };
  return (
    <div>
      <PageHead eyebrow="Finance" title="Bills & payments">
        {[["bills", "Bills"], ["payments", "Payment attempts"]].map(([k, l]) => (
          <button key={k} onClick={() => setTab(k)} className={`px-3 py-1.5 rounded-full text-sm ${tab === k ? "bg-stone-900 text-white" : "bg-white border"}`} data-testid={`bills-tab-${k}`}>{l}</button>
        ))}
        {tab === "bills" ? <Filter value={bs} onChange={setBs} options={BILL_STATUSES} testid="bills-status-filter" /> : <Filter value={ps} onChange={setPs} options={PAY_STATUSES} testid="payments-status-filter" />}
      </PageHead>
      <div className="bg-white border border-amber-900/10 rounded-2xl overflow-x-auto">
        {tab === "bills" ? (!bills.data ? <div className="p-6"><Spinner /></div> : (
          <table className="w-full text-sm" data-testid="bills-table">
            <thead><tr className="text-left text-xs uppercase tracking-wider text-stone-500 bg-amber-50/60"><th className="p-3">Bill</th><th>Table / guest</th><th>Waiter</th><th>Created</th><th>Total</th><th>Status</th><th>Method</th></tr></thead>
            <tbody>
              {bills.data.map((b) => (
                <tr key={b.id} className="border-t hover:bg-amber-50/40 cursor-pointer" onClick={() => setSel(b)} data-testid={`bill-row-${b.bill_no.toLowerCase()}`}>
                  <td className="p-3 font-semibold num">{b.bill_no}</td><td>{b.table_label} · {b.session_label}</td><td>{b.waiter_name || "—"}</td>
                  <td>{fmtDateTime(b.created_at)}</td><td className="num font-semibold">{inr(b.total)}</td><td><StatusPill status={b.status} /></td><td className="uppercase text-xs">{b.payment?.method || "—"}</td>
                </tr>
              ))}
              {!bills.data.length && <tr><td colSpan={7} className="p-6 text-stone-500">No bills.</td></tr>}
            </tbody>
          </table>
        )) : (!pays.data ? <div className="p-6"><Spinner /></div> : (
          <table className="w-full text-sm" data-testid="payments-table">
            <thead><tr className="text-left text-xs uppercase tracking-wider text-stone-500 bg-amber-50/60"><th className="p-3">Bill</th><th>Method</th><th>Provider / ref</th><th>Amount</th><th>Status</th><th>Created</th><th></th></tr></thead>
            <tbody>
              {pays.data.map((p) => (
                <tr key={p.id} className="border-t" data-testid={`payment-row-${p.id}`}>
                  <td className="p-3 num">{p.bill_no}</td><td className="uppercase text-xs">{p.method}</td>
                  <td className="text-xs">{p.provider}{p.is_sandbox ? " (SANDBOX)" : ""} · {p.provider_ref || p.reference || p.recorded_by_name || ""}</td>
                  <td className="num">{inr(p.amount)}</td><td><StatusPill status={p.status} />{p.failure_reason && <p className="text-[11px] text-stone-500">{p.failure_reason}</p>}</td>
                  <td>{fmtDateTime(p.created_at)}</td>
                  <td>{p.status === "PENDING" && <Button size="sm" variant="outline" onClick={() => reconcile(p)} data-testid={`payment-reconcile-${p.id}`}>Reconcile</Button>}</td>
                </tr>
              ))}
              {!pays.data.length && <tr><td colSpan={7} className="p-6 text-stone-500">No payment attempts.</td></tr>}
            </tbody>
          </table>
        ))}
      </div>
      {sel && <BillDialog bill={sel} onClose={() => setSel(null)} />}
    </div>
  );
}
