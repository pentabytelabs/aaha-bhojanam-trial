import { useState } from "react";
import { toast } from "sonner";
import { Plus, ReceiptText, RotateCcw, Ban, Printer, Percent, Wallet, UserCheck, Check, X, Eye, Trash2 } from "lucide-react";
import { Button } from "../../components/ui/button";
import { BillBreakdown, StatusPill, ReasonDialog, Spinner } from "../../components/shared";
import { OrderCard } from "../../components/OrderCard";
import { staffApi, errMsg, viewPdf, printBill } from "../../lib/api";
import { inr, REQUEST_LABEL, fmtTime } from "../../lib/format";
import { useAuth } from "../../context/AuthContext";
import { usePoll } from "../../hooks/usePoll";
import OrderEntry from "./OrderEntry";
import { PaymentDialog, DiscountDialog, GuestBillDialog } from "./PaymentDialog";

async function act(fn, msg, after) {
  try {
    await fn();
    if (msg) toast.success(msg);
    after();
  } catch (e) {
    toast.error(errMsg(e));
  }
}

function Requests({ list, reload }) {
  const open = list.filter((r) => r.status !== "RESOLVED");
  if (!open.length) return null;
  return (
    <div className="space-y-1.5">
      {open.map((r) => (
        <div key={r.id} className="flex items-center justify-between bg-amber-100 rounded-lg px-3 py-2 text-sm" data-testid={`session-request-${r.type}`}>
          <span><b>{REQUEST_LABEL[r.type]}</b>{r.note ? ` · ${r.note}` : ""} <span className="text-stone-500">{fmtTime(r.created_at)}</span></span>
          <span className="flex gap-1">
            {r.status === "OPEN" && <Button size="sm" variant="outline" className="h-7" onClick={() => act(() => staffApi.post(`/staff/requests/${r.id}/ack`), "Acknowledged", reload)} data-testid={`request-ack-${r.id}`}>Ack</Button>}
            <Button size="sm" className="h-7 bg-stone-900" onClick={() => act(() => staffApi.post(`/staff/requests/${r.id}/resolve`), "Resolved", reload)} data-testid={`request-resolve-${r.id}`}>Done</Button>
          </span>
        </div>
      ))}
    </div>
  );
}

function BillSection({ d, reload, can }) {
  const [pay, setPay] = useState(false);
  const [disc, setDisc] = useState(false);
  const [show, setShow] = useState(false);
  const bill = d.bill;
  const pendingUpi = d.payments.find((p) => p.status === "PENDING");
  if (!bill) return <div className="bg-white border rounded-xl p-3"><p className="text-xs font-bold uppercase tracking-widest text-amber-700 mb-2">Running bill</p><BillBreakdown totals={d.running_bill} testid="waiter-running-bill" /></div>;
  return (
    <div className="bg-white border rounded-xl p-3 space-y-3" data-testid="waiter-bill-section">
      <div className="flex justify-between items-center">
        <p className="font-display font-bold" data-testid="waiter-bill-number">{bill.bill_no}</p>
        <StatusPill status={bill.status} testid="waiter-bill-status" />
      </div>
      <BillBreakdown totals={bill} testid="waiter-final-bill" />
      {bill.discount_reason && <p className="text-xs text-stone-500">Discount reason: {bill.discount_reason}</p>}
      {pendingUpi && <p className="text-xs text-sky-800 bg-sky-50 rounded px-2 py-1" data-testid="waiter-upi-pending">Customer UPI payment pending · {pendingUpi.provider_ref}</p>}
      {d.payments.filter((p) => p.status === "FAILED").slice(0, 2).map((p) => (
        <p key={p.id} className="text-xs text-orange-800 bg-orange-50 rounded px-2 py-1">UPI failed: {p.failure_reason}</p>
      ))}
      {bill.status === "UNPAID" && (
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="outline" onClick={() => setShow(true)} data-testid="waiter-show-bill-button"><Eye className="h-4 w-4 mr-1" /> Show bill & UPI QR</Button>
          <Button size="sm" variant="outline" onClick={() => viewPdf(staffApi, `/staff/bills/${bill.id}/pdf`).catch((e) => toast.error(errMsg(e)))} data-testid="waiter-view-bill-pdf-button"><Eye className="h-4 w-4 mr-1" /> View PDF</Button>
          <Button size="sm" variant="outline" onClick={() => printBill(staffApi, bill.id).then(({ data }) => toast.success(`Bill sent to ${data.printer}`)).catch((e) => toast.error(errMsg(e)))} data-testid="waiter-print-bill-button"><Printer className="h-4 w-4 mr-1" /> Print bill</Button>
          {can("payment.record") && <Button size="sm" className="bg-emerald-700 hover:bg-emerald-800" onClick={() => setPay(true)} data-testid="waiter-record-payment-button"><Wallet className="h-4 w-4 mr-1" /> Record payment</Button>}
          {can("discount.apply") && <Button size="sm" variant="outline" onClick={() => setDisc(true)} data-testid="waiter-discount-button"><Percent className="h-4 w-4 mr-1" /> Discount</Button>}
        </div>
      )}
      {bill.status === "PAID" && (
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="outline" onClick={() => viewPdf(staffApi, `/staff/bills/${bill.id}/pdf`).catch((e) => toast.error(errMsg(e)))} data-testid="waiter-view-bill-pdf-button"><Eye className="h-4 w-4 mr-1" /> View PDF</Button>
          <Button size="sm" onClick={() => printBill(staffApi, bill.id).then(({ data }) => toast.success(`Bill sent to ${data.printer}`)).catch((e) => toast.error(errMsg(e)))} data-testid="waiter-print-bill-button"><Printer className="h-4 w-4 mr-1" /> Print bill</Button>
        </div>
      )}
      {pay && <PaymentDialog open={pay} onOpenChange={setPay} bill={bill} payee={d.payee} onDone={reload} />}
      {show && <GuestBillDialog open={show} onOpenChange={setShow} bill={bill} payee={d.payee} />}
      {disc && <DiscountDialog open={disc} onOpenChange={setDisc} bill={bill} onDone={reload} />}
    </div>
  );
}

export default function SessionPanel({ sessionId, onChanged, autoEntry }) {
  const { can, user } = useAuth();
  const q = usePoll(() => staffApi.get(`/staff/sessions/${sessionId}`).then((r) => r.data), 4000, sessionId);
  const [entry, setEntry] = useState(!!autoEntry);
  const [dialog, setDialog] = useState(null);
  const [busy, setBusy] = useState(false);
  const reload = () => { q.reload(); onChanged(); };
  if (q.error) return <p className="text-sm text-orange-700 p-4" data-testid="session-panel-error">{errMsg(q.error)}</p>;
  const d = q.data;
  if (!d || d.session.id !== sessionId) return <div className="p-6 flex justify-center"><Spinner /></div>;
  const s = d.session;
  const open = s.is_open;
  const requiresKitchenService = (d.kitchen_mode || "screen") === "screen";
  const unserved = d.orders.filter((o) => !["SERVED", "CANCELLED"].includes(o.status)).length;
  const genBill = async () => { setBusy(true); await act(() => staffApi.post(`/staff/sessions/${s.id}/bill`), "Bill generated · ordering locked", reload); setBusy(false); };
  const reasonAction = (key) => ({
    reopen: { title: "Reopen ordering", description: "Voids the current unpaid bill so more items can be added.", url: `/staff/sessions/${s.id}/reopen`, label: "Reopen" },
    close: { title: "Exceptional closure", description: "Closes the session WITHOUT verified payment. Use only when authorised.", url: `/staff/sessions/${s.id}/force-close`, label: "Close session", destructive: true },
  })[key];
  const ra = dialog && reasonAction(dialog.type);
  return (
    <div className="space-y-3" data-testid="session-panel">
      <div className="bg-white border rounded-xl p-3">
        <div className="flex items-start justify-between gap-2">
          <div>
            <p className="font-display text-lg font-bold" data-testid="session-panel-label">{s.label}</p>
            <p className="text-xs text-stone-500">Table {s.table_label} · Bill #{s.session_no}{s.customer_ids?.length ? ` · ${s.customer_ids.length} verified guest${s.customer_ids.length > 1 ? "s" : ""}` : ""} · opened {fmtTime(s.created_at)}</p>
          </div>
          <StatusPill status={s.status} testid="session-panel-status" />
        </div>
        {open && (
          <div className="flex flex-wrap gap-2 mt-3">
            {can("orders.create") && <Button size="sm" disabled={s.ordering_locked} className="bg-amber-600 hover:bg-amber-700" onClick={() => setEntry(true)} data-testid="session-add-items-button"><Plus className="h-4 w-4 mr-1" /> Add items</Button>}
            {can("billing.initiate") && !d.bill && <Button size="sm" variant="outline" disabled={busy || !d.orders.length || (requiresKitchenService && unserved > 0)} onClick={genBill} title={requiresKitchenService && unserved ? "Serve or cancel all orders first" : ""} data-testid="session-generate-bill-button"><ReceiptText className="h-4 w-4 mr-1" /> Generate bill</Button>}
            {can("session.reopen") && s.ordering_locked && <Button size="sm" variant="outline" onClick={() => setDialog({ type: "reopen" })} data-testid="session-reopen-button"><RotateCcw className="h-4 w-4 mr-1" /> Reopen ordering</Button>}
            {s.waiter_id !== user.id && can("requests.handle") && <Button size="sm" variant="outline" onClick={() => act(() => staffApi.post(`/staff/sessions/${s.id}/takeover`), "You now own this session", reload)} data-testid="session-takeover-button"><UserCheck className="h-4 w-4 mr-1" /> Take over</Button>}
            {can("session.force_close") && <Button size="sm" variant="ghost" className="text-orange-700" onClick={() => setDialog({ type: "close" })} data-testid="session-force-close-button"><Ban className="h-4 w-4 mr-1" /> Exceptional close</Button>}
            {can("orders.create") && !d.bill && d.orders.every((o) => o.status === "CANCELLED") && <Button size="sm" variant="ghost" className="text-stone-500" onClick={() => act(() => staffApi.post(`/staff/sessions/${s.id}/cancel-empty`), "Empty session removed", reload)} data-testid="session-cancel-empty-button"><Trash2 className="h-4 w-4 mr-1" /> Remove empty session</Button>}
          </div>
        )}
        {s.ordering_locked && open && <p className="text-xs text-orange-800 mt-2" data-testid="session-locked-note">Ordering locked — billing in progress.</p>}
        {open && !d.bill && requiresKitchenService && unserved > 0 && <p className="text-xs text-stone-500 mt-2" data-testid="session-unserved-note">{unserved} order(s) not served yet — billing unlocks once everything is served or cancelled.</p>}
      </div>
      <Requests list={d.requests} reload={reload} />
      <BillSection d={d} reload={reload} can={can} />
      <div className="space-y-2">
        {[...d.orders].reverse().map((o) => (
          <OrderCard key={o.id} order={o}
            lineAction={(ln) => !ln.voided && open && !s.ordering_locked && (ln.unavailable_flag || o.status === "PLACED" || can("orders.cancel")) && o.status !== "CANCELLED" && o.status !== "SERVED" ? (
              <button title="Remove item" className="text-stone-400 hover:text-orange-700" onClick={() => setDialog({ type: "void", order: o, line: ln })} data-testid={`void-line-${ln.line_id}`}><X className="h-4 w-4" /></button>
            ) : null}
            actions={<>
              {o.status === "READY" && can("orders.serve") && <Button size="sm" className="bg-emerald-700 hover:bg-emerald-800" onClick={() => act(() => staffApi.post(`/staff/orders/${o.id}/serve`), `#${o.order_no} served`, reload)} data-testid={`order-serve-button-${o.order_no}`}><Check className="h-4 w-4 mr-1" /> Mark served</Button>}
              {open && !s.ordering_locked && !["CANCELLED", "SERVED"].includes(o.status) && (o.status === "PLACED" || can("orders.cancel")) && <Button size="sm" variant="ghost" className="text-orange-700" onClick={() => setDialog({ type: "cancel", order: o })} data-testid={`order-cancel-button-${o.order_no}`}>Cancel order</Button>}
            </>} />
        ))}
      </div>
      {entry && <OrderEntry open={entry} onOpenChange={setEntry} session={s} onPlaced={reload} />}
      {ra && <ReasonDialog open onOpenChange={() => setDialog(null)} title={ra.title} description={ra.description} confirmLabel={ra.label} destructive={ra.destructive} testid={`${dialog.type}-dialog`}
        onConfirm={(reason) => act(() => staffApi.post(ra.url, { reason }), "Done", reload)} />}
      {dialog?.type === "cancel" && <ReasonDialog open onOpenChange={() => setDialog(null)} title={`Cancel order #${dialog.order.order_no}`} confirmLabel="Cancel order" destructive testid="cancel-order-dialog"
        onConfirm={(reason) => act(() => staffApi.post(`/staff/orders/${dialog.order.id}/cancel`, { reason }), "Order cancelled", reload)} />}
      {dialog?.type === "void" && <ReasonDialog open onOpenChange={() => setDialog(null)} title={`Remove ${dialog.line.name}`} description={`From order #${dialog.order.order_no} · ${inr(dialog.line.line_total)}`} confirmLabel="Remove item" testid="void-line-dialog"
        onConfirm={(reason) => act(() => staffApi.post(`/staff/orders/${dialog.order.id}/lines/${dialog.line.line_id}/void`, { reason }), "Item removed", reload)} />}
    </div>
  );
}
