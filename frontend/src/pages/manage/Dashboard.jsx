import { useState } from "react";
import { toast } from "sonner";
import { Download } from "lucide-react";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Spinner } from "../../components/shared";
import { staffApi, errMsg, downloadFile } from "../../lib/api";
import { inr, inr0, todayISO } from "../../lib/format";
import { usePoll } from "../../hooks/usePoll";
import { PageHead } from "./ManageLayout";
import OrderingToggle from "../../components/OrderingToggle";
import { useAuth } from "../../context/AuthContext";

const Kpi = ({ label, value, sub, id, tone = "" }) => (
  <div className={`bg-white border border-amber-900/10 rounded-2xl p-4 ${tone}`} data-testid={`kpi-${id}`}>
    <p className="text-xs font-bold uppercase tracking-widest text-stone-500">{label}</p>
    <p className="font-display text-2xl sm:text-3xl font-bold mt-1 num" data-testid={`kpi-${id}-value`}>{value}</p>
    {sub && <p className="text-xs text-stone-500 mt-1">{sub}</p>}
  </div>
);

export default function Dashboard() {
  const { can } = useAuth();
  const [from, setFrom] = useState(todayISO());
  const [to, setTo] = useState(todayISO());
  const q = usePoll(() => staffApi.get("/manage/dashboard", { params: { date_from: from, date_to: to } }).then((r) => r.data), 10000, from + to);
  const d = q.data;
  const exportCsv = () => downloadFile(staffApi, `/manage/reports/sales.csv?date_from=${from}&date_to=${to}`, `sales_${from}_${to}.csv`).catch((e) => toast.error(errMsg(e)));
  return (
    <div>
      <PageHead eyebrow="Overview" title="Restaurant dashboard">
        {can("tables.manage", "settings.manage") && <OrderingToggle />}
        <Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} className="w-40" data-testid="dashboard-date-from" />
        <span className="text-stone-400">→</span>
        <Input type="date" value={to} onChange={(e) => setTo(e.target.value)} className="w-40" data-testid="dashboard-date-to" />
        <Button variant="outline" onClick={exportCsv} data-testid="dashboard-export-csv-button"><Download className="h-4 w-4 mr-1" /> Export CSV</Button>
      </PageHead>
      {q.error && <p className="text-sm text-orange-700 bg-orange-50 border border-orange-200 rounded-lg p-3" data-testid="dashboard-error">{errMsg(q.error)}</p>}
      {q.error ? null : !d ? <Spinner /> : (
        <div className="space-y-6">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
            <Kpi id="revenue" label="Revenue (paid)" value={inr0(d.revenue)} sub={`${d.bills_count} bills · avg ${inr0(d.avg_bill)}`} tone="border-l-4 border-l-amber-600" />
            <Kpi id="outstanding" label="Outstanding" value={inr0(d.outstanding)} sub={`${d.open_sessions} open sessions`} />
            <Kpi id="tables" label="Tables occupied" value={`${d.tables_occupied}/${d.tables_total}`} sub={`${d.active_orders} orders in kitchen`} />
            <Kpi id="failed" label="Failed payments" value={d.failed_payments} sub={`${d.cancelled_orders} cancelled orders`} tone={d.failed_payments ? "border-l-4 border-l-orange-600" : ""} />
            <Kpi id="tax" label="Tax collected" value={inr0(d.tax_collected)} />
            <Kpi id="discounts" label="Discounts given" value={inr0(d.discounts)} />
            <Kpi id="orders" label="Orders" value={d.orders_count} />
            <Kpi id="methods" label="By method" value={d.by_method.length ? "" : "—"} sub={d.by_method.map((m) => `${m.method.toUpperCase()} ${inr0(m.amount)}`).join(" · ")} />
          </div>
          <div className="grid lg:grid-cols-3 gap-6">
            <div className="lg:col-span-2 bg-white border border-amber-900/10 rounded-2xl p-4" data-testid="dashboard-hourly-chart">
              <p className="font-display font-semibold mb-3">Hourly sales</p>
              <div className="h-64">
                <ResponsiveContainer width="100%" height={256} minWidth={0}>
                  <BarChart data={d.hourly.map((h) => ({ hour: `${h.hour}:00`, amount: h.amount / 100 }))}>
                    <XAxis dataKey="hour" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip formatter={(v) => `₹${v}`} />
                    <Bar dataKey="amount" fill="#D97706" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
            <div className="bg-white border border-amber-900/10 rounded-2xl p-4" data-testid="dashboard-top-items">
              <p className="font-display font-semibold mb-3">Top items</p>
              {d.top_items.length === 0 && <p className="text-sm text-stone-500">No orders in this period.</p>}
              <ul className="space-y-2">
                {d.top_items.map((i) => (
                  <li key={i.name} className="flex justify-between text-sm"><span>{i.name}</span><span className="num text-stone-600">{i.qty} · {inr0(i.revenue)}</span></li>
                ))}
              </ul>
            </div>
          </div>
          <div className="bg-white border border-amber-900/10 rounded-2xl p-4 overflow-x-auto" data-testid="dashboard-waiter-performance">
            <p className="font-display font-semibold mb-3">Waiter performance</p>
            <table className="w-full text-sm">
              <thead><tr className="text-left text-xs uppercase tracking-wider text-stone-500"><th className="py-2">Staff</th><th>Bills closed</th><th>Revenue</th><th>Orders entered</th><th>Orders served</th><th>Avg ready→served</th></tr></thead>
              <tbody>
                {d.waiters.map((w) => (
                  <tr key={w.waiter_id} className="border-t" data-testid={`waiter-perf-row-${w.waiter_id}`}>
                    <td className="py-2 font-medium">{w.name}</td><td className="num">{w.bills}</td><td className="num">{inr(w.revenue)}</td>
                    <td className="num">{w.orders_entered}</td><td className="num">{w.served}</td><td className="num">{w.avg_serve_minutes != null ? `${w.avg_serve_minutes} min` : "—"}</td>
                  </tr>
                ))}
                {!d.waiters.length && <tr><td colSpan={6} className="py-4 text-stone-500">No activity yet.</td></tr>}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
