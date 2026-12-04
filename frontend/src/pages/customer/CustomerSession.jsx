import { useState } from "react";
import { toast } from "sonner";
import { BellRing, CreditCard, Banknote, ReceiptText, Download, Mail, MessageCircle, Smartphone } from "lucide-react";
import { Button } from "../../components/ui/button";
import { BillBreakdown, Empty, StatusPill } from "../../components/shared";
import { OrderCard } from "../../components/OrderCard";
import { errMsg, downloadFile } from "../../lib/api";
import { inr, REQUEST_LABEL } from "../../lib/format";
import UpiSandbox from "./UpiSandbox";

async function send(api, url, body, msg, reload) {
  try {
    await api.post(url, body);
    toast.success(msg);
    reload();
  } catch (e) {
    toast.error(errMsg(e));
  }
}

export function OrdersView({ data, api, reload }) {
  const active = data?.active;
  if (!active) return <Empty title="No orders yet" hint="Add items from the menu and place your first order." testid="orders-empty" />;
  const openReqs = active.requests.filter((r) => r.status !== "RESOLVED");
  return (
    <div className="space-y-3" data-testid="customer-orders-view">
      <div className="flex items-center justify-between">
        <p className="text-sm text-stone-600">Session at <b>{active.session.table_label}</b></p>
        <StatusPill status={active.session.status} testid="customer-session-status" />
      </div>
      {openReqs.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {openReqs.map((r) => (
            <span key={r.id} className="text-xs px-2 py-1 rounded-full bg-amber-100 text-amber-900" data-testid={`customer-request-${r.type}`}>
              {REQUEST_LABEL[r.type]} · {r.status === "ACKNOWLEDGED" ? `on the way (${r.acknowledged_by})` : "sent"}
            </span>
          ))}
        </div>
      )}
      {[...active.orders].reverse().map((o) => <OrderCard key={o.id} order={o} />)}
      <Button variant="outline" className="w-full rounded-full" onClick={() => send(api, "/customer/requests", { type: "waiter" }, "Waiter has been notified", reload)} data-testid="customer-call-waiter-button">
        <BellRing className="h-4 w-4 mr-2" /> Call waiter
      </Button>
    </div>
  );
}

function Receipt({ detail, api }) {
  const bill = detail.bill;
  if (!bill || bill.status !== "PAID")
    return <Empty title="Session closed" hint={detail.session.closure_reason || "Thank you for dining with us."} testid="session-closed" />;
  return (
    <div className="bg-white rounded-2xl border border-amber-900/10 p-4 space-y-3" data-testid="customer-receipt">
      <div className="flex items-center justify-between">
        <div><p className="text-xs uppercase tracking-widest font-bold text-emerald-800">Payment verified</p><p className="font-display font-bold text-lg">{bill.bill_no}</p></div>
        <StatusPill status="PAID" testid="receipt-status" />
      </div>
      <BillLines bill={bill} />
      <BillBreakdown totals={bill} />
      <p className="text-xs text-stone-500">Paid by {bill.payment?.method?.toUpperCase()} · Ref {bill.payment?.provider_ref || bill.payment?.reference || "—"}</p>
      <Button className="w-full rounded-full bg-stone-900 hover:bg-stone-800" data-testid="receipt-download-pdf-button"
        onClick={() => downloadFile(api, `/customer/bills/${bill.id}/pdf`, `${bill.bill_no}.pdf`).catch((e) => toast.error(errMsg(e)))}>
        <Download className="h-4 w-4 mr-2" /> Download PDF receipt
      </Button>
      <div className="grid grid-cols-2 gap-2">
        <Button variant="outline" disabled data-testid="receipt-email-button"><Mail className="h-4 w-4 mr-1" /> Email</Button>
        <Button variant="outline" disabled data-testid="receipt-whatsapp-button"><MessageCircle className="h-4 w-4 mr-1" /> WhatsApp</Button>
      </div>
      <p className="text-[11px] text-stone-500 text-center">Email & WhatsApp delivery need provider configuration by the restaurant.</p>
    </div>
  );
}

const BillLines = ({ bill }) => (
  <ul className="text-sm space-y-1 border-b border-dashed border-amber-900/20 pb-2">
    {bill.lines.map((l) => (
      <li key={l.line_id} className="flex justify-between gap-2">
        <span>{l.qty} × {l.name}{l.variant ? ` (${l.variant.name})` : ""}</span>
        <span className="num">{inr(l.line_total)}</span>
      </li>
    ))}
  </ul>
);

export function BillView({ data, api, reload, sandbox }) {
  const [upiOpen, setUpiOpen] = useState(false);
  const active = data?.active;
  if (!active) return data?.recent ? <Receipt detail={data.recent} api={api} /> : <Empty title="No bill yet" hint="Your running bill appears after your first order." testid="bill-empty" />;
  const bill = active.bill;
  const pending = active.payments.find((p) => p.status === "PENDING" && p.method === "upi");
  if (!bill)
    return (
      <div className="bg-white rounded-2xl border border-amber-900/10 p-4 space-y-4" data-testid="running-bill">
        <div><p className="text-xs uppercase tracking-widest font-bold text-amber-700">Running bill</p><p className="text-sm text-stone-500">Updates as you order. Final bill is generated by your waiter.</p></div>
        <BillBreakdown totals={active.running_bill} />
        {active.session.status === "BILL_REQUESTED" ? (
          <p className="text-sm text-amber-900 bg-amber-100 rounded-lg px-3 py-2" data-testid="bill-requested-note">Bill requested — your waiter is preparing it.</p>
        ) : (
          <Button className="w-full rounded-full bg-amber-600 hover:bg-amber-700" onClick={() => send(api, "/customer/bill-request", {}, "Bill requested", reload)} data-testid="customer-request-bill-button">
            <ReceiptText className="h-4 w-4 mr-2" /> Request bill
          </Button>
        )}
      </div>
    );
  return (
    <div className="space-y-3" data-testid="final-bill">
      <div className="bg-white rounded-2xl border border-amber-900/10 p-4 space-y-3">
        <div className="flex items-center justify-between">
          <div><p className="text-xs uppercase tracking-widest font-bold text-amber-700">Final bill</p><p className="font-display font-bold text-lg" data-testid="final-bill-number">{bill.bill_no}</p></div>
          <StatusPill status={bill.status} testid="final-bill-status" />
        </div>
        <BillLines bill={bill} />
        <BillBreakdown totals={bill} />
      </div>
      {upiOpen || pending ? (
        <UpiSandbox api={api} bill={bill} initial={pending} onClose={() => { setUpiOpen(false); reload(); }} onSettled={() => reload()} />
      ) : (
        <div className="space-y-2">
          {sandbox && (
            <Button className="w-full rounded-full bg-emerald-700 hover:bg-emerald-800 h-11" onClick={() => setUpiOpen(true)} data-testid="customer-pay-upi-button">
              <Smartphone className="h-4 w-4 mr-2" /> Pay {inr(bill.total)} via UPI
            </Button>
          )}
          <div className="grid grid-cols-2 gap-2">
            <Button variant="outline" className="rounded-full" onClick={() => send(api, "/customer/requests", { type: "card_payment" }, "Waiter will bring the card machine", reload)} data-testid="customer-card-help-button">
              <CreditCard className="h-4 w-4 mr-1" /> Pay by card
            </Button>
            <Button variant="outline" className="rounded-full" onClick={() => send(api, "/customer/requests", { type: "cash_payment" }, "Waiter will collect cash", reload)} data-testid="customer-cash-button">
              <Banknote className="h-4 w-4 mr-1" /> Pay cash
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
