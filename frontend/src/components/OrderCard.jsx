import { Clock, AlertTriangle } from "lucide-react";
import { StatusPill, VegMark } from "./shared";
import { inr, fmtTime } from "../lib/format";

export const EtaText = ({ order }) => {
  if (["READY", "SERVED", "CANCELLED"].includes(order.status)) return null;
  if (!order.eta) return <span className="text-xs text-stone-500" data-testid={`order-eta-${order.order_no}`}>Estimating time…</span>;
  return (
    <span className={`text-xs inline-flex items-center gap-1 ${order.delayed ? "text-orange-700 font-semibold" : "text-stone-600"}`} data-testid={`order-eta-${order.order_no}`}>
      {order.delayed ? <AlertTriangle className="h-3.5 w-3.5" /> : <Clock className="h-3.5 w-3.5" />}
      {order.delayed ? "Running late · " : "Est. "}~{order.eta.min}–{order.eta.max} min
      {order.delay?.note ? ` (${order.delay.note})` : ""}
    </span>
  );
};

export function OrderCard({ order, actions, lineAction }) {
  return (
    <div className="bg-white border border-amber-900/10 rounded-xl p-3 shadow-sm" data-testid={`order-card-${order.order_no}`}>
      <div className="flex items-center justify-between gap-2 mb-2">
        <div className="flex items-center gap-2">
          <span className="font-display font-bold">#{order.order_no}</span>
          <span className="text-xs text-stone-500">{fmtTime(order.created_at)} · {order.placed_by?.type === "staff" ? `by ${order.placed_by.name}` : `by guest ${order.placed_by?.name || ""}`}</span>
        </div>
        <StatusPill status={order.status} testid={`order-status-${order.order_no}`} />
      </div>
      <EtaText order={order} />
      <ul className="mt-2 space-y-1.5">
        {order.items.map((ln) => (
          <li key={ln.line_id} className={`flex items-start justify-between gap-2 text-sm ${ln.voided ? "opacity-40 line-through" : ""}`} data-testid={`order-line-${ln.line_id}`}>
            <div className="flex items-start gap-2 min-w-0">
              <span className="mt-1"><VegMark veg={ln.is_veg} size={11} /></span>
              <div className="min-w-0">
                <span className="font-medium">{ln.qty} × {ln.name}</span>
                {ln.variant && <span className="text-stone-500"> ({ln.variant.name})</span>}
                {ln.addons?.length > 0 && <div className="text-xs text-stone-500">+ {ln.addons.map((a) => a.name).join(", ")}</div>}
                {ln.notes && <div className="text-xs text-amber-800 italic">“{ln.notes}”</div>}
                {ln.unavailable_flag && !ln.voided && (
                  <div className="text-xs text-orange-700 font-semibold" data-testid={`line-unavailable-${ln.line_id}`}>Unavailable — waiter will assist</div>
                )}
              </div>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <span className="num text-stone-700">{inr(ln.line_total)}</span>
              {lineAction && lineAction(ln)}
            </div>
          </li>
        ))}
      </ul>
      {actions && <div className="flex flex-wrap gap-2 mt-3">{actions}</div>}
    </div>
  );
}
